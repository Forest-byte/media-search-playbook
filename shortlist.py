#!/usr/bin/env python3
"""Render a curated shortlist into a clickable cover-card HTML page.

Standard library only. The page is self-contained (inline CSS/JS); cover
images are hotlinked from the source sites and never downloaded.

Input JSON is a "shortlist book":

    {
      "title": "原神·芙宁娜（Furina）色情动画精选清单",
      "subtitle": "18+",
      "generated_at": "2026-12-29",
      "sections": [
        {
          "name": "3D · Iwara",
          "entries": [
            {
              "title": "Video title",
              "creator": "Creator",
              "url": "https://www.iwara.tv/video/XXXXXXXX",
              "thumb": "https://files.iwara.tv/image/thumbnail/.../thumbnail-10.jpg",
              "pop": "❤ 15025 / 761,803 播放",
              "duration": "2:38",
              "note": "胡桃 · Koikatsu",
              "tags": ["furina", "hu_tao"]
            }
          ]
        }
      ]
    }

Also accepted (auto-detected):
  * a video_radar.py JSON ({"sites": {...}}) — converted into one section per site;
  * a bare JSON list of entries — rendered as a single section;
  * {"entries": [...]} — rendered as a single section.

Usage:
    python shortlist.py shortlist.json --out furina_list.html --md furina_list.md
    python shortlist.py data/video-radar/furina-20261229-1719.json --out radar.html
"""

from __future__ import annotations

import argparse
import html
import json
import sys
import urllib.parse
from pathlib import Path

SITE_LABELS = {"iwara": "Iwara", "rule34": "rule34", "e621": "e621"}


def _esc(value: object) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def safe_url(value: object) -> str | None:
    """Return an http(s) URL, normalizing protocol-relative URLs; reject the rest."""
    if not isinstance(value, str):
        return None
    url = value.strip()
    if url.startswith("//"):
        url = f"https:{url}"
    if not url:
        return None
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return url


