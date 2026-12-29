#!/usr/bin/env python3
"""Video Radar — tag/keyword video search across Iwara, rule34.xxx and e621.

Standard library only (Python 3.11+ for tomllib). No third-party packages.

Usage:
    python video_radar.py "furina hilichurl"
    python video_radar.py "芙宁娜 丘丘人" --limit 15 --exclude-ai
    python video_radar.py "genshin_impact hilichurl" --sites iwara,rule34,e621
    python video_radar.py --lookup-image cover.png

Credentials (optional, but rule34 needs them):
    copy config.example.toml to config.toml and fill [rule34], or set
    RULE34_USER_ID / RULE34_API_KEY / E621_USERNAME / E621_API_KEY.
    You can also point MEDIA_SEARCH_CONFIG at an existing media-hunter config.toml.

Output:
    A Markdown digest per site (sorted by popularity) plus Markdown, JSON and
    cover-card HTML files under data/video-radar/.  Nothing is downloaded.
    --lookup-image hashes a local file and emits hash-based source-search links.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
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
EHENTAI_URL = "https://e-hentai.org/"
SAUCENAO_URL = "https://saucenao.com/search.php"
IQDB_URL = "https://iqdb.org/"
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

LOOKUP_LABELS = {
    "saucenao": "SauceNAO",
    "iqdb": "IQDB",
    "e621_md5": "e621 MD5",
    "ehentai_exact": "E-Hentai SHA-1",
    "ehentai_similar": "E-Hentai similar",
}

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp")


def _safe_http_url(value: object) -> str | None:
    """Return an http(s) URL, normalizing protocol-relative URLs; reject the rest."""
    if not isinstance(value, str):
        return None
    url = value.strip()
    if url.startswith("//"):
        url = f"https:{url}"
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return url


def _image_url(value: object) -> str | None:
    """Accept an http(s) URL that looks like a still image."""
    url = _safe_http_url(value)
    if not url:
        return None
    path = urllib.parse.urlsplit(url).path.lower()
    return url if path.endswith(IMAGE_EXTENSIONS) else None


def _pick_image(fields: object) -> str | None:
    """Pick the first image URL from e621-style {jpg, webp, url} containers."""
    if not isinstance(fields, dict):
        return None
    for key in ("jpg", "webp", "url"):
        url = _image_url(fields.get(key))
        if url:
            return url
    return None


def _norm_hash(value: object, length: int) -> str | None:
    if not isinstance(value, str):
        return None
    digest = value.strip().lower()
    if re.fullmatch(rf"[0-9a-f]{{{length}}}", digest):
        return digest
    return None


def lookup_links(
    thumbnail: str | None = None,
    preview: str | None = None,
    md5: str | None = None,
    sha1: str | None = None,
) -> dict[str, str]:
    """Build read-only source-lookup links. Nothing is uploaded or fetched here."""
    links: dict[str, str] = {}
    image = _image_url(preview) or _image_url(thumbnail)
    if image:
        encoded = urllib.parse.quote(image, safe="")
        links["saucenao"] = f"{SAUCENAO_URL}?url={encoded}"
        links["iqdb"] = f"{IQDB_URL}?url={encoded}"
    md5_digest = _norm_hash(md5, 32)
    if md5_digest:
        query = urllib.parse.quote(f"md5:{md5_digest}", safe="")
        links["e621_md5"] = f"https://e621.net/posts?tags={query}"
    sha1_digest = _norm_hash(sha1, 40)
    if sha1_digest:
        links["ehentai_exact"] = f"{EHENTAI_URL}?f_shash={sha1_digest}"
        links["ehentai_similar"] = f"{EHENTAI_URL}?f_shash={sha1_digest}&fs_similar=on"
    return links


def title_matches(title: str, filters: list[str] | None) -> bool:
    """Case-insensitive title filter. Multiple filters are AND-ed."""
    if not filters:
        return True
    haystack = (title or "").casefold()
    return all(needle.casefold() in haystack for needle in filters if needle)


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
    thumbnail = _safe_http_url(raw.get("customThumbnail")) or _safe_http_url(raw.get("thumbnail"))
    if not thumbnail and file_info.get("id"):
        thumb_index = raw.get("thumbnail")
        if isinstance(thumb_index, (int, str)) and str(thumb_index).isdigit():
            thumbnail = (
                f"https://files.iwara.tv/image/thumbnail/{file_info['id']}/"
                f"thumbnail-{int(thumb_index):02d}.jpg"
            )
    thumbnail = _safe_http_url(thumbnail)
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
        "thumbnail": thumbnail,
        "preview": None,
        "md5": None,
        "lookup": lookup_links(thumbnail=thumbnail),
    }


def search_iwara(
    terms: list[str],
    limit: int,
    min_score: float | None = None,
    exclude_ai: bool = False,
    title_filters: list[str] | None = None,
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
            if not title_matches(entry["title"], title_filters):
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
    thumbnail = _image_url(raw.get("preview_url")) or _image_url(raw.get("sample_url"))
    preview = _image_url(raw.get("sample_url"))
    if preview == thumbnail:
        preview = None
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
        "thumbnail": thumbnail,
        "preview": preview,
        "md5": None,
        "lookup": lookup_links(thumbnail=thumbnail, preview=preview),
    }


def search_rule34(
    terms: list[str],
    limit: int,
    min_score: float | None = None,
    exclude_ai: bool = False,
    creds: dict | None = None,
    title_filters: list[str] | None = None,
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
        "limit": str(min(limit * (10 if title_filters else 5), 1000)),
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
        if not title_matches(entry["title"], title_filters):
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

    file_info = raw.get("file") if isinstance(raw.get("file"), dict) else {}
    if file_info.get("ext"):
        # Classic shape
        ext = str(file_info.get("ext") or "")
        score_obj = raw.get("score") or {}
        score_total = score_obj.get("total") if isinstance(score_obj, dict) else None
        duration = file_info.get("duration")
        thumbnail = _pick_image(raw.get("preview"))
        preview = _pick_image(raw.get("sample"))
        if not preview:
            preview = _image_url(file_info.get("url"))
        md5 = file_info.get("md5")
    else:
        # 2026+ shape: files.{meta,original,preview}, stats.score, flat tags
        files = raw.get("files") if isinstance(raw.get("files"), dict) else {}
        meta = files.get("meta") if isinstance(files.get("meta"), dict) else {}
        original = files.get("original") if isinstance(files.get("original"), dict) else {}
        ext = str(meta.get("ext") or "")
        stats = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
        score_obj = stats.get("score") if isinstance(stats.get("score"), dict) else {}
        score_total = score_obj.get("total")
        duration = meta.get("duration")
        thumbnail = _pick_image(files.get("preview"))
        preview = _pick_image(files.get("sample"))
        if not preview:
            preview = _image_url(original.get("url"))
        md5 = meta.get("md5")
    if ext not in {"mp4", "webm"}:
        return None

    thumbnail = thumbnail or preview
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
        "thumbnail": thumbnail,
        "preview": preview,
        "md5": md5,
        "lookup": lookup_links(thumbnail=thumbnail, preview=preview, md5=md5),
    }


def search_e621(
    terms: list[str],
    limit: int,
    min_score: float | None = None,
    exclude_ai: bool = False,
    creds: dict | None = None,
    title_filters: list[str] | None = None,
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
    params = {
        "tags": " ".join(tags),
        "limit": str(min(limit * (10 if title_filters else 5), 320)),
        "page": "1",
    }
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
        if not title_matches(entry["title"], title_filters):
            continue
        entries.append(entry)
    entries.sort(key=lambda e: e["score"], reverse=True)
    return entries[:limit]


# --------------------------------------------------------------------------
# Rendering / CLI
# --------------------------------------------------------------------------


def _esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _md_escape(value: object) -> str:
    text = str(value or "")
    return (
        text.replace("\\", "\\\\")
        .replace("|", "\\|")
        .replace("[", "\\[")
        .replace("]", "\\]")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def _lookup_links_md(entry: dict) -> str:
    links = entry.get("lookup") or {}
    parts = []
    for key, label in LOOKUP_LABELS.items():
        url = _safe_http_url(links.get(key))
        if url:
            parts.append(f"[{label}]({url})")
    return " / ".join(parts) or "-"


def render_markdown(
    terms: list[str],
    per_site: dict[str, list[dict]],
    generated_at: datetime | None = None,
    title_filters: list[str] | None = None,
) -> str:
    generated_at = generated_at or datetime.now()
    lines = [
        f"## Video Radar: {' '.join(terms)}",
        "",
        f"- Generated: {generated_at.strftime('%Y-%m-%d %H:%M')}",
        f"- Sources: {' / '.join(SITE_LABELS.get(site, site) for site in per_site)}",
    ]
    if title_filters:
        lines.append(f"- Title filter: {' AND '.join(title_filters)}")
    lines.append("")
    for site, entries in per_site.items():
        lines.append(f"### {SITE_LABELS.get(site, site)} ({len(entries)})")
        lines.append("")
        if not entries:
            lines += ["(no results)", ""]
            continue
        lines.append("| # | Title | Creator | Popularity | Duration | Rating | Source lookup | ID |")
        lines.append("|---:|---|---|---:|---|---|---|---|")
        for index, entry in enumerate(entries, 1):
            title = _md_escape(entry.get("title") or f"{site} #{entry.get('id', '')}")
            creator = _md_escape(entry.get("creator") or "-")
            rating = _md_escape(entry.get("rating") or "-")
            url = _safe_http_url(entry.get("url")) or ""
            score = int(round(entry.get("score") or 0))
            lines.append(
                f"| {index} | [{title}]({url}) | {creator} | "
                f"{entry.get('score_label', '')} {score} | "
                f"{fmt_duration(entry.get('duration'))} | {rating} | "
                f"{_lookup_links_md(entry)} | `{_md_escape(entry.get('id'))}` |"
            )
        lines.append("")
    return "\n".join(lines)


def hash_image(path: str | Path) -> dict:
    """Compute SHA-1 and MD5 locally without loading the whole file into memory."""
    file_path = Path(path)
    sha1 = hashlib.sha1()
    md5 = hashlib.md5()
    size = 0
    with file_path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            sha1.update(chunk)
            md5.update(chunk)
    return {
        "file": file_path.name,
        "size": size,
        "sha1": sha1.hexdigest(),
        "md5": md5.hexdigest(),
    }


def collect_image_lookup(paths: list[str]) -> list[dict]:
    """Hash local images and attach hash-based source lookup links."""
    images: list[dict] = []
    for raw_path in paths:
        path = Path(raw_path).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"image not found: {raw_path}")
        info = hash_image(path)
        info["lookup"] = lookup_links(md5=info["md5"], sha1=info["sha1"])
        images.append(info)
    return images


def render_image_lookup(images: list[dict], generated_at: datetime | None = None) -> str:
    generated_at = generated_at or datetime.now()
    lines = [
        "## Image Source Lookup",
        "",
        f"- Generated: {generated_at.strftime('%Y-%m-%d %H:%M')}",
        "- Hashes were computed locally; no file was uploaded.",
        "",
        "| File | Bytes | SHA-1 | MD5 | Source lookup |",
        "|---|---:|---|---|---|",
    ]
    for info in images:
        links = _lookup_links_md({"lookup": info.get("lookup") or {}})
        lines.append(
            f"| {_md_escape(info.get('file'))} | {info.get('size', 0)} | "
            f"`{info.get('sha1')}` | `{info.get('md5')}` | {links} |"
        )
    lines += [
        "",
        "> E-Hentai hashes must match an original image file; resized covers usually will not. "
        "SauceNAO and IQDB accept remote cover URLs, not local files.",
        "",
    ]
    return "\n".join(lines)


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
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: radial-gradient(circle at top left, #172033 0, var(--bg) 520px);
  color: var(--text);
  font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
}
.wrap { max-width: 1280px; margin: 0 auto; padding: 36px 20px 56px; }
header { margin-bottom: 28px; }
h1 { margin: 0 0 6px; font-size: clamp(24px, 4vw, 36px); letter-spacing: -0.02em; }
.query { margin: 0 0 8px; color: var(--accent); font-size: 18px; overflow-wrap: anywhere; }
.meta, .filter { margin: 4px 0; color: var(--muted); font-size: 13px; }
.site { margin-top: 32px; }
.site-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 14px; }
.site-head h2 { margin: 0; font-size: 20px; }
.count { color: var(--muted); font-size: 13px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 18px; }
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
.card:hover { transform: translateY(-2px); border-color: #3d4a61; }
.cover { display: block; aspect-ratio: 16 / 9; background: #0a0c11; overflow: hidden; }
.cover img { display: block; width: 100%; height: 100%; object-fit: cover; }
.cover-empty { display: flex; align-items: center; justify-content: center; color: var(--muted); font-size: 13px; }
.card-body { display: flex; flex: 1; flex-direction: column; gap: 10px; padding: 14px; }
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
.title:hover { color: var(--accent); }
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
.tags { display: flex; flex-wrap: wrap; gap: 5px; }
.tag { color: #8b95a7; font-size: 11px; }
.links { display: flex; flex-wrap: wrap; gap: 6px; padding-top: 2px; }
.chip {
  padding: 5px 9px;
  border: 1px solid var(--line);
  border-radius: 7px;
  color: var(--accent);
  font-size: 12px;
  text-decoration: none;
}
.chip:hover { background: var(--panel-2); border-color: #46536b; }
.chip.primary { color: var(--text); }
.empty { color: var(--muted); padding: 14px 0; }
footer { margin-top: 44px; color: var(--muted); font-size: 12px; line-height: 1.7; }
@media (max-width: 520px) {
  .wrap { padding: 24px 14px 40px; }
  .grid { grid-template-columns: 1fr; }
}
""".strip()


