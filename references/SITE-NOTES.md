# Site notes

Collected while building and testing the scripts (December 2026). Sites change — verify
before relying on these details.

## Iwara

- Search endpoint: `https://api.iwara.tv/videos?tags=tag1,tag2&page=0`.
  - `tags` is the real search filter; a comma means **AND** (e.g. `tags=furina,hilichurl`).
  - `query=` is ignored by the API (returns unrelated popular results).
  - `page` is **0-based**; 32 results per page. The `count` field is not a reliable total;
    keep paging until a page returns fewer than 32 items.
- Video detail: `https://api.iwara.tv/video/<id>` (singular). It adds `fileUrl`.
- `fileUrl` returns a **JSON list of quality variants**, not the media file. Each variant has
  `name` and signed `src.view` / `src.download` URLs (protocol-relative `//host/...`).
  - Anonymous requests only returned the `360` and `preview` variants in testing. HD
    variants require a logged-in session; the script does not download anything.
- Search results expose `numLikes`, `numViews`, `rating` (`general` / `ecchi` / ...),
  `file.duration` (seconds), `tags` (objects with `id`), `user.name`, `createdAt`.
- No credentials are needed for search.

## rule34.xxx

- API: `https://api.rule34.xxx/index.php?page=dapi&s=post&q=index&json=1&tags=...&limit=...&pid=...`
  with required `user_id` and `api_key` query parameters.
- Without credentials the API replies with a JSON message ("Missing authentication").
- `tags` uses space-separated native tags; `score:>=N` works (use an integer, not `0.0`).
- Video posts can be identified from `file_url` extension (`mp4`, `webm`); a `video` tag is
  also common. The script fetches extra results and filters by extension.

## e621

- API: `https://e621.net/posts.json?tags=...&limit=...&page=...`, descriptive User-Agent required.
  Anonymous works; Basic auth with username + API key is optional.
- Around late 2026 the response changed: `/posts.json` now returns a **top-level array**;
  fields moved to `files.{meta,original,preview}`, `stats.score`, and `tags` became a flat
  list. The older `{"posts": [...]}` shape with `file` / `score` / `tags` object is still
  handled by `_e621_entry`.
- Filter video by `files.meta.ext` (or `file.ext`) in `{mp4, webm}`.

## E-Hentai roundup

- Gallery page count/filter details live in each search tool; for the DSH `eh-index` MCP,
  `pageFrom` / `pageTo` are a **gallery page-count filter** (not result pages) and `pageTo`
  must be at least 10. In one version, the search-list "pages" field concatenated a timestamp with
  the count (`01:18` + `8 pages` → `188 pages`); prefer detail pages for authoritative numbers.
- `roundup.py` classifies a gallery as AI-generated when its title or tags match
  `ai[_ -]?(generated|assisted|art|images?)` (for example the `other:ai generated` tag).
