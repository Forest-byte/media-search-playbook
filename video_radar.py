#!/usr/bin/env python3
"""Video Radar — tag/keyword video search across Iwara, rule34.xxx and e621.

Standard library only (Python 3.11+ for tomllib). No third-party packages.

Usage:
    python video_radar.py "furina hilichurl"
    python video_radar.py "芙宁娜 丘丘人" --limit 15 --exclude-ai
    python video_radar.py "genshin_impact hilichurl" --sites iwara,rule34,e621

Credentials (optional, but rule34 needs them):
    copy config.example.toml to config.toml and fill [rule34], or set
    RULE34_USER_ID / RULE34_API_KEY / E621_USERNAME / E621_API_KEY.
    You can also point MEDIA_SEARCH_CONFIG at an existing media-hunter config.toml.

Output:
    A Markdown digest per site (sorted by popularity) plus JSON/ Markdown
    files under data/video-radar/.  Nothing is downloaded.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11
    tomllib = None

ROOT = Path(__file__).resolve().parent
IWARA_API = "https://api.iwara.tv"
RULE34_API = "https://api.rule34.xxx/index.php"
E621_API = "https://e621.net/posts.json"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
E621_UA = "media-search-playbook/0.1 (video-radar; personal use)"

# Terms -> native tags per site. Unlisted terms are passed through unchanged.
TAG_MAP: dict[str, dict[str, list[str]]] = {
    "芙宁娜": {
        "iwara": ["furina"],
        "rule34": ["furina_(genshin_impact)"],
        "e621": ["furina_(genshin_impact)"],
    },
    "芙芙": {
        "iwara": ["furina"],
        "rule34": ["furina_(genshin_impact)"],
        "e621": ["furina_(genshin_impact)"],
    },
    "furina": {
        "iwara": ["furina"],
        "rule34": ["furina_(genshin_impact)"],
        "e621": ["furina_(genshin_impact)"],
    },
    "focalors": {
        "iwara": ["furina"],
        "rule34": ["furina_(genshin_impact)"],
        "e621": ["furina_(genshin_impact)"],
    },
    "丘丘人": {"iwara": ["hilichurl"], "rule34": ["hilichurl"], "e621": ["hilichurl"]},
    "hilichurl": {"iwara": ["hilichurl"], "rule34": ["hilichurl"], "e621": ["hilichurl"]},
    "丘丘暴徒": {"iwara": ["mitachurl"], "rule34": ["mitachurl"], "e621": ["mitachurl"]},
    "mitachurl": {"iwara": ["mitachurl"], "rule34": ["mitachurl"], "e621": ["mitachurl"]},
    "原神": {
        "iwara": ["genshin_impact"],
        "rule34": ["genshin_impact"],
        "e621": ["genshin_impact"],
    },
    "genshin": {
        "iwara": ["genshin_impact"],
        "rule34": ["genshin_impact"],
        "e621": ["genshin_impact"],
    },
    "genshin_impact": {
        "iwara": ["genshin_impact"],
        "rule34": ["genshin_impact"],
        "e621": ["genshin_impact"],
    },
    "胡桃": {"iwara": ["hu_tao"], "rule34": ["hu_tao"], "e621": ["hu_tao_(genshin_impact)"]},
    "hu_tao": {"iwara": ["hu_tao"], "rule34": ["hu_tao"], "e621": ["hu_tao_(genshin_impact)"]},
    "阿蕾奇诺": {
        "iwara": ["arlecchino"],
        "rule34": ["arlecchino_(genshin_impact)"],
        "e621": ["arlecchino_(genshin_impact)"],
    },
    "arlecchino": {
        "iwara": ["arlecchino"],
        "rule34": ["arlecchino_(genshin_impact)"],
        "e621": ["arlecchino_(genshin_impact)"],
    },
    "3d": {"iwara": ["3d"], "rule34": ["3d"], "e621": ["3d_(artwork)"]},
}

SITE_LABELS = {
    "iwara": "Iwara (3D animation)",
    "rule34": "rule34.xxx",
    "e621": "e621",
}


def resolve_tags(site: str, terms: list[str]) -> list[str]:
    """Map user terms to native tags for one site; split whitespace/comma phrases."""
    tags: list[str] = []

    def add(term: str) -> None:
        entry = TAG_MAP.get(term) or TAG_MAP.get(term.lower())
        if entry and site in entry:
            tags.extend(entry[site])
        elif term:
            tags.append(term)

    for raw in terms:
        term = raw.strip()
        if not term:
            continue
        if TAG_MAP.get(term) or TAG_MAP.get(term.lower()):
            add(term)
        else:
            for part in re.split(r"[\s,]+", term):
                if part:
                    add(part)
    return list(dict.fromkeys(tags))


def looks_ai(title: str, tags: list[str]) -> bool:
    blob = f"{title or ''} {' '.join(tags or [])}"
    return bool(
        re.search(r"ai[_ -]?(?:generated|assisted|art|images?)", blob, re.I)
        or "ai生成" in blob
        or "ai绘画" in blob
    )


def fmt_duration(seconds) -> str:
    try:
        total = int(round(float(seconds)))
    except (TypeError, ValueError):
        return "-"
    if total <= 0:
        return "-"
    return f"{total // 60}:{total % 60:02d}"


def _get_json(url: str, headers: dict | None = None, timeout: int = 30):
    """GET JSON with a couple of retries. Returns [] for an empty 2xx body."""
    request_headers = {"User-Agent": UA}
    if headers:
        request_headers.update(headers)
    last: Exception | None = None
    for _ in range(3):
        try:
            request = urllib.request.Request(url, headers=request_headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                text = response.read().decode("utf-8", errors="replace").strip()
                return json.loads(text) if text else []
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (400, 401, 403, 404):
                break
        except Exception as exc:  # noqa: BLE001 - retry transient failures
            last = exc
    if last is not None:
        raise last
    return []


def load_credentials() -> dict:
    """Environment overrides; then MEDIA_SEARCH_CONFIG, ./config.toml, user config."""
    creds = {
        "rule34": {
            "user_id": os.environ.get("RULE34_USER_ID", "").strip(),
            "api_key": os.environ.get("RULE34_API_KEY", "").strip(),
        },
        "e621": {
            "username": os.environ.get("E621_USERNAME", "").strip(),
            "api_key": os.environ.get("E621_API_KEY", "").strip(),
        },
    }
    candidates = []
    if os.environ.get("MEDIA_SEARCH_CONFIG"):
        candidates.append(Path(os.environ["MEDIA_SEARCH_CONFIG"]).expanduser())
    candidates += [
        ROOT / "config.toml",
        Path.home() / ".config" / "media-search-playbook" / "config.toml",
    ]
    for path in candidates:
        if not path.is_file():
            continue
        if tomllib is None:
            print("[warn] Python < 3.11: cannot read config.toml", file=sys.stderr)
            break
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8-sig"))
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] cannot read {path}: {exc}", file=sys.stderr)
            break
        # Accept either our flat layout ([rule34]) or media-hunter's ([sites.rule34]).
        sections = raw.get("sites") if isinstance(raw.get("sites"), dict) else raw
        for site in ("rule34", "e621"):
            section = sections.get(site)
            if not isinstance(section, dict):
                continue
            for key in creds[site]:
                if not creds[site].get(key) and section.get(key) is not None:
                    creds[site][key] = str(section[key]).strip()
        break
    return creds


# --------------------------------------------------------------------------
# Iwara
# --------------------------------------------------------------------------


def _iwara_entry(raw: dict) -> dict:
    user = raw.get("user") or {}
    file_info = raw.get("file") or {}
    slug = raw.get("slug") or ""
    pid = str(raw.get("id") or "")
    tags = [
        str(tag.get("id"))
        for tag in (raw.get("tags") or [])
        if isinstance(tag, dict) and tag.get("id")
    ]
    title = raw.get("title") or f"iwara {pid}"
    url = f"https://www.iwara.tv/video/{pid}" + (f"/{slug}" if slug else "")
    return {
        "site": "iwara",
        "id": pid,
        "title": title,
        "url": url,
        "creator": user.get("name") or user.get("username") or "",
        "score": raw.get("numLikes") or 0,
        "score_label": "likes",
        "views": raw.get("numViews"),
        "duration": file_info.get("duration"),
        "rating": raw.get("rating") or "",
        "tags": tags,
        "ai": looks_ai(title, tags),
        "created": raw.get("createdAt"),
    }


def search_iwara(
    terms: list[str], limit: int, min_score: float | None = None, exclude_ai: bool = False
) -> list[dict]:
    """Iwara's search parameter is tags=tag1,tag2 (comma = AND); query= is ignored."""
    tags = resolve_tags("iwara", terms)
    if not tags:
        return []
    entries: list[dict] = []
    page = 0
    while len(entries) < limit and page < 10:
        query = urllib.parse.urlencode({"tags": ",".join(tags), "page": page})
        data = _get_json(f"{IWARA_API}/videos?{query}")
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list) or not results:
            break
        for raw in results:
            if not isinstance(raw, dict) or not raw.get("id"):
                continue
            entry = _iwara_entry(raw)
            if min_score is not None and entry["score"] < min_score:
                continue
            if exclude_ai and entry["ai"]:
                continue
            entries.append(entry)
        if len(results) < 32:
            break
        page += 1
    entries.sort(key=lambda e: (e.get("score") or 0), reverse=True)
    return entries[:limit]


