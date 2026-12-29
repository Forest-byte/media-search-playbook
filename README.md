# media-search-playbook

A lightweight, **dependency-free** agent skill and CLI toolkit for tag-driven adult media search and shortlist building.

- **`video_radar.py`** — search videos across **Iwara**, **rule34.xxx** and **e621**, rank by popularity, and emit Markdown + JSON.
- **`shortlist.py`** — render a **curated shortlist JSON** (or a `video_radar.py` JSON) into a self-contained, clickable cover-card HTML page (groups, notes, tags, live filter) and optional Markdown.
- **`roundup.py`** — turn E-Hentai search JSON into grouped Markdown tables (hand-drawn/Artist CG vs AI-generated).

> **18+ only.** Follow each site's terms of service and the law where you live. **Do not use this project to search for sexual content involving minors** (including fictional characters established as underage). You are responsible for what you search and how you use the output.

[中文说明](README.zh-CN.md)

## Features

- Chinese or English terms auto-mapped to each site's native tags (`TAG_MAP`, easy to extend).
- **Video-only** results for rule34 / e621; **AND tag search** for Iwara.
- Ranking by likes (Iwara) or score (rule34/e621).
- `--exclude-ai` filter, `--min-score`, `--sites`, `--limit`, and case-insensitive `--title` filtering.
- Cover thumbnails plus a self-contained **HTML cover-card page** (covers are hotlinked, never downloaded).
- **`shortlist.py`**: turn curated picks (with free-text `note` and section groups) into a **clickable final list webpage** with live filtering by title / creator / note / tag.
- Source lookup links per result (SauceNAO / IQDB, plus e621 MD5 when available) and a local `--lookup-image` SHA-1/MD5 mode.
- Markdown tables plus JSON and HTML output under `data/video-radar/`.
- Standard library only — Python 3.11+ (uses `tomllib`), no `pip install` needed.

## Install

### As a DSH skill

Copy this folder (or clone the repo) under a DSH skill root so that `SKILL.md` sits at `<root>/media-search-playbook/SKILL.md`. Common roots:

- `~/.dsh/skills/` — user-wide
- `<project>/.dsh/skills/` — project-scoped
- `~/.agents/skills/` — shared Agent Skills location

After installing, the skill appears in the catalog as `media-search-playbook`.

```powershell
# example (Windows)
git clone https://github.com/Forest-byte/media-search-playbook "$env:USERPROFILE\.dsh\skills\media-search-playbook"
```

### Standalone CLI

```bash
git clone https://github.com/Forest-byte/media-search-playbook
cd media-search-playbook
python video_radar.py "furina hilichurl" --limit 15 --exclude-ai
```

## Usage — video radar

```bash
python video_radar.py "芙宁娜 丘丘人" --limit 15 --exclude-ai
python video_radar.py "furina hilichurl" --sites iwara,rule34 --min-score 50
python video_radar.py "genshin_impact hilichurl" --sites e621
```

| Option | Description |
|---|---|
| `terms ...` | One or more terms, e.g. `芙宁娜 丘丘人` or `furina hilichurl`. A quoted multi-word argument is split on spaces/commas. |
| `--sites` | Comma list of `iwara`, `rule34`, `e621` (default all three). |
| `--limit` | Max results per site (default 15). |
| `--min-score` | Minimum popularity: likes on Iwara, score on rule34/e621. |
| `--exclude-ai` | Drop titles/tags matching AI-generated markers. |
| `--title TEXT` | Keep titles containing `TEXT` (case-insensitive). Repeat to require all terms. |
| `--lookup-image PATH` | Skip video search; hash a local image and emit source-lookup links. Repeat for several files. |
| `--out-dir` | Output directory (default `data/video-radar`, or `data/image-lookup` with `--lookup-image`). |

Each result row contains: title link, creator, likes/score, duration, rating, source lookup links, and ID. Each run writes `.md`, `.json` and `.html` files. JSON entries also carry `thumbnail`, `preview`, `md5` (when known) and a `lookup` map.

### Add your own terms

Edit `TAG_MAP` in `video_radar.py`:

```python
TAG_MAP = {
    "芙宁娜": {"iwara": ["furina"], "rule34": ["furina_(genshin_impact)"], "e621": ["furina_(genshin_impact)"]},
    # ...
}
```

Unknown terms are passed through unchanged to each site, so you can also just type native tags.

### Covers, title filtering and source lookup

The HTML output is a responsive cover-card grid: hotlinked cover (the larger preview when available, otherwise the thumbnail), title, creator, score, duration, rating, tags and lookup buttons. Open the saved `.html` file in a browser. The Markdown table includes the same lookup links, while JSON keeps the raw `thumbnail` / `preview` URLs for later indexing.

```bash
python video_radar.py "furina hilichurl" --title furina --limit 15 --exclude-ai
```

`--title` is a case-insensitive substring filter; pass it more than once to require every term. It only sees actual titles — rule34 and e621 posts are often untitled, so title filtering will usually drop most of those results.

