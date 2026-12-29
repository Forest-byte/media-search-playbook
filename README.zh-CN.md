# media-search-playbook

一个**零第三方依赖**的 agent skill / 命令行小工具集，用来按词条检索成人向媒体并整理清单。

- **`video_radar.py`** — 跨 **Iwara、rule34.xxx、e621** 搜视频，按热度排序，输出 Markdown + JSON。
- **`roundup.py`** — 把 E-Hentai 搜索结果 JSON 整理成分组 Markdown（手绘 vs AI 生成）。

> **仅限 18+**。请遵守各站点服务条款与当地法律，**不要用本项目检索涉及未成年人的色情内容**（包括设定为未成年的虚构角色）。搜索与使用后果由使用者自行负责。

[English](README.md)

## 特性

- 中文/英文词条自动映射成各站原生标签（`TAG_MAP`，可自己扩展）。
- rule34 / e621 自动筛选**视频**；Iwara 使用**多标签 AND** 搜索。
- 按热度排序（Iwara 按赞，其它按 score）。
- 支持 `--exclude-ai`、`--min-score`、`--sites`、`--limit`。
- 结果同时保存 Markdown 表格与 JSON（`data/video-radar/`）。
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
| `--out-dir` | 输出目录（默认 `data/video-radar`）。 |

每行包含标题链接、作者、热度、时长、分级、ID，并同时写出 `.md` 与 `.json`。

### 扩展词条映射

编辑 `video_radar.py` 里的 `TAG_MAP`：

```python
TAG_MAP = {
    "芙宁娜": {"iwara": ["furina"], "rule34": ["furina_(genshin_impact)"], "e621": ["furina_(genshin_impact)"]},
    # ...
}
```

没收录的词条会原样传给各站，也可以直接输入原生标签。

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

- **Iwara**：公开 JSON API `https://api.iwara.tv/videos?tags=furina,hilichurl&page=0`；逗号表示 AND，`query=` 参数无效。详见 [references/SITE-NOTES.md](references/SITE-NOTES.md)。
- **rule34.xxx**：dapi JSON；需要凭证；按 `file_url` 扩展名筛出视频。
- **e621**：`/posts.json`；同时兼容旧版 `{posts: [...]}` 与新版顶层数组格式。
- **E-Hentai**：`roundup.py` 只负责格式化，不发起请求。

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
  roundup.py               # E-Hentai JSON -> Markdown
  config.example.toml      # 凭证模板（复制为 config.toml）
  references/
    CREDENTIALS.md
    SITE-NOTES.md
  tests/test_video_radar.py
```

## License

[MIT](LICENSE)
