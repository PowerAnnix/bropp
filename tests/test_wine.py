"""wine 模块纯函数测试：PE 依赖 / 打包器识别 / 兼容性预判。

只测纯函数（不依赖真实 wine/objdump 环境的部分用 monkeypatch），
真实安装验证见 TESTS.md 6e。
"""

from bropp.build.wine import (
    classify_deps,
    compat_risks,
    detect_installer,
    pe_imports,
    silent_args,
)
from bropp.util import CmdResult


def _result(rc: int, stdout: str = "", stderr: str = "") -> CmdResult:
    return CmdResult(rc, stdout, stderr)


def test_pe_imports(monkeypatch):
    from bropp.build import wine as w

    def fake_run(cmd, **kwargs):
        return _result(0, "DLL Name: kernel32.dll\nDLL Name: mscoree.dll\nDLL Name: kernel32.dll\n")

    monkeypatch.setattr(w, "run", fake_run)
    assert pe_imports("foo.exe") == ["kernel32.dll", "mscoree.dll"]  # 去重 + 排序


def test_pe_imports_failure(monkeypatch):
    from bropp.build import wine as w

    monkeypatch.setattr(w, "run", lambda cmd, **kw: _result(1, stderr="err"))
    assert pe_imports("foo.exe") == []


def test_detect_installer_nsis(monkeypatch):
    from bropp.build import wine as w

    monkeypatch.setattr(w, "run", lambda cmd, **kw: _result(0, "NullsoftInst ... nsis stuff"))
    assert detect_installer("x.exe") == "nsis"


def test_detect_installer_inno(monkeypatch):
    from bropp.build import wine as w

    monkeypatch.setattr(w, "run", lambda cmd, **kw: _result(0, "Inno Setup wizard"))
    assert detect_installer("x.exe") == "inno"


def test_detect_installer_unknown(monkeypatch):
    from bropp.build import wine as w

    monkeypatch.setattr(w, "run", lambda cmd, **kw: _result(0, "nothing here"))
    assert detect_installer("x.exe") is None


def test_silent_args():
    assert silent_args("nsis") == ["/S"]
    assert silent_args("inno") == ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
    assert silent_args("msi") == ["/qn"]
    assert silent_args(None) == ["/S"]


def test_classify_deps():
    deps = ["mscoree.dll", "vcruntime140.dll", "d3d9.dll", "kernel32.dll"]
    result = classify_deps(deps)
    assert result["dotnet"] == ["mscoree.dll"]
    assert result["vcrun"] == ["vcruntime140.dll"]
    assert result["d3dx"] == ["d3d9.dll"]
    assert "kernel32.dll" not in str(result)  # 系统 DLL 不归类


def test_compat_risks_electron():
    risks = compat_risks(["libcef.dll", "kernel32.dll"], "nsis", 150_000_000)
    assert any("Electron/Chromium/CEF" in r for r in risks)


def test_compat_risks_online_installer():
    risks = compat_risks(["kernel32.dll"], "nsis", 6_000_000)  # 6MB 小安装包
    assert any("在线下载器" in r for r in risks)


def test_compat_risks_clean():
    risks = compat_risks(["kernel32.dll"], "nsis", 150_000_000)
    assert risks == []
