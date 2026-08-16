"""统一下载：把网络 URL 下载到本地缓存，供 agent 侦察与 adinstall 下载共用。

设计意图（why）：
- 下载这一动作散落在 agent 的白名单工具与 adinstall 的「asset_url → 本地文件」
  两处，安全要求（SSRF 公网校验 + 大小上限 + 代理）必须一致，否则会出现
  「agent 下载被限制、adinstall 下载被绕过」的不一致。故抽成单一入口。
- 返回值为 `Path`（调用方拿到的是「下载后的本地文件」这一结果），而不是
  给 LLM 看的文本。agent 层再自己包一层文本描述（见 agent._download）。

安全边界：
- SSRF 校验：仅 http/https，主机解析出的 IP 必须全为公网，否则拒绝；
  解析失败时放行（fail-open），见 `check_public_url` 的注释说明其取舍。
- 大小上限：超限即中止并删除半截文件，避免撑爆磁盘 / 留下坏数据。
- 写目标仅限缓存目录（`~/.cache/bropp/`），越界拒绝。
"""

from __future__ import annotations

import ipaddress
import socket
from pathlib import Path
from urllib.parse import urlparse

from .config import load
from .net import make_client
from .paths import cache_home


class DownloadError(Exception):
    """下载失败（URL 非法 / SSRF 拒绝 / 越界 / 超限 / 网络错误）的统一异常。"""


def _is_private_ip(ip_str: str) -> bool:
    """判断 IP 是否内网 / 环回 / 链路本地 / 保留等非公网地址（纯函数，便于测试）。"""
    return not ipaddress.ip_address(ip_str).is_global


def check_public_url(url: str) -> str | None:
    """校验 URL 只指向公网地址；合法返回 None，否则返回错误说明。

    防 SSRF：下载目标 URL 可能由 LLM 提供（agent 侦察），可能被诱导访问
    本机（127.0.0.1 / ::1）、内网（10/8、172.16/12、192.168/16）、
    云元数据地址（169.254.169.254）等。规则：
    - 仅允许 http/https；
    - 主机名解析出的 IP 若有任一非公网（is_global=False）即拒绝；
    - localhost / *.localhost / *.local 直接拒绝。

    解析失败时**放行**（而非拒绝）：真正的 SSRF 目标（内网 IP 字面量、
    localhost、云元数据 IP）都不依赖 DNS 解析，能在此被拦；而公网域名在
    代理环境（[network] proxy）下本地直连解析常失败/被污染，若 fail-closed
    会误伤正常下载。放行后由下游 httpx（走代理）决定成败。
    已知残余风险：DNS 重绑定（解析与连接时二次解析不一致）属 TOCTOU，
    需在连接层钉 IP 才能彻底解决——短期不修，故别把本校验当绝对安全。
    """
    try:
        p = urlparse(url)
    except ValueError:
        return "无效 URL"
    if p.scheme not in ("http", "https"):
        return "仅允许 http/https"
    host = p.hostname
    if not host:
        return "缺少主机名"
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        return "禁止访问本机/内网地址"
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return None
    for info in infos:
        # info[4] 是 sockaddr 元组（IPv4: (ip, port)；IPv6: (ip, port, flowinfo, scopeid)），
        # 第一个元素是地址字符串。显式 str() 消除类型推断歧义（str | int）。
        addr = str(info[4][0])
        # IPv6 链路本地地址可能带 %scope（如 fe80::1%eth0），ipaddress 不认，剥离之
        addr = addr.split("%", 1)[0]
        if _is_private_ip(addr):
            return "禁止访问内网/保留地址"
    return None


def _safe_target(dest: str) -> Path | None:
    """把缓存目录内的相对路径解析为绝对路径；越界返回 None（防路径穿越写越界）。"""
    base = cache_home().resolve()
    target = (base / dest).resolve() if dest else base
    if not str(target).startswith(str(base) + "/") and target != base:
        return None
    return target


def download_to_cache(
    url: str,
    dest: str = "",
    *,
    allow_private: bool | None = None,
    max_bytes: int | None = None,
) -> Path:
    """把 `url` 下载到缓存目录，返回本地文件路径。

    参数：
    - url：下载地址（仅 http/https）。
    - dest：缓存目录内的相对路径；为空则落到 `downloads/` 子目录、取 URL 文件名。
    - allow_private：是否放行内网地址；None（默认）时读 config 的 agent.allow_private_urls。
    - max_bytes：最大字节数；None（默认）时读 config 的 agent.download_max_bytes。

    抛出 DownloadError（携带人话说明）而非返回错误码，调用方据此决定
    是否中止 / 降级。成功时保证文件完整落盘（超限会删除半截文件）。
    """
    url = url.strip()
    if not url:
        raise DownloadError("缺少 URL")

    # 安全默认值：max_bytes 未显式给定时，从 config 的 agent.download_max_bytes 取；
    # allow_private 未显式给定时，从 config 的 agent.allow_private_urls 取（默认禁止）。
    # 用 settings.get_setting().default 作为兜底，避免在代码里写死魔法数字。
    from .settings import get_setting

    cfg = load()
    agent_cfg = cfg.get("agent") or {}
    if max_bytes is None:
        default = get_setting("agent.download_max_bytes")
        max_bytes = int(agent_cfg.get("download_max_bytes", default.default if default else 50_000_000))
    if allow_private is None:
        allow_private = bool(agent_cfg.get("allow_private_urls", False))

    if not allow_private:
        err = check_public_url(url)
        if err:
            raise DownloadError(err)

    target = _safe_target(dest)
    if target is None:
        raise DownloadError("目标路径超出缓存目录")
    if not dest:
        # 默认落到 downloads/ 子目录，避免与包目录（~/.cache/bropp/<name>/）混在一起
        name = Path(urlparse(url).path).name or "download"
        target = target / "downloads" / name

    try:
        with make_client() as client:
            with client.stream("GET", url, follow_redirects=True) as resp:
                resp.raise_for_status()
                target.parent.mkdir(parents=True, exist_ok=True)
                written = 0
                with open(target, "wb") as f:
                    for chunk in resp.iter_bytes():
                        written += len(chunk)
                        if written > max_bytes:
                            f.close()
                            target.unlink(missing_ok=True)
                            raise DownloadError(
                                f"下载超过上限 {max_bytes} 字节，已中止并清理半截文件"
                            )
                        f.write(chunk)
    except DownloadError:
        raise
    except Exception as e:
        raise DownloadError(f"下载失败：{e}") from e

    return target