def render_html(
    terms: list[str],
    per_site: dict[str, list[dict]],
    generated_at: datetime | None = None,
    title_filters: list[str] | None = None,
) -> str:
    """Render self-contained cover cards. Images are hotlinked, never downloaded."""
    generated_at = generated_at or datetime.now()
    query = " ".join(terms)
    parts = [
        "<!DOCTYPE html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>Video Radar: {_esc(query)}</title>",
        "<style>",
        HTML_CSS,
        "</style>",
        "</head>",
        "<body>",
        '<main class="wrap">',
        "<header>",
        "<h1>Video Radar</h1>",
        f'<p class="query">{_esc(query)}</p>',
        f'<p class="meta">Generated {_esc(generated_at.strftime("%Y-%m-%d %H:%M"))} · 18+ only</p>',
    ]
    if title_filters:
        parts.append(f'<p class="filter">Title filter: {_esc(" AND ".join(title_filters))}</p>')
    parts.append("</header>")

    for site, entries in per_site.items():
        label = SITE_LABELS.get(site, site)
        parts.append('<section class="site">')
        parts.append(
            f'<div class="site-head"><h2>{_esc(label)}</h2>'
            f'<span class="count">{len(entries)} results</span></div>'
        )
        if not entries:
            parts += ['<p class="empty">(no results)</p>', "</section>"]
            continue
        parts.append('<div class="grid">')
        for entry in entries:
            post_url = _safe_http_url(entry.get("url"))
            title = str(entry.get("title") or f"{site} #{entry.get('id', '')}")
            thumbnail = _safe_http_url(entry.get("preview")) or _safe_http_url(entry.get("thumbnail"))
            score = int(round(float(entry.get("score") or 0)))
            if thumbnail:
                cover = (
                    f'<a class="cover" href="{_esc(post_url or "#")}" target="_blank" '
                    f'rel="noopener noreferrer"><img src="{_esc(thumbnail)}" alt="{_esc(title)}" '
                    'loading="lazy" referrerpolicy="no-referrer"></a>'
                )
            else:
                cover = '<div class="cover cover-empty">no cover</div>'

            stats = [
                f'<span class="stat score">{_esc(entry.get("score_label") or "score")} {score}</span>'
            ]
            if entry.get("duration"):
                stats.append(f'<span class="stat">{_esc(fmt_duration(entry.get("duration")))}</span>')
            if entry.get("rating"):
                stats.append(f'<span class="stat">{_esc(entry.get("rating"))}</span>')
            if entry.get("ai"):
                stats.append('<span class="stat">AI</span>')
            stats.append(f'<span class="stat">#{_esc(entry.get("id"))}</span>')

            tags = "".join(
                f'<span class="tag">#{_esc(tag)}</span>' for tag in (entry.get("tags") or [])[:6]
            )
            links = []
            if post_url:
                links.append(
                    f'<a class="chip primary" href="{_esc(post_url)}" target="_blank" '
                    'rel="noopener noreferrer">Open post</a>'
                )
            for key, lookup_label in LOOKUP_LABELS.items():
                lookup_url = _safe_http_url((entry.get("lookup") or {}).get(key))
                if lookup_url:
                    links.append(
                        f'<a class="chip" href="{_esc(lookup_url)}" target="_blank" '
                        f'rel="noopener noreferrer">{_esc(lookup_label)}</a>'
                    )

            title_html = (
                f'<a class="title" href="{_esc(post_url or "#")}" target="_blank" '
                f'rel="noopener noreferrer">{_esc(title)}</a>'
            )
            parts += [
                '<article class="card">',
                cover,
                '<div class="card-body">',
                title_html,
                f'<div class="creator">{_esc(entry.get("creator") or "unknown creator")}</div>',
                f'<div class="stats">{"".join(stats)}</div>',
                f'<div class="tags">{tags}</div>',
                f'<div class="links">{"".join(links)}</div>',
                "</div>",
                "</article>",
            ]
        parts += ["</div>", "</section>"]

    parts += [
        "<footer>",
        "Covers are hotlinked from the source sites. Source lookup links open external services "
        "with the cover URL; hash lookups are computed locally. Nothing is uploaded by this page.",
        "<br>18+ only. Respect each site's terms of service and local law.",
        "</footer>",
        "</main>",
        "</body>",
        "</html>",
    ]
    return "\n".join(parts) + "\n"


