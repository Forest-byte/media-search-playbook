# media-search-playbook

一个**零第三方依赖**的 agent skill / 命令行小工具集，用来按词条检索成人向媒体并整理清单。

- **`video_radar.py`** — 跨 **Iwara、rule34.xxx、e621** 搜视频，按热度排序，输出 Markdown + JSON。
- **`shortlist.py`** — 把**精选清单 JSON**（或 `video_radar.py` 的结果 JSON）渲染成可点击跳转的封面卡片网页（含分组、备注、标签与站内筛选），并可同时输出 Markdown。
- **`roundup.py`** — 把 E-Hentai 搜索结果 JSON 整理成分组 Markdown（手绘 vs AI 生成）。

> **仅限 18+**。请遵守各站点服务条款与当地法律，**不要用本项目检索涉及未成年人的色情内容**（包括设定为未成年的虚构角色）。搜索与使用后果由使用者自行负责。

[English](README.md)

## 特性

- 中文/英文词条自动映射成各站原生标签（`TAG_MAP`，可自己扩展）。
- rule34 / e621 自动筛选**视频**；Iwara 使用**多标签 AND** 搜索。
- 按热度排序（Iwara 按赞，其它按 score）。
- 支持 `--exclude-ai`、`--min-score`、`--sites`、`--limit`，以及大小写不敏感的 `--title` 标题过滤。
- 结果附带封面缩略图，并生成**独立的 HTML 封面卡片页**（封面仅外链，不下载）。
- **`shortlist.py`**：把筛选后的条目（可写 `note` 备注、分组）生成**可点击跳转的最终清单网页**，带标题/作者/备注/标签实时筛选。
- 每条结果带搜源链接（SauceNAO / IQDB，e621 另带 MD5），本地图片可用 `--lookup-image` 计算 SHA-1 / MD5 反查。
- 结果同时保存 Markdown 表格、JSON 与 HTML（`data/video-radar/`）。
- 纯标准库，Python 3.11+ 即可（用到 `tomllib`），不需要 `pip install`。

## 安装

### 作为 DSH skill

把本目录放到 DSH 的 skill 根目录下，保证 `<root>/media-search-playbook/SKILL.md` 存在。常见根目录：

- `~/.dsh/skills/` — 用户级
- `<project>/.dsh/skills/` — 项目级
- `~/.agents/skills/` — 通用 Agent Skills 位置

安装后，skill 目录中会出现 `media-search-playbook`。

```powershell
# Windows 示例
git clone https://github.com/Forest-byte/media-search-playbook "$env:USERPROFILE\.dsh\skills\media-search-playbook"
```

### 直接当命令行用

```bash
git clone https://github.com/Forest-byte/media-search-playbook
cd media-search-playbook
python video_radar.py "furina hilichurl" --limit 15 --exclude-ai
```

## 用法 — 视频雷达

```bash
python video_radar.py "芙宁娜 丘丘人" --limit 15 --exclude-ai
python video_radar.py "furina hilichurl" --sites iwara,rule34 --min-score 50
python video_radar.py "genshin_impact hilichurl" --sites e621
```

| 选项 | 说明 |
|---|---|
| `terms ...` | 一个或多个词条，如 `芙宁娜 丘丘人`、`furina hilichurl`；整句带空格的参数会按空格/逗号拆词。 |
| `--sites` | 逗号分隔的站点：`iwara`、`rule34`、`e621`（默认全部）。 |
| `--limit` | 每站最多返回条数（默认 15）。 |
| `--min-score` | 最低热度：Iwara 为赞数，rule34/e621 为站点评分。 |
| `--exclude-ai` | 过滤 AI 生成内容。 |
| `--title TEXT` | 只保留标题包含 `TEXT` 的结果（不区分大小写）。可重复传入，需全部命中。 |
| `--lookup-image PATH` | 跳过视频搜索，计算本地图片哈希并输出搜源链接。可重复传入多个文件。 |
| `--out-dir` | 输出目录（默认 `data/video-radar`；`--lookup-image` 模式为 `data/image-lookup`）。 |

每行包含标题链接、作者、热度、时长、分级、搜源链接、ID，并同时写出 `.md`、`.json` 与 `.html`。JSON 条目还会带上 `thumbnail`、`preview`、`md5`（如有）和 `lookup` 链接表。

### 扩展词条映射

编辑 `video_radar.py` 里的 `TAG_MAP`：

```python
TAG_MAP = {
    "芙宁娜": {"iwara": ["furina"], "rule34": ["furina_(genshin_impact)"], "e621": ["furina_(genshin_impact)"]},
    # ...
}
```

没收录的词条会原样传给各站，也可以直接输入原生标签。

### 封面、标题过滤与按图搜源

HTML 输出是一页响应式封面卡片：外链封面（有较大预览图时优先用预览图，否则用缩略图）、标题、作者、热度、时长、分级、标签和搜源按钮，直接用浏览器打开保存的 `.html` 即可。Markdown 表格里同样带搜源链接；JSON 保留原始 `thumbnail` / `preview` URL，方便后续做本地缓存或索引。