# --------------------------------------------------------------------------
# rule34.xxx
# --------------------------------------------------------------------------


def _rule34_entry(raw: dict) -> dict | None:
    file_url = str(raw.get("file_url") or "")
    ext = file_url.rsplit(".", 1)[-1].split("?")[0].lower() if "." in file_url else ""
    if ext not in {"mp4", "webm"}:
        return None
    pid = str(raw.get("id") or "")
    tags = str(raw.get("tags") or "").split()
    title = str(raw.get("title") or "").strip() or f"rule34 #{pid}"
    return {
        "site": "rule34",
        "id": pid,
        "title": title,
        "url": f"https://rule34.xxx/index.php?page=post&s=view&id={pid}",
        "creator": str(raw.get("owner") or ""),
        "score": float(raw.get("score") or 0),
        "score_label": "score",
        "views": None,
        "duration": None,
        "rating": str(raw.get("rating") or ""),
        "tags": tags,
        "ai": looks_ai(title, tags),
        "created": None,
    }


def search_rule34(
    terms: list[str],
    limit: int,
    min_score: float | None = None,
    exclude_ai: bool = False,
    creds: dict | None = None,
) -> list[dict]:
    creds = creds or {}
    user_id = str(creds.get("user_id") or "").strip()
    api_key = str(creds.get("api_key") or "").strip()
    if not user_id or not api_key:
        print(
            "[warn] rule34 skipped: set RULE34_USER_ID / RULE34_API_KEY or config.toml [rule34]",
            file=sys.stderr,
        )
        return []
    tags = resolve_tags("rule34", terms)
    if not tags:
        return []
    params = {
        "page": "dapi",
        "s": "post",
        "q": "index",
        "json": "1",
        "tags": " ".join(tags),
        "limit": str(min(limit * 5, 1000)),
        "pid": "0",
        "user_id": user_id,
        "api_key": api_key,
    }
    data = _get_json(f"{RULE34_API}?{urllib.parse.urlencode(params)}")
    if isinstance(data, dict):
        message = data.get("error") or data.get("message") or "API error"
        raise RuntimeError(f"rule34: {message}")
    if not isinstance(data, list):
        raise RuntimeError("rule34: unexpected response")
    entries: list[dict] = []
    for raw in data:
        if not isinstance(raw, dict):
            continue
        entry = _rule34_entry(raw)
        if entry is None:
            continue
        if min_score is not None and entry["score"] < min_score:
            continue
        if exclude_ai and entry["ai"]:
            continue
        entries.append(entry)
    entries.sort(key=lambda e: e["score"], reverse=True)
    return entries[:limit]