def _slugify(text: str, fallback: str = "query") -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "-", text).strip("-") or fallback


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("terms", nargs="*", help="search terms, e.g. 芙宁娜 丘丘人 / furina hilichurl")
    parser.add_argument("--sites", default="iwara,rule34,e621", help="comma list: iwara,rule34,e621")
    parser.add_argument("--limit", type=int, default=15, help="max results per site")
    parser.add_argument("--min-score", type=float, default=None, help="minimum popularity (likes for Iwara, score elsewhere)")
    parser.add_argument("--exclude-ai", action="store_true", help="drop AI-generated items")
    parser.add_argument(
        "--title",
        action="append",
        default=[],
        metavar="TEXT",
        help="keep titles containing TEXT (case-insensitive; repeat to require all)",
    )
    parser.add_argument(
        "--lookup-image",
        action="append",
        default=[],
        metavar="PATH",
        help="hash a local image and emit source-lookup links instead of searching videos",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="output directory (default: data/video-radar, or data/image-lookup with --lookup-image)",
    )
    args = parser.parse_args()

    if args.lookup_image:
        if args.terms:
            parser.error("--lookup-image cannot be combined with search terms")
        if args.title:
            parser.error("--title only applies to video search")
        try:
            images = collect_image_lookup(args.lookup_image)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        now = datetime.now()
        markdown = render_image_lookup(images, generated_at=now)
        print(markdown)
        out_dir = args.out_dir or ROOT / "data" / "image-lookup"
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = _slugify(Path(args.lookup_image[0]).stem, fallback="image")
        stamp = now.strftime("%Y%m%d-%H%M")
        md_path = out_dir / f"image-{stem}-{stamp}.md"
        json_path = out_dir / f"image-{stem}-{stamp}.json"
        md_path.write_text(markdown + "\n", encoding="utf-8")
        payload = {
            "mode": "image-lookup",
            "captured_at": now.isoformat(timespec="seconds"),
            "images": images,
        }
        json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Saved: {md_path}\nSaved: {json_path}")
        return

    if not args.terms:
        parser.error("provide search terms or --lookup-image PATH")
    if args.limit < 1:
        parser.error("--limit must be at least 1")

    sites = [s.strip().lower() for s in args.sites.split(",") if s.strip()]
    unknown = [s for s in sites if s not in {"iwara", "rule34", "e621"}]
    if unknown:
        parser.error(f"unsupported site(s): {', '.join(unknown)}")
    title_filters = [value.strip() for value in args.title if value.strip()]

    creds = load_credentials()
    per_site: dict[str, list[dict]] = {}
    for site in sites:
        try:
            if site == "iwara":
                per_site[site] = search_iwara(
                    args.terms,
                    args.limit,
                    args.min_score,
                    args.exclude_ai,
                    title_filters=title_filters,
                )
            elif site == "rule34":
                per_site[site] = search_rule34(
                    args.terms,
                    args.limit,
                    args.min_score,
                    args.exclude_ai,
                    creds["rule34"],
                    title_filters=title_filters,
                )
            elif site == "e621":
                per_site[site] = search_e621(
                    args.terms,
                    args.limit,
                    args.min_score,
                    args.exclude_ai,
                    creds["e621"],
                    title_filters=title_filters,
                )
        except Exception as exc:  # noqa: BLE001 - one site failing should not kill the radar
            print(f"[warn] {site} query failed: {exc}", file=sys.stderr)
            per_site[site] = []

    now = datetime.now()
    markdown = render_markdown(
        args.terms, per_site, generated_at=now, title_filters=title_filters
    )
    html_text = render_html(
        args.terms, per_site, generated_at=now, title_filters=title_filters
    )
    print(markdown)

    out_dir = args.out_dir or ROOT / "data" / "video-radar"
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = _slugify("-".join(args.terms))
    stamp = now.strftime("%Y%m%d-%H%M")
    md_path = out_dir / f"{slug}-{stamp}.md"
    json_path = out_dir / f"{slug}-{stamp}.json"
    html_path = out_dir / f"{slug}-{stamp}.html"
    md_path.write_text(markdown + "\n", encoding="utf-8")
    html_path.write_text(html_text, encoding="utf-8")
    payload = {
        "query": " ".join(args.terms),
        "captured_at": now.isoformat(timespec="seconds"),
        "filters": {
            "sites": sites,
            "limit": args.limit,
            "min_score": args.min_score,
            "exclude_ai": args.exclude_ai,
            "title": title_filters,
        },
        "sites": {
            site: {"tags": resolve_tags(site, args.terms), "entries": entries}
            for site, entries in per_site.items()
        },
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved: {md_path}\nSaved: {json_path}\nSaved: {html_path}")


if __name__ == "__main__":
    main()
