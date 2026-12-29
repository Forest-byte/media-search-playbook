#!/usr/bin/env python3
"""把 E-Hentai 搜索 JSON 整理成 Markdown 清单。

用法:
    python roundup.py data/xxx.json [--out result.md]

输入支持 MCP 原始返回 {"result": {"galleries": [...]}}、{"galleries": [...]} 或直接 [...]
输出按「手绘 / AI 生成」分组，组内按评分、页数降序。
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

AI_RE = re.compile(r"ai[\s_-]*generated", re.I)


def load_galleries(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("result"), dict):
        data = data["result"]
    items = data.get("galleries", []) if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise SystemExit(f"无法识别输入格式: {path}")
    return [g for g in items if isinstance(g, dict) and g.get("url")]


def is_ai(gallery: dict) -> bool:
    haystack = " ".join(gallery.get("tags", [])) + " " + (gallery.get("title") or "")
    return bool(AI_RE.search(haystack))


def sort_key(gallery: dict) -> tuple:
    return (-(gallery.get("rating") or 0), -(gallery.get("pages") or 0))


def render(title: str, galleries: list[dict]) -> str:
    hand = sorted([g for g in galleries if not is_ai(g)], key=sort_key)
    ai = sorted([g for g in galleries if is_ai(g)], key=sort_key)
    lines = [
        f"## {title}（共 {len(galleries)} 部：手绘 {len(hand)} / AI {len(ai)}）",
        "",
        "> 页数与评分为搜索列表值（评分可能四舍五入）；正式引用前用 eh_get_gallery_detail 核对。",
        "",
        f"### 手绘 / Artist CG（{len(hand)}）",
        "",
    ]
    lines.extend(table(hand))
    lines += ["", f"### AI 生成（{len(ai)}）", ""]
    lines.extend(table(ai))
    return "\n".join(lines)


def table(galleries: list[dict]) -> list[str]:
    if not galleries:
        return ["（无）"]
    lines = ["| 标题 | 页数 | 评分 | 分类 | 链接 |", "|---|---:|---:|---|---|"]
    for g in galleries:
        title = (g.get("title") or "").replace("|", "\\|")
        pages = g.get("pages") if g.get("pages") is not None else "-"
        rating = g.get("rating") if g.get("rating") is not None else "-"
        lines.append(
            f"| [{title}]({g['url']}) | {pages} | {rating} | {g.get('category') or '-'} | "
            f"{g.get('gid', '')} |"
        )
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="E-Hentai 搜索 JSON")
    parser.add_argument("--out", type=Path, help="写入 Markdown 文件（默认打印到标准输出）")
    args = parser.parse_args()

    galleries = load_galleries(args.input)
    md = render(args.input.stem, galleries) + "\n"
    if args.out:
        args.out.write_text(md, encoding="utf-8")
    else:
        print(md)


if __name__ == "__main__":
    main()
