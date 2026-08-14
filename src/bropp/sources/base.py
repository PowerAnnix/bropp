"""渠道适配器：包从哪来、怎么查。

统一接口（后续实现 search/install 时正式化）：
- search(term) -> 候选列表
- available(name) -> 确切包名是否存在于该渠道
"""

from __future__ import annotations
