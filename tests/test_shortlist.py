"""Unit tests for shortlist.py (no network access)."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shortlist as sl


class NormalizeTests(unittest.TestCase):
    def test_entry_defaults_from_radar_fields(self):
        entry = sl.normalize_entry(
            {
                "id": 123,
                "title": "",
                "score": 42.6,
                "duration": 125,
                "thumbnail": "https://files.example/a.jpg",
                "ai": True,
            },
            site="rule34",
        )
        self.assertEqual(entry["title"], "rule34 #123")
        self.assertEqual(entry["pop"], "score 43")
        self.assertEqual(entry["duration"], "2:05")
        self.assertEqual(entry["thumb"], "https://files.example/a.jpg")
        self.assertEqual(entry["note"], "AI")

    def test_entry_keeps_explicit_fields(self):
        entry = sl.normalize_entry(
            {
                "title": "T",
                "creator": "C",
                "url": "https://example.com/post/1",
                "thumb": "https://example.com/1.jpg",
                "pop": "❤ 15025 / 761,803 播放",
                "duration": "2:38",
                "note": "胡桃 · Koikatsu",
                "tags": ["furina", "hu_tao"],
            }
        )
        self.assertEqual(entry["creator"], "C")
        self.assertEqual(entry["duration"], "2:38")
        self.assertEqual(entry["note"], "胡桃 · Koikatsu")
        self.assertEqual(entry["tags"], ["furina", "hu_tao"])

    def test_safe_url(self):
        self.assertEqual(sl.safe_url("//cdn.example/a.jpg"), "https://cdn.example/a.jpg")
        self.assertEqual(sl.safe_url("https://example.com/x"), "https://example.com/x")
        self.assertIsNone(sl.safe_url("javascript:alert(1)"))
        self.assertIsNone(sl.safe_url("data:text/html,x"))
        self.assertIsNone(sl.safe_url("ftp://example.com/x"))
        self.assertIsNone(sl.safe_url("relative/path"))
        self.assertIsNone(sl.safe_url(None))

    def test_duration_passthrough(self):
        self.assertEqual(sl.fmt_duration("GIF"), "GIF")
        self.assertEqual(sl.fmt_duration("61"), "1:01")
        self.assertEqual(sl.fmt_duration(0), "")
        self.assertEqual(sl.fmt_duration(None), "")


class HtmlRenderTests(unittest.TestCase):
    def make_book(self):
        return {
            "title": "Demo Shortlist",
            "subtitle": "18+",
            "generated_at": "2026-12-29",
            "sections": [
                {
                    "name": "3D · Iwara",
                    "entries": [
                        {
                            "title": "Furina Video",
                            "creator": "Artist",
                            "url": "https://www.iwara.tv/video/AbCdEf",
                            "thumb": "https://files.iwara.tv/thumb.jpg",
                            "pop": "❤ 100",
                            "duration": "2:38",
                            "note": "胡桃",
                        }
                    ],
                },
                {
                    "name": "2D · 手绘 / GIF",
                    "entries": [
                        {
                            "title": "Cat Furina",
                            "url": "https://e621.net/posts/1",
                            "thumb": "",
                            "note": "猫化GIF",
                        }
                    ],
                },
            ],
        }

    def test_clickable_cards_and_counts(self):
        page = sl.render_html(self.make_book())
        self.assertEqual(page.count('class="card"'), 2)
        self.assertEqual(page.count('class="section"'), 2)
        self.assertIn(
            '<a class="cover" href="https://www.iwara.tv/video/AbCdEf" target="_blank" '
            'rel="noopener noreferrer"><img src="https://files.iwara.tv/thumb.jpg"',
            page,
        )
        self.assertIn(
            '<a class="title" href="https://www.iwara.tv/video/AbCdEf"', page
        )
        self.assertIn('href="https://e621.net/posts/1"', page)
        self.assertIn('class="cover cover-empty"', page)
        self.assertIn('id="filter"', page)
        self.assertIn("共 2 项", page)
        self.assertNotIn('href="javascript:', page)

    def test_escapes_title_and_search_text(self):
        book = {
            "title": "<script>alert(1)</script>",
            "sections": [
                {
                    "name": "X",
                    "entries": [
                        {
                            "title": "<b>bad</b>",
                            "url": "https://example.com",
                            "thumb": "https://example.com/x.jpg",
                            "note": '"quoted"',
                        }
                    ],
                }
            ],
        }
        page = sl.render_html(book)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertIn("&lt;b&gt;bad&lt;/b&gt;", page)
        self.assertNotIn("<b>bad</b>", page)

    def test_markdown_render(self):
        md = sl.render_markdown(self.make_book())
        self.assertIn("# Demo Shortlist", md)
        self.assertIn("## 3D · Iwara（1）", md)
        self.assertIn("[观看](https://www.iwara.tv/video/AbCdEf)", md)
        self.assertIn("猫化GIF", md)

    def test_pipe_escaped_in_markdown(self):
        md = sl.render_markdown(
            {"title": "T", "sections": [{"name": "S", "entries": [{"title": "a|b"}]}]}
        )
        self.assertIn("a\\|b", md)


class BookShapeTests(unittest.TestCase):
    def test_radar_payload_converted(self):
        payload = {
            "query": "furina",
            "captured_at": "2026-12-29T17:19:53",
            "sites": {
                "iwara": {
                    "entries": [
                        {
                            "id": "ABC",
                            "title": "Video",
                            "url": "https://www.iwara.tv/video/ABC",
                            "creator": "Artist",
                            "score": 321,
                            "score_label": "likes",
                            "duration": 125,
                            "thumbnail": "https://files.iwara.tv/t.jpg",
                            "tags": ["furina"],
                        }
                    ]
                },
                "e621": {"entries": []},
            },
        }
        book = sl.normalize_book(payload)
        self.assertEqual(book["title"], "furina")
        self.assertEqual(book["generated_at"], "2026-12-29 17:19")
        self.assertEqual([s["name"] for s in book["sections"]], ["Iwara", "e621"])
        entry = book["sections"][0]["entries"][0]
        self.assertEqual(entry["pop"], "likes 321")
        self.assertEqual(entry["duration"], "2:05")
        self.assertEqual(entry["thumb"], "https://files.iwara.tv/t.jpg")

    def test_bare_list(self):
        book = sl.normalize_book([{"title": "A", "url": "https://example.com/a"}])
        self.assertEqual(sl.total_entries(book), 1)
        self.assertEqual(book["sections"][0]["name"], "清单")

    def test_overrides(self):
        book = sl.normalize_book(
            {"title": "Old", "sections": []},
            title="New",
            subtitle="Sub",
            generated_at="2026-01-01",
        )
        self.assertEqual(book["title"], "New")
        self.assertEqual(book["subtitle"], "Sub")
        self.assertEqual(book["generated_at"], "2026-01-01")

    def test_invalid_shape_raises(self):
        with self.assertRaises(ValueError):
            sl.normalize_book({"nothing": 1})


class CliTests(unittest.TestCase):
    def test_cli_writes_html_and_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "input.json"
            src.write_text(
                json.dumps(
                    {
                        "title": "CLI Test",
                        "sections": [
                            {
                                "name": "S",
                                "entries": [
                                    {
                                        "title": "Video",
                                        "url": "https://example.com/v",
                                        "thumb": "https://example.com/v.jpg",
                                    }
                                ],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            out_html = tmp_path / "out.html"
            out_md = tmp_path / "out.md"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                sl.main([str(src), "--out", str(out_html), "--md", str(out_md)])
            self.assertTrue(out_html.exists())
            self.assertTrue(out_md.exists())
            page = out_html.read_text(encoding="utf-8")
            self.assertIn("CLI Test", page)
            self.assertIn('href="https://example.com/v"', page)
            self.assertIn("Video", out_md.read_text(encoding="utf-8"))

    def test_default_out_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "book.json"
            src.write_text(
                json.dumps({"title": "T", "sections": []}), encoding="utf-8"
            )
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                sl.main([str(src)])
            self.assertTrue((tmp_path / "book.html").exists())


if __name__ == "__main__":
    unittest.main()
