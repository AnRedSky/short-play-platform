"""前端 service 层接口盘点。

只解析 `web/src/services/**/*.ts` 中 `http.<verb>(...)` 调用里出现的路径字面量，
用于和后端运行时 OpenAPI 做对齐核对。这里不做 TypeScript 语法分析，
但会按括号配对截取整个调用参数区，因此三元表达式里的 mock / real 两条路径都能识别。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SERVICE_GLOB = "web/src/services/**/*.ts"
CALL_PATTERN = re.compile(r"\bhttp\.(get|list|post|patch|del|delete|put)\s*(?:<[^<>]*>)?\s*\(")
VERB_METHOD = {
    "get": "GET",
    "list": "GET",
    "post": "POST",
    "patch": "PATCH",
    "put": "PUT",
    "del": "DELETE",
    "delete": "DELETE",
}


@dataclass
class CallSite:
    file: str
    line: int
    method: str
    literals: list[str] = field(default_factory=list)

    @property
    def paths(self) -> list[str]:
        return [normalize_path(item) for item in self.literals]


def normalize_path(path: str) -> str:
    """把模板串与路径参数统一成 `{param}`，忽略查询串。"""
    path = re.sub(r"\$\{[^}]*\}", "{param}", path)
    path = re.sub(r"\{[^}]*\}", "{param}", path)
    path = path.split("?", 1)[0]
    return path.rstrip("/") or "/"


def _literals(text: str) -> list[str]:
    """按引号类型逐个提取字符串字面量（支持模板串里的 `${...}`）。"""
    found: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char not in "`'\"":
            index += 1
            continue
        quote = char
        cursor = index + 1
        buffer: list[str] = []
        while cursor < len(text):
            current = text[cursor]
            if current == "\\" and cursor + 1 < len(text):
                buffer.append(text[cursor + 1])
                cursor += 2
                continue
            if current == quote:
                break
            buffer.append(current)
            cursor += 1
        value = "".join(buffer)
        if value.startswith("/"):
            found.append(value)
        index = cursor + 1
    return found


def _arguments(text: str, start: int) -> str:
    """从 `(` 之后开始按括号配对截取调用参数。"""
    depth = 1
    index = start
    while index < len(text):
        char = text[index]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return text[start:index]
        index += 1
    return text[start:]


def scan(root: Path) -> list[CallSite]:
    sites: list[CallSite] = []
    for path in sorted(root.glob(SERVICE_GLOB)):
        text = path.read_text(encoding="utf-8")
        for match in CALL_PATTERN.finditer(text):
            verb = match.group(1)
            arguments = _arguments(text, match.end())
            literals = _literals(arguments)
            if not literals:
                continue
            sites.append(
                CallSite(
                    file=path.relative_to(root).as_posix(),
                    line=text[: match.start()].count("\n") + 1,
                    method=VERB_METHOD[verb],
                    literals=literals,
                )
            )
    return sites


def backend_routes(app: Any, api_prefix: str = "/api/v1") -> set[tuple[str, str]]:
    routes: set[tuple[str, str]] = set()
    for raw_path, operations in app.openapi().get("paths", {}).items():
        trimmed = raw_path[len(api_prefix) :] if raw_path.startswith(api_prefix) else raw_path
        for method in operations:
            routes.add((method.upper(), normalize_path(trimmed)))
    return routes


def classify(
    sites: list[CallSite], routes: set[tuple[str, str]]
) -> tuple[list[CallSite], list[CallSite]]:
    """按调用点判定：任一分支路径命中后端即视为已对齐。"""
    aligned: list[CallSite] = []
    unmatched: list[CallSite] = []
    paths = {path for _, path in routes}
    for site in sites:
        if any(item in paths for item in site.paths):
            aligned.append(site)
        else:
            unmatched.append(site)
    return aligned, unmatched