# --------------------------------------------------------------------------
# e621
# --------------------------------------------------------------------------


def _e621_entry(raw: dict) -> dict | None:
    """Accept both the classic {posts: [...]} shape and the newer top-level list."""
    tags_field = raw.get("tags")
    if isinstance(tags_field, dict):
        tags = [str(tag) for group in tags_field.values() if isinstance(group, list) for tag in group]
        artists = list(tags_field.get("artist") or [])
    elif isinstance(tags_field, list):
        tags = [str(tag) for tag in tags_field]
        artists = []
    else:
        tags = []
        artists = []

    file_info = raw.get("file")
    if isinstance(file_info, dict) and file_info.get("ext"):
        # Classic shape
        ext = str(file_info.get("ext") or "")
        score_obj = raw.get("score") or {}
        score_total = score_obj.get("total") if isinstance(score_obj, dict) else None
        duration = file_info.get("duration")
    else:
        # 2026+ shape: files.{meta,original,preview}, stats.score, flat tags
        files = raw.get("files") if isinstance(raw.get("files"), dict) else {}
        meta = files.get("meta") if isinstance(files.get("meta"), dict) else {}
        ext = str(meta.get("ext") or "")
        stats = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
        score_obj = stats.get("score") if isinstance(stats.get("score"), dict) else {}
        score_total = score_obj.get("total")
        duration = meta.get("duration")
    if ext not in {"mp4", "webm"}:
        return None

    pid = str(raw.get("id") or "")
    title = str(raw.get("title") or "").strip() or f"e621 #{pid}"
    creator = str(artists[0]) if artists else str(raw.get("uploader_name") or "")
    return {
        "site": "e621",
        "id": pid,
        "title": title,
        "url": f"https://e621.net/posts/{pid}",
        "creator": creator,
        "score": float(score_total or 0),
        "score_label": "score",
        "views": None,
        "duration": duration,
        "rating": str(raw.get("rating") or ""),
        "tags": tags,
        "ai": looks_ai(title, tags),
        "created": raw.get("created_at"),
    }