Each result gets SauceNAO and IQDB links built from its remote preview/thumbnail URL, and e621 entries also get an `md5:<hash>` post search. Nothing is uploaded by the script. For a local image, compute hashes and emit exact/similar E-Hentai SHA-1 links plus an e621 MD5 link:

```bash
python video_radar.py --lookup-image cover.png
```

This prints Markdown and saves `.md` + `.json` under `data/image-lookup/`. The file is read locally and never uploaded. E-Hentai's exact `f_shash` match requires the original image bytes; resized covers usually will not match, so prefer SauceNAO/IQDB for near matches on the hotlinked cover.

## Usage — final clickable shortlist page

Curate the keepers into a shortlist JSON, then render it:

```bash
python shortlist.py furina_shortlist.json --out furina_list.html --md furina_list.md
python shortlist.py data/video-radar/furina-20261229-1719.json --out radar.html
```

Input schema (three shapes auto-detected: shortlist book, `video_radar.py` JSON, bare entry list):

```json
{
  "title": "原神·芙宁娜（Furina）色情动画精选清单",
  "subtitle": "来源：Iwara / rule34.xxx / e621",
  "generated_at": "2026-12-29",
  "sections": [
    {
      "name": "3D · Iwara（MMD / Blender / Koikatsu / SFM）",
      "entries": [
        {
          "title": "Video title",
          "creator": "Creator",
          "url": "https://www.iwara.tv/video/XXXXXXXX",
          "thumb": "https://files.iwara.tv/image/thumbnail/<uuid>/thumbnail-10.jpg",
          "pop": "❤ 15025 / 761,803 播放",
          "duration": "2:38",
          "note": "胡桃 · Koikatsu",
          "tags": ["furina", "hu_tao"]
        }
      ]
    }
  ]
}
```

- Each card: clickable cover and title jump to the post page; creator, popularity, duration, `note` and tags shown.
- The page is self-contained (inline CSS/JS) with an instant filter box (title / creator / note / tag).
- Options: `--out` (default `<input stem>.html`), `--md`, `--title`, `--subtitle`, `--generated-at`.
- Workflow: search with `video_radar.py` → filter/dedupe, verify 2D-3D/AI, add `note` → shortlist JSON → `shortlist.py` → publish the HTML.

## Credentials

rule34 requires a `user_id` + `api_key`. e621 and Iwara search work anonymously.

1. `cp config.example.toml config.toml` and fill in the values, **or**
2. set environment variables `RULE34_USER_ID`, `RULE34_API_KEY`, `E621_USERNAME` (optional), `E621_API_KEY` (optional), **or**
3. set `MEDIA_SEARCH_CONFIG` to an existing compatible `config.toml` (media-hunter's `[sites.rule34]` layout is accepted).

`config.toml` is gitignored. Detailed steps (including where to find the rule34 API key): [references/CREDENTIALS.md](references/CREDENTIALS.md).

> Never commit keys. The rule34 API key is equivalent to a password for API access.

## Usage — E-Hentai roundup

Given a saved search JSON (the `{"result": {"galleries": [...]}}` shape returned by an E-Hentai search tool, or a plain `{"galleries": [...]}` / list):

```bash
python roundup.py path/to/search.json --out roundup.md
```

Output has two sections — hand-drawn/Artist CG and AI-generated — sorted by rating and page count. A tip for hand-drawn-only results: search with a native query and exclude AI tags, e.g. `character:"focalors"$ character:"hilichurl"$ -other:"ai generated"$`.

## How it works

- **Iwara** — public JSON API (`https://api.iwara.tv/videos?tags=furina,hilichurl&page=0`). Commas mean AND; the API's `query=` parameter is ignored. Covers are built from `file.id` plus the `thumbnail` frame index. Details in [references/SITE-NOTES.md](references/SITE-NOTES.md).
- **rule34.xxx** — dapi JSON; requires credentials; videos are filtered by `file_url` extension and covers come from `preview_url` / `sample_url`.
- **e621** — `/posts.json`; handles both the classic `{posts: [...]}` shape and the newer top-level array shape, including `files.preview` / `files.sample` covers and `files.meta.md5`.
- **E-Hentai roundup** — pure formatting; does not call E-Hentai itself.
- **Source lookup** — link construction plus local SHA-1/MD5 hashing only; no uploads and no extra network requests.

## Tests

```bash
python -m unittest discover -s tests -v
```

No external services are contacted by the tests.

## Repository layout

```
media-search-playbook/
  SKILL.md                 # DSH / Agent Skills entrypoint (YAML frontmatter + instructions)
  README.md                # English docs
  README.zh-CN.md          # 中文文档
  video_radar.py           # multi-site video search (stdlib only)
  shortlist.py             # curated shortlist JSON -> clickable cover-card HTML / Markdown
  roundup.py               # E-Hentai JSON -> Markdown
  config.example.toml      # credential template (copy to config.toml)
  references/
    CREDENTIALS.md
    SITE-NOTES.md
  tests/test_video_radar.py
  tests/test_shortlist.py
```

## License

[MIT](LICENSE)