def fmt_duration(value: object) -> str:
    """Format seconds as m:ss; pass through already-formatted strings."""
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return ""
    seconds: float | None = None
    if isinstance(value, (int, float)):
        seconds = float(value)
    elif isinstance(value, str):
        text = value.strip()
        if text.isdigit():
            seconds = float(text)
        else:
            return text
    if not seconds or seconds <= 0:
        return ""
    seconds = int(round(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def normalize_entry(raw: object, site: str | None = None) -> dict:
    """Normalize a shortlist/radar entry into a plain render-safe dict."""
    if not isinstance(raw, dict):
        raw = {"title": str(raw)}

    ident = raw.get("id")
    title = str(raw.get("title") or "").strip()
    if not title:
        if site and ident not in (None, ""):
            title = f"{site} #{ident}"
        elif ident not in (None, ""):
            title = str(ident)
        else:
            title = "未命名"

    pop = raw.get("pop")
    if pop is None or str(pop).strip() == "":
        score = raw.get("score")
        if isinstance(score, (int, float)) and not isinstance(score, bool):
            label = raw.get("score_label") or "score"
            pop = f"{label} {int(round(float(score)))}"
        elif raw.get("views") is not None:
            try:
                pop = f"{int(float(raw.get('views'))):,} views"
            except (TypeError, ValueError):
                pop = str(raw.get("views"))

    note = raw.get("note")
    if note is None:
        note = "AI" if raw.get("ai") else ""

    tags: list[str] = []
    for tag in raw.get("tags") or []:
        if isinstance(tag, str) and tag.strip():
            tags.append(tag.strip())
        elif isinstance(tag, dict):
            value = tag.get("id") or tag.get("name")
            if value:
                tags.append(str(value))

    return {
        "title": title,
        "creator": str(raw.get("creator") or "").strip(),
        "url": safe_url(raw.get("url")),
        "thumb": safe_url(
            raw.get("thumb")
            or raw.get("thumbnail")
            or raw.get("preview")
            or raw.get("sample")
        ),
        "pop": str(pop if pop is not None else "").strip(),
        "duration": fmt_duration(raw.get("duration")),
        "note": str(note if note is not None else "").strip(),
        "tags": tags,
    }


def from_radar(payload: dict) -> dict:
    """Convert a video_radar.py JSON payload into a shortlist book."""
    sections = []
    for site, block in (payload.get("sites") or {}).items():
        raw_entries = block.get("entries") if isinstance(block, dict) else block
        entries = [normalize_entry(e, site=site) for e in (raw_entries or [])]
        sections.append({"name": SITE_LABELS.get(site, site), "entries": entries})

    captured = payload.get("captured_at") or ""
    if isinstance(captured, str) and "T" in captured:
        captured = captured.replace("T", " ")[:16]
    query = str(payload.get("query") or "").strip()
    return {
        "title": query or "Video Radar",
        "subtitle": "",
        "generated_at": str(captured),
        "sections": sections,
    }


def normalize_book(
    payload: object,
    title: str | None = None,
    subtitle: str | None = None,
    generated_at: str | None = None,
) -> dict:
    """Accept a shortlist book, a radar payload, or a bare list of entries."""
    if isinstance(payload, dict) and isinstance(payload.get("sites"), dict) and "sections" not in payload:
        book = from_radar(payload)
    elif isinstance(payload, list):
        book = {
            "title": "Shortlist",
            "subtitle": "",
            "generated_at": "",
            "sections": [
                {"name": "清单", "entries": [normalize_entry(e) for e in payload]}
            ],
        }
    elif isinstance(payload, dict) and isinstance(payload.get("sections"), list):
        sections = []
        for sec in payload["sections"]:
            if not isinstance(sec, dict):
                continue
            entries = sec.get("entries") if isinstance(sec.get("entries"), list) else []
            sections.append(
                {
                    "name": str(sec.get("name") or sec.get("title") or "未分组"),
                    "entries": [normalize_entry(e) for e in entries],
                }
            )
        book = {
            "title": str(payload.get("title") or "Shortlist"),
            "subtitle": str(payload.get("subtitle") or ""),
            "generated_at": str(payload.get("generated_at") or ""),
            "sections": sections,
        }
    elif isinstance(payload, dict) and isinstance(payload.get("entries"), list):
        book = {
            "title": str(payload.get("title") or "Shortlist"),
            "subtitle": str(payload.get("subtitle") or ""),
            "generated_at": str(payload.get("generated_at") or ""),
            "sections": [
                {
                    "name": str(payload.get("name") or "清单"),
                    "entries": [normalize_entry(e) for e in payload["entries"]],
                }
            ],
        }
    else:
        raise ValueError("unsupported shortlist JSON shape")

    if title is not None:
        book["title"] = title
    if subtitle is not None:
        book["subtitle"] = subtitle
    if generated_at is not None:
        book["generated_at"] = generated_at
    return book


def total_entries(book: dict) -> int:
    return sum(len(sec.get("entries") or []) for sec in (book.get("sections") or []))


HTML_CSS = """
:root {
  color-scheme: dark;
  --bg: #0e1116;
  --panel: #171b23;
  --panel-2: #1d222c;
  --line: #2a3140;
  --text: #e8ecf4;
  --muted: #98a2b3;
  --accent: #8ab4f8;
  --accent-2: #c4a7ff;
  --note: #f2b8b5;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: radial-gradient(circle at top left, #172033 0, var(--bg) 520px);
  color: var(--text);
  font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
}
.wrap { max-width: 1280px; margin: 0 auto; padding: 36px 20px 56px; }
header { margin-bottom: 22px; }
h1 { margin: 0 0 8px; font-size: clamp(24px, 4vw, 34px); letter-spacing: -0.02em; }
.subtitle { margin: 0 0 6px; color: var(--accent); font-size: 15px; }
.meta { margin: 4px 0 14px; color: var(--muted); font-size: 13px; }
.toolbar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.toolbar input {
  flex: 1 1 260px;
  max-width: 420px;
  padding: 9px 12px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: var(--panel);
  color: var(--text);
  font-size: 14px;
}
.toolbar input:focus { outline: 1px solid var(--accent); }
.shown { color: var(--muted); font-size: 13px; }
.section { margin-top: 30px; }
.section[hidden] { display: none !important; }
.section-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 14px; }
.section-head h2 { margin: 0; font-size: 20px; }
.count { color: var(--muted); font-size: 13px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 18px; }
.card {
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 12px;
  transition: transform 140ms ease, border-color 140ms ease;
}
.card[hidden] { display: none !important; }
.card:hover { transform: translateY(-2px); border-color: #3d4a61; }
.cover {
  position: relative;
  display: block;
  aspect-ratio: 16 / 9;
  background: #0a0c11;
  overflow: hidden;
}
.cover img { display: block; width: 100%; height: 100%; object-fit: cover; }
.cover-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--muted);
  font-size: 13px;
}
.cover-empty::after { content: "无封面"; }
.card-body { display: flex; flex: 1; flex-direction: column; gap: 8px; padding: 14px; }
.title {
  color: var(--text);
  text-decoration: none;
  font-size: 15px;
  font-weight: 650;
  line-height: 1.4;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  overflow-wrap: anywhere;
}
a.title:hover { color: var(--accent); }
.creator { color: var(--muted); font-size: 13px; overflow-wrap: anywhere; }
.stats { display: flex; flex-wrap: wrap; gap: 6px; margin-top: auto; }
.stat {
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--panel-2);
  color: #cbd5e1;
  font-size: 12px;
  white-space: nowrap;
}
.stat.score { color: var(--accent-2); }
.note { color: var(--note); font-size: 12px; line-height: 1.5; overflow-wrap: anywhere; }
.tags { display: flex; flex-wrap: wrap; gap: 5px; }
.tag { color: #8b95a7; font-size: 11px; }
.empty { color: var(--muted); padding: 14px 0; }
footer { margin-top: 44px; color: var(--muted); font-size: 12px; line-height: 1.7; }
@media (max-width: 520px) {
  .wrap { padding: 24px 14px 40px; }
  .grid { grid-template-columns: 1fr; }
}
""".strip()

HTML_JS = """
(function () {
  var input = document.getElementById("filter");
  var shown = document.getElementById("shown");
  var cards = Array.prototype.slice.call(document.querySelectorAll(".card"));
  var sections = Array.prototype.slice.call(document.querySelectorAll(".section"));
  var total = cards.length;
  if (!input || !shown) return;
  function apply() {
    var q = input.value.trim().toLowerCase();
    var visible = 0;
    cards.forEach(function (card) {
      var hit = !q || (card.getAttribute("data-search") || "").indexOf(q) !== -1;
      card.hidden = !hit;
      if (hit) visible++;
    });
    sections.forEach(function (sec) {
      var any = Array.prototype.some.call(sec.querySelectorAll(".card"), function (c) { return !c.hidden; });
      sec.hidden = !any;
    });
    shown.textContent = q ? visible + " / " + total + " 项" : total + " 项";
  }
  input.addEventListener("input", apply);
})();
""".strip()


def _render_card(entry: dict) -> str:
    title = entry.get("title") or "未命名"
    url = entry.get("url")
    thumb = entry.get("thumb")

    if thumb:
        img = (
            f'<img src="{_esc(thumb)}" alt="{_esc(title)}" loading="lazy" '
            'referrerpolicy="no-referrer">'
        )
        if url:
            cover = (
                f'<a class="cover" href="{_esc(url)}" target="_blank" '
                f'rel="noopener noreferrer">{img}</a>'
            )
        else:
            cover = f'<div class="cover">{img}</div>'
    else:
        cover = '<div class="cover cover-empty"></div>'

    if url:
        title_html = (
            f'<a class="title" href="{_esc(url)}" target="_blank" '
            f'rel="noopener noreferrer">{_esc(title)}</a>'
        )
    else:
        title_html = f'<span class="title">{_esc(title)}</span>'

    stats = []
    if entry.get("pop"):
        stats.append(f'<span class="stat score">{_esc(entry["pop"])}</span>')
    if entry.get("duration"):
        stats.append(f'<span class="stat">{_esc(entry["duration"])}</span>')

    note_html = (
        f'<div class="note">{_esc(entry["note"])}</div>' if entry.get("note") else ""
    )
    tags_html = (
        '<div class="tags">'
        + "".join(f'<span class="tag">#{_esc(t)}</span>' for t in (entry.get("tags") or []))
        + "</div>"
        if entry.get("tags")
        else ""
    )
    creator_html = (
        f'<div class="creator">{_esc(entry["creator"])}</div>'
        if entry.get("creator")
        else ""
    )

    haystack = " ".join(
        [
            title,
            entry.get("creator") or "",
            entry.get("note") or "",
            " ".join(entry.get("tags") or []),
        ]
    ).lower()

    stats_html = f'<div class="stats">{"".join(stats)}</div>' if stats else ""

    return "".join(
        [
            f'<article class="card" data-search="{_esc(haystack)}">',
            cover,
            '<div class="card-body">',
            title_html,
            creator_html,
            stats_html,
            note_html,
            tags_html,
            "</div>",
            "</article>",
        ]
    )


def render_html(book: dict) -> str:
    """Render the shortlist book as a self-contained clickable HTML page."""
    title = book.get("title") or "Shortlist"
    subtitle = book.get("subtitle") or ""
    generated_at = book.get("generated_at") or ""
    sections = book.get("sections") or []
    total = total_entries(book)

    meta_bits = []
    if generated_at:
        meta_bits.append(f"生成于 {generated_at}")
    meta_bits.append(f"共 {total} 项")
    meta_bits.append("18+ only")
    meta = " · ".join(meta_bits)

    parts = [
        "<!DOCTYPE html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{_esc(title)}</title>",
        "<style>",
        HTML_CSS,
        "</style>",
        "</head>",
        "<body>",
        '<main class="wrap">',
        "<header>",
        f"<h1>{_esc(title)}</h1>",
    ]
    if subtitle:
        parts.append(f'<p class="subtitle">{_esc(subtitle)}</p>')
    parts += [
        f'<p class="meta">{_esc(meta)}</p>',
        '<div class="toolbar">',
        '<input id="filter" type="search" placeholder="筛选标题 / 作者 / 备注…" aria-label="筛选清单">',
        f'<span id="shown" class="shown">{total} 项</span>',
        "</div>",
        "</header>",
    ]

    for sec in sections:
        entries = sec.get("entries") or []
        parts.append('<section class="section">')
        parts.append(
            f'<div class="section-head"><h2>{_esc(sec.get("name") or "未分组")}</h2>'
            f'<span class="count">{len(entries)} 项</span></div>'
        )
        if not entries:
            parts.append('<p class="empty">(空)</p>')
        else:
            parts.append('<div class="grid">')
            for entry in entries:
                parts.append(_render_card(entry))
            parts.append("</div>")
        parts.append("</section>")

    parts += [
        "<footer>",
        "封面图片直接外链自来源站点，本页面不下载、不上传任何媒体；需要联网才能显示封面。"
        " 点击封面或标题跳转到作品页。18+ only；请遵守各站点服务条款与当地法律。",
        "</footer>",
        "</main>",
        "<script>",
        HTML_JS,
        "</script>",
        "</body>",
        "</html>",
    ]
    return "\n".join(parts) + "\n"


def _md_cell(value: object) -> str:
    text = str(value if value is not None else "")
    return text.replace("|", "\\|").replace("\n", " ").strip()


def render_markdown(book: dict) -> str:
    """Render the same shortlist as Markdown tables (one per section)."""
    title = book.get("title") or "Shortlist"
    lines = [f"# {title}", ""]
    if book.get("subtitle"):
        lines += [str(book["subtitle"]), ""]
    meta = []
    if book.get("generated_at"):
        meta.append(f"生成时间：{book['generated_at']}")
    meta.append(f"共 {total_entries(book)} 项")
    meta.append("18+")
    lines += ["- " + " · ".join(meta), ""]

    for sec in book.get("sections") or []:
        entries = sec.get("entries") or []
        lines += [f"## {sec.get('name') or '未分组'}（{len(entries)}）", ""]
        lines.append("| # | 作品 | 作者 | 热度 | 时长 | 备注 | 链接 |")
        lines.append("|---:|---|---|---|---|---|---|")
        for i, e in enumerate(entries, 1):
            link = f"[观看]({e['url']})" if e.get("url") else "-"
            lines.append(
                "| {n} | {title} | {creator} | {pop} | {dur} | {note} | {link} |".format(
                    n=i,
                    title=_md_cell(e.get("title")),
                    creator=_md_cell(e.get("creator")),
                    pop=_md_cell(e.get("pop")),
                    dur=_md_cell(e.get("duration")),
                    note=_md_cell(e.get("note")),
                    link=link,
                )
            )
        lines.append("")
    return "\n".join(lines) + "\n"


def load_shortlist(path: str | Path) -> dict:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return normalize_book(payload)


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description="Render a curated shortlist JSON into a clickable cover-card HTML page."
    )
    parser.add_argument("input", type=Path, help="shortlist JSON (or a video_radar.py JSON)")
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="HTML output path (default: <input stem>.html next to the input)",
    )
    parser.add_argument("--md", type=Path, default=None, help="also write Markdown to this path")
    parser.add_argument("--title", default=None, help="override the page title")
    parser.add_argument("--subtitle", default=None, help="override the subtitle")
    parser.add_argument("--generated-at", default=None, help="override the generated_at label")
    args = parser.parse_args(argv)

    try:
        payload = json.loads(args.input.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        parser.error(f"cannot read shortlist JSON: {exc}")
    try:
        book = normalize_book(
            payload,
            title=args.title,
            subtitle=args.subtitle,
            generated_at=args.generated_at,
        )
    except ValueError as exc:
        parser.error(str(exc))

    out = args.out or args.input.with_suffix(".html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(book), encoding="utf-8")
    print(f"Saved: {out}")

    if args.md:
        args.md.parent.mkdir(parents=True, exist_ok=True)
        args.md.write_text(render_markdown(book), encoding="utf-8")
        print(f"Saved: {args.md}")

    print(
        f"{total_entries(book)} items in {len(book.get('sections') or [])} sections"
    )


if __name__ == "__main__":
    main()