def search_e621(
    terms: list[str],
    limit: int,
    min_score: float | None = None,
    exclude_ai: bool = False,
    creds: dict | None = None,
) -> list[dict]:
    creds = creds or {}
    tags = resolve_tags("e621", terms)
    if not tags:
        return []
    headers = {"User-Agent": E621_UA}
    username = str(creds.get("username") or "").strip()
    api_key = str(creds.get("api_key") or "").strip()
    if username and api_key:
        token = base64.b64encode(f"{username}:{api_key}".encode()).decode()
        headers["Authorization"] = f"Basic {token}"
    params = {"tags": " ".join(tags), "limit": str(min(limit * 5, 320)), "page": "1"}
    data = _get_json(f"{E621_API}?{urllib.parse.urlencode(params)}", headers=headers)
    if isinstance(data, list):
        posts = data
    elif isinstance(data, dict) and isinstance(data.get("posts"), list):
        posts = data["posts"]
    else:
        raise RuntimeError("e621: unexpected response (missing posts list)")
    entries: list[dict] = []
    for raw in posts:
        if not isinstance(raw, dict):
            continue
        entry = _e621_entry(raw)
        if entry is None:
            continue
        if min_score is not None and entry["score"] < min_score:
            continue
        if exclude_ai and entry["ai"]:
            continue
        entries.append(entry)
    entries.sort(key=lambda e: e["score"], reverse=True)
    return entries[:limit]


# --------------------------------------------------------------------------
# Rendering / CLI
# --------------------------------------------------------------------------


def render_markdown(terms: list[str], per_site: dict[str, list[dict]]) -> str:
    lines = [
        f"## Video Radar: {' '.join(terms)}",
        "",
        f"- Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- Sources: {' / '.join(SITE_LABELS.get(site, site) for site in per_site)}",
        "",
    ]
    for site, entries in per_site.items():
        lines.append(f"### {SITE_LABELS.get(site, site)} ({len(entries)})")
        lines.append("")
        if not entries:
            lines += ["(no results)", ""]
            continue
        lines.append("| # | Title | Creator | Popularity | Duration | Rating | Link |")
        lines.append("|---:|---|---|---:|---|---|---|")
        for index, entry in enumerate(entries, 1):
            title = (entry.get("title") or "").replace("|", "\\|").replace("\n", " ")
            score = int(round(entry.get("score") or 0))
            lines.append(
                f"| {index} | [{title}]({entry['url']}) | {entry.get('creator') or '-'} | "
                f"{entry.get('score_label', '')} {score} | "
                f"{fmt_duration(entry.get('duration'))} | {entry.get('rating') or '-'} | `{entry['id']}` |"
            )
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("terms", nargs="+", help="search terms, e.g. 芙宁娜 丘丘人 / furina hilichurl")
    parser.add_argument("--sites", default="iwara,rule34,e621", help="comma list: iwara,rule34,e621")
    parser.add_argument("--limit", type=int, default=15, help="max results per site")
    parser.add_argument("--min-score", type=float, default=None, help="minimum popularity (likes for Iwara, score elsewhere)")
    parser.add_argument("--exclude-ai", action="store_true", help="drop AI-generated items")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "data" / "video-radar")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sites = [s.strip().lower() for s in args.sites.split(",") if s.strip()]
    unknown = [s for s in sites if s not in {"iwara", "rule34", "e621"}]
    if unknown:
        parser.error(f"unsupported site(s): {', '.join(unknown)}")

    creds = load_credentials()
    per_site: dict[str, list[dict]] = {}
    for site in sites:
        try:
            if site == "iwara":
                per_site[site] = search_iwara(args.terms, args.limit, args.min_score, args.exclude_ai)
            elif site == "rule34":
                per_site[site] = search_rule34(
                    args.terms, args.limit, args.min_score, args.exclude_ai, creds["rule34"]
                )
            elif site == "e621":
                per_site[site] = search_e621(
                    args.terms, args.limit, args.min_score, args.exclude_ai, creds["e621"]
                )
        except Exception as exc:  # noqa: BLE001 - one site failing should not kill the radar
            print(f"[warn] {site} query failed: {exc}", file=sys.stderr)
            per_site[site] = []

    markdown = render_markdown(args.terms, per_site)
    print(markdown)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "-", "-".join(args.terms)).strip("-") or "query"
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    md_path = args.out_dir / f"{slug}-{stamp}.md"
    json_path = args.out_dir / f"{slug}-{stamp}.json"
    md_path.write_text(markdown + "\n", encoding="utf-8")
    payload = {
        "query": " ".join(args.terms),
        "captured_at": datetime.now().isoformat(timespec="seconds"),
        "filters": {
            "sites": sites,
            "limit": args.limit,
            "min_score": args.min_score,
            "exclude_ai": args.exclude_ai,
        },
        "sites": {
            site: {"tags": resolve_tags(site, args.terms), "entries": entries}
            for site, entries in per_site.items()
        },
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved: {md_path}\nSaved: {json_path}")


if __name__ == "__main__":
    main()