```bash
python video_radar.py "furina hilichurl" --title furina --limit 15 --exclude-ai
```

`--title` 是大小写不敏感的子串过滤；传多次则要求全部命中。它只看真实标题 —— rule34 与 e621 的帖子通常没有标题，因此对这两个站使用标题过滤往往会清空结果。

每条结果都会用远端预览图/缩略图生成 SauceNAO 与 IQDB 链接；e621 条目还会带 `md5:<hash>` 的站内搜索链接。脚本自身不会上传任何内容。本地图片可以用：

```bash
python video_radar.py --lookup-image cover.png
```

这会打印 Markdown，并在 `data/image-lookup/` 保存 `.md` + `.json`。文件只在本地读取哈希，不会上传。E-Hentai 的精确 `f_shash` 匹配要求原图字节完全一致；缩放过的封面通常匹配不到，近似图请用封面外链的 SauceNAO / IQDB。

## 用法 — 最终清单网页

把筛选后的条目整理成 shortlist JSON，再交给 `shortlist.py`：

```bash
python shortlist.py furina_shortlist.json --out furina_list.html --md furina_list.md
python shortlist.py data/video-radar/furina-20261229-1719.json --out radar.html
```

输入格式（自动识别三种：shortlist 书、`video_radar.py` JSON、条目列表）：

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

- 每张卡片：封面与标题都可点击跳到作品页；显示作者、热度、时长、`note` 备注与标签。
- 页面自包含（内联 CSS/JS），含一个即时筛选框（按标题 / 作者 / 备注 / 标签过滤）。
- 可选：`--out`（默认 `<输入名>.html`）、`--md`、`--title`、`--subtitle`、`--generated-at`。
- 推荐流程：`video_radar.py` 搜索 → 筛选/去重/视觉确认 2D-3D/AI 并写 `note` → shortlist JSON → `shortlist.py` 生成网页 → 用 `present` 发布 HTML。

## 凭证

- **rule34**：必须配置 `user_id` + `api_key`。
- **e621 / Iwara**：搜索可匿名（e621 账号可选）。
- 三种方式任选：
  1. 复制 `config.example.toml` 为 `config.toml` 填入；
  2. 环境变量 `RULE34_USER_ID`、`RULE34_API_KEY`、`E621_USERNAME`（可选）、`E621_API_KEY`（可选）；
  3. 用 `MEDIA_SEARCH_CONFIG` 指向已有兼容的 `config.toml`（media-hunter 的 `[sites.rule34]` 布局也接受）。

`config.toml` 已加入 `.gitignore`。获取步骤见 [references/CREDENTIALS.md](references/CREDENTIALS.md)。

> 不要把密钥提交进仓库。rule34 的 API key 等同于密码。

## 用法 — E-Hentai 清单

把 E-Hentai 搜索返回的 JSON 存成文件（支持 `{"result": {"galleries": [...]}}`、`{"galleries": [...]}` 或直接列表）：

```bash
python roundup.py path/to/search.json --out roundup.md
```

输出分成「手绘 / Artist CG」与「AI 生成」两组，组内按评分、页数降序。想只搜手绘，可用原生查询并排除 AI 标签，例如：`character:"focalors"$ character:"hilichurl"$ -other:"ai generated"$`。

## 原理备注

- **Iwara**：公开 JSON API `https://api.iwara.tv/videos?tags=furina,hilichurl&page=0`；逗号表示 AND，`query=` 参数无效。封面由 `file.id` 与 `thumbnail` 帧索引拼出。详见 [references/SITE-NOTES.md](references/SITE-NOTES.md)。
- **rule34.xxx**：dapi JSON；需要凭证；按 `file_url` 扩展名筛出视频，封面取 `preview_url` / `sample_url`。
- **e621**：`/posts.json`；同时兼容旧版 `{posts: [...]}` 与新版顶层数组格式，封面取 `files.preview` / `files.sample`，哈希取 `files.meta.md5`。
- **E-Hentai**：`roundup.py` 只负责格式化，不发起请求。
- **按图搜源**：只拼接跳转链接并在本地计算 SHA-1 / MD5；不上传文件，也不额外发起网络请求。

## 测试

```bash
python -m unittest discover -s tests -v
```

单元测试不会访问任何外部服务。

## 目录结构

```
media-search-playbook/
  SKILL.md                 # DSH / Agent Skills 入口（YAML frontmatter + 指令）
  README.md                # English docs
  README.zh-CN.md          # 中文文档
  video_radar.py           # 多站视频检索（纯标准库）
  shortlist.py             # 精选清单 JSON -> 可点击封面卡片网页 / Markdown
  roundup.py               # E-Hentai JSON -> Markdown
  config.example.toml      # 凭证模板（复制为 config.toml）
  references/
    CREDENTIALS.md
    SITE-NOTES.md
  tests/test_video_radar.py
  tests/test_shortlist.py
```

## License

[MIT](LICENSE)
