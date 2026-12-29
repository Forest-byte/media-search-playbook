# media-search-playbook

A lightweight, **dependency-free** agent skill and CLI toolkit for tag-driven adult media search and shortlist building.

- **`video_radar.py`** — search videos across **Iwara**, **rule34.xxx** and **e621**, rank by popularity, and emit Markdown + JSON.
- **`roundup.py`** — turn E-Hentai search JSON into grouped Markdown tables (hand-drawn/Artist CG vs AI-generated).

> **18+ only.** Follow each site's terms of service and the law where you live. **Do not use this project to search for sexual content involving minors** (including fictional characters established as underage). You are responsible for what you search and how you use the output.

[中文说明](README.zh-CN.md)

## Features

- Chinese or English terms auto-mapped to each site's native tags (`TAG_MAP`, easy to extend).
- **Video-only** results for rule34 / e621; **AND tag search** for Iwara.
- Ranking by likes (Iwara) or score (rule34/e621).
- `--exclude-ai` filter, `--min-score`, `--sites`, `--limit`.
- Markdown tables plus JSON output under `data/video-radar/`.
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
| `--out-dir` | Output directory (default `data/video-radar`). |

Each result row contains: title link, creator, likes/score, duration, rating, and ID. Both a `.md` and a `.json` file are written per run.

### Add your own terms

Edit `TAG_MAP` in `video_radar.py`:

```python
TAG_MAP = {
    "芙宁娜": {"iwara": ["furina"], "rule34": ["furina_(genshin_impact)"], "e621": ["furina_(genshin_impact)"]},
    # ...
}
```

Unknown terms are passed through unchanged to each site, so you can also just type native tags.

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

- **Iwara** — public JSON API (`https://api.iwara.tv/videos?tags=furina,hilichurl&page=0`). Commas mean AND; the API's `query=` parameter is ignored. Details in [references/SITE-NOTES.md](references/SITE-NOTES.md).
- **rule34.xxx** — dapi JSON; requires credentials; videos are filtered by `file_url` extension.
- **e621** — `/posts.json`; handles both the classic `{posts: [...]}` shape and the newer top-level array shape.
- **E-Hentai roundup** — pure formatting; does not call E-Hentai itself.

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
  roundup.py               # E-Hentai JSON -> Markdown
  config.example.toml      # credential template (copy to config.toml)
  references/
    CREDENTIALS.md
    SITE-NOTES.md
  tests/test_video_radar.py
```

## License

[MIT](LICENSE)
