"""写接口必须自己提交事务。

请求级数据库会话只在结束时关闭、不会自动提交：缺少 ``db.commit()`` 的路由在
单元测试里通常看不出来（同一个会话还能读到未提交数据），但真实部署里刷新页面
就全没了。这里按源码静态检查兜住这个不变式。
"""

import pathlib
import re

ROUTES_ROOT = pathlib.Path(__file__).resolve().parents[2] / "src" / "app" / "domains"
WRITE_ROUTE = re.compile(r'@router\.(post|patch|put|delete)\("([^"]+)"')

# 用 POST 只是为了把密钥放进请求体而不是查询串，本身不写库的端点。
READ_ONLY_POST_ROUTES = {
    ("router.py", "POST", "/providers/discover-models"),
    # 提交前门禁预检：只读五项检查，不写任何表。
    ("router.py", "POST", "/shots/{shot_id}/generation-check"),
}


def _write_blocks():
    for path in sorted(ROUTES_ROOT.rglob("router.py")):
        text = path.read_text(encoding="utf-8")
        for block in re.split(r"(?=@router\.)", text):
            match = WRITE_ROUTE.match(block)
            if match:
                yield path, match.group(1).upper(), match.group(2), block


def test_every_write_route_commits_or_delegates() -> None:
    missing: list[str] = []
    for path, method, route, block in _write_blocks():
        # 委派给共用实现的处理器在共用函数里提交。
        if "commit()" in block or re.search(r"\n\s+return _(?!\w*404)", block):
            continue
        if (path.name, method, route) in READ_ONLY_POST_ROUTES:
            continue
        missing.append(f"{path.name} {method} {route}")
    assert missing == [], f"以下写接口没有提交事务：{missing}"
