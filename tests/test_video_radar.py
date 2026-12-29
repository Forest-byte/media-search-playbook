"""Unit tests for the pure helpers in video_radar.py.

Run from the repository root:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import video_radar as vr


class TagMappingTests(unittest.TestCase):
    def test_combined_chinese_terms_split(self):
        self.assertEqual(vr.resolve_tags("iwara", ["芙宁娜 丘丘人"]), ["furina", "hilichurl"])
        self.assertEqual(
            vr.resolve_tags("rule34", ["芙宁娜", "丘丘人"]),
            ["furina_(genshin_impact)", "hilichurl"],
        )

    def test_unknown_terms_passthrough(self):
        self.assertEqual(vr.resolve_tags("iwara", ["some_tag"]), ["some_tag"])

    def test_deduplicates(self):
        self.assertEqual(vr.resolve_tags("e621", ["furina", "芙宁娜"]), ["furina_(genshin_impact)"])


class HelperTests(unittest.TestCase):
    def test_looks_ai(self):
        self.assertTrue(vr.looks_ai("x", ["ai_generated"]))
        self.assertTrue(vr.looks_ai("An AI Generated picture", []))
        self.assertFalse(vr.looks_ai("hd 3d animation", ["3d", "hi_res"]))

    def test_fmt_duration(self):
        self.assertEqual(vr.fmt_duration(283), "4:43")
        self.assertEqual(vr.fmt_duration("61"), "1:01")
        self.assertEqual(vr.fmt_duration(None), "-")
        self.assertEqual(vr.fmt_duration(0), "-")


class EntryMappingTests(unittest.TestCase):
    def test_iwara_entry(self):
        raw = {
            "id": "AbCdEf123456",
            "slug": "demo-video",
            "title": "Demo",
            "rating": "ecchi",
            "numLikes": 321,
            "numViews": 4567,
            "createdAt": "2026-01-01T00:00:00.000Z",
            "tags": [{"id": "furina"}, {"id": "hilichurl"}],
            "file": {"duration": 125.4},
            "user": {"name": "Artist", "username": "artist"},
        }
        entry = vr._iwara_entry(raw)
        self.assertEqual(entry["score"], 321)
        self.assertEqual(entry["duration"], 125.4)
        self.assertEqual(entry["tags"], ["furina", "hilichurl"])
        self.assertEqual(entry["url"], "https://www.iwara.tv/video/AbCdEf123456/demo-video")
        self.assertFalse(entry["ai"])

    def test_rule34_entry_only_video(self):
        raw = {
            "id": 1,
            "file_url": "https://img.example/a.mp4",
            "tags": "furina_(genshin_impact) hilichurl video",
            "score": 9,
            "rating": "explicit",
            "owner": "someone",
        }
        entry = vr._rule34_entry(raw)
        self.assertEqual(entry["id"], "1")
        self.assertEqual(entry["score"], 9.0)
        self.assertEqual(entry["tags"][:2], ["furina_(genshin_impact)", "hilichurl"])
        self.assertIsNone(vr._rule34_entry(dict(raw, file_url="https://img.example/a.jpg")))

    def test_e621_entry_new_shape(self):
        raw = {
            "id": 456,
            "tags": ["hilichurl", "animated", "genshin_impact"],
            "rating": "e",
            "stats": {"score": {"total": 7}},
            "files": {
                "meta": {"ext": "mp4", "duration": 42.43},
                "original": {"url": "https://static1.e621.net/data/01/23/test.mp4"},
            },
            "uploader_name": "someone",
        }
        entry = vr._e621_entry(raw)
        self.assertEqual(entry["id"], "456")
        self.assertEqual(entry["score"], 7.0)
        self.assertEqual(entry["duration"], 42.43)
        self.assertEqual(entry["tags"], ["hilichurl", "animated", "genshin_impact"])
        self.assertEqual(entry["creator"], "someone")

    def test_e621_entry_old_shape_and_images(self):
        raw = {
            "id": 123,
            "tags": {"artist": ["foo"], "general": ["solo"]},
            "score": {"total": 42},
            "file": {"ext": "mp4", "url": "https://static1.e621.net/data/test.mp4"},
            "preview": {"url": "https://static1.e621.net/preview/test.jpg"},
            "sample": {"url": "https://static1.e621.net/sample/test.jpg"},
        }
        entry = vr._e621_entry(raw)
        self.assertEqual(entry["creator"], "foo")
        self.assertEqual(entry["score"], 42.0)
        self.assertEqual(entry["thumbnail"], "https://static1.e621.net/preview/test.jpg")
        self.assertEqual(entry["preview"], "https://static1.e621.net/sample/test.jpg")
        self.assertIsNone(vr._e621_entry({**raw, "file": {"ext": "jpg"}}))

    def test_iwara_thumbnail_from_file_id_and_index(self):
        raw = {
            "id": "vid",
            "title": "Cover test",
            "thumbnail": 11,
            "file": {"id": "file-uuid", "duration": 10},
            "user": {},
        }
        entry = vr._iwara_entry(raw)
        self.assertEqual(
            entry["thumbnail"],
            "https://files.iwara.tv/image/thumbnail/file-uuid/thumbnail-11.jpg",
        )
        self.assertIn("saucenao", entry["lookup"])
        self.assertIn("iqdb", entry["lookup"])

    def test_rule34_thumbnails(self):
        raw = {
            "id": 2,
            "file_url": "https://img.example/a.mp4",
            "preview_url": "https://img.example/preview.jpg",
            "sample_url": "https://img.example/sample.jpg",
            "tags": "video",
            "score": 1,
        }
        entry = vr._rule34_entry(raw)
        self.assertEqual(entry["thumbnail"], "https://img.example/preview.jpg")
        self.assertEqual(entry["preview"], "https://img.example/sample.jpg")
        self.assertEqual(entry["lookup"]["iqdb"], "https://iqdb.org/?url=https%3A%2F%2Fimg.example%2Fsample.jpg")

    def test_e621_new_shape_media_and_md5(self):
        raw = {
            "id": 9,
            "tags": ["hilichurl", "animated"],
            "rating": "e",
            "stats": {"score": {"total": 3}},
            "files": {
                "meta": {"ext": "webm", "duration": 12.5, "md5": "a" * 32},
                "original": {"url": "https://static1.e621.net/data/original.webm"},
                "preview": {"jpg": "https://static1.e621.net/preview.jpg"},
                "sample": {"jpg": "https://static1.e621.net/sample.jpg"},
            },
        }
        entry = vr._e621_entry(raw)
        self.assertEqual(entry["thumbnail"], "https://static1.e621.net/preview.jpg")
        self.assertEqual(entry["preview"], "https://static1.e621.net/sample.jpg")
        self.assertEqual(entry["md5"], "a" * 32)
        tags = urllib.parse.parse_qs(urllib.parse.urlsplit(entry["lookup"]["e621_md5"]).query)["tags"]
        self.assertEqual(tags, [f"md5:{'a' * 32}"])


class LookupTests(unittest.TestCase):
    def test_lookup_links(self):
        links = vr.lookup_links(
            thumbnail="https://img.example/thumb.jpg",
            preview="https://img.example/preview.jpg",
            md5="A" * 32,
            sha1="B" * 40,
        )
        sauce_url = urllib.parse.parse_qs(urllib.parse.urlsplit(links["saucenao"]).query)["url"]
        self.assertEqual(sauce_url, ["https://img.example/preview.jpg"])
        iqdb_url = urllib.parse.parse_qs(urllib.parse.urlsplit(links["iqdb"]).query)["url"]
        self.assertEqual(iqdb_url, ["https://img.example/preview.jpg"])
        e621_tags = urllib.parse.parse_qs(urllib.parse.urlsplit(links["e621_md5"]).query)["tags"]
        self.assertEqual(e621_tags, [f"md5:{'a' * 32}"])
        self.assertEqual(
            urllib.parse.parse_qs(urllib.parse.urlsplit(links["ehentai_exact"]).query)["f_shash"],
            ["b" * 40],
        )
        similar = urllib.parse.parse_qs(urllib.parse.urlsplit(links["ehentai_similar"]).query)
        self.assertEqual(similar["fs_similar"], ["on"])

    def test_lookup_rejects_bad_inputs(self):
        self.assertEqual(
            vr.lookup_links(thumbnail="javascript:alert(1)", preview="file:///tmp/x.jpg", md5="nope"),
            {},
        )


class TitleFilterTests(unittest.TestCase):
    def test_title_matches(self):
        self.assertTrue(vr.title_matches("Furina Dance", ["furina", "dance"]))
        self.assertFalse(vr.title_matches("Furina Dance", ["furina", "hilichurl"]))
        self.assertTrue(vr.title_matches("", []))

    def test_search_filters_before_applying_limit(self):
        iwara_results = {
            "results": [
                {"id": "a", "title": "Keep this one", "file": {"duration": 1}},
                {"id": "b", "title": "Skip this one", "file": {"duration": 1}},
            ]
        }
        with mock.patch.object(vr, "_get_json", return_value=iwara_results):
            entries = vr.search_iwara(["furina"], 1, title_filters=["keep"])
        self.assertEqual([entry["id"] for entry in entries], ["a"])

        rule34_results = [
            {"id": 1, "title": "Skip", "file_url": "https://img.example/1.mp4", "tags": "video", "score": 1},
            {"id": 2, "title": "Keep zebra", "file_url": "https://img.example/2.webm", "tags": "video", "score": 2},
        ]
        with mock.patch.object(vr, "_get_json", return_value=rule34_results):
            entries = vr.search_rule34(
                ["furina"], 1, creds={"user_id": "u", "api_key": "k"}, title_filters=["zebra"]
            )
        self.assertEqual([entry["id"] for entry in entries], ["2"])

        e621_results = [
            {
                "id": 3,
                "title": "Skip",
                "tags": ["animated"],
                "stats": {"score": {"total": 1}},
                "files": {"meta": {"ext": "mp4"}, "original": {"url": "https://e621.net/a.mp4"}},
            },
            {
                "id": 4,
                "title": "Keep zebra",
                "tags": ["animated"],
                "stats": {"score": {"total": 2}},
                "files": {"meta": {"ext": "webm"}, "original": {"url": "https://e621.net/b.webm"}},
            },
        ]
        with mock.patch.object(vr, "_get_json", return_value=e621_results):
            entries = vr.search_e621(["furina"], 1, creds={}, title_filters=["zebra"])
        self.assertEqual([entry["id"] for entry in entries], ["4"])


class OutputTests(unittest.TestCase):
    def test_render_markdown(self):
        entries = [
            {
                "site": "iwara",
                "id": "id1",
                "title": "A | B",
                "url": "https://example.invalid/v",
                "creator": "someone",
                "score": 12,
                "score_label": "likes",
                "duration": 125,
                "rating": "ecchi",
            }
        ]
        md = vr.render_markdown(["furina"], {"iwara": entries, "rule34": []})
        self.assertIn("### Iwara", md)
        self.assertIn("### rule34", md)
        self.assertIn("A \\| B", md)
        self.assertIn("likes 12", md)
        self.assertIn("2:05", md)

    def test_render_html_cards_and_escaping(self):
        entries = [
            {
                "site": "iwara",
                "id": "id1",
                "title": '<script>alert("x")</script>',
                "url": "javascript:alert(1)",
                "creator": "someone",
                "score": 12,
                "score_label": "likes",
                "duration": 125,
                "rating": "ecchi",
                "tags": ["furina", "<b>tag</b>"],
                "thumbnail": "https://img.example/cover.jpg",
                "preview": "https://img.example/sample.jpg",
                "lookup": {
                    "saucenao": "https://saucenao.com/search.php?url=https%3A%2F%2Fimg.example%2Fcover.jpg",
                    "iqdb": "https://iqdb.org/?url=https%3A%2F%2Fimg.example%2Fcover.jpg",
                },
            }
        ]
        rendered = vr.render_html(["furina"], {"iwara": entries})
        self.assertTrue(rendered.startswith("<!DOCTYPE html>"))
        self.assertIn('<article class="card">', rendered)
        self.assertIn('<img src="https://img.example/sample.jpg"', rendered)
        self.assertIn("SauceNAO", rendered)
        self.assertIn("IQDB", rendered)
        self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;", rendered)
        self.assertIn("&lt;b&gt;tag&lt;/b&gt;", rendered)
        self.assertNotIn("javascript:alert", rendered)
        self.assertNotIn("<script>", rendered)

    def test_render_html_uses_thumbnail_without_preview(self):
        entries = [{"site": "iwara", "id": "id1", "title": "Demo", "url": "https://example.invalid/v"}]
        entries[0]["thumbnail"] = "https://img.example/cover.jpg"
        rendered = vr.render_html(["furina"], {"iwara": entries})
        self.assertIn('<img src="https://img.example/cover.jpg"', rendered)


class ImageLookupTests(unittest.TestCase):
    def test_hash_and_render_local_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cover.bin"
            path.write_bytes(b"hello")
            info = vr.hash_image(path)
            self.assertEqual(info["size"], 5)
            self.assertEqual(info["sha1"], hashlib.sha1(b"hello").hexdigest())
            self.assertEqual(info["md5"], hashlib.md5(b"hello").hexdigest())
            images = vr.collect_image_lookup([str(path)])
            self.assertIn("ehentai_exact", images[0]["lookup"])
            self.assertIn("e621_md5", images[0]["lookup"])
            rendered = vr.render_image_lookup(images)
            self.assertIn("E-Hentai SHA-1", rendered)
            self.assertIn(info["sha1"], rendered)
            self.assertIn("no file was uploaded", rendered)

    def test_missing_image_raises(self):
        with self.assertRaises(FileNotFoundError):
            vr.collect_image_lookup([os.path.join(tempfile.gettempdir(), "definitely-missing-image.png")])

    def test_lookup_image_cli_writes_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cover.png"
            path.write_bytes(b"fake image")
            out_dir = Path(tmp) / "out"
            argv = ["video_radar.py", "--lookup-image", str(path), "--out-dir", str(out_dir)]
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
                vr.main()
            json_files = list(out_dir.glob("image-cover-*.json"))
            html_md_files = list(out_dir.glob("image-cover-*.md"))
            self.assertEqual(len(json_files), 1)
            self.assertEqual(len(html_md_files), 1)
            payload = json.loads(json_files[0].read_text(encoding="utf-8"))
            self.assertEqual(payload["mode"], "image-lookup")
            self.assertEqual(payload["images"][0]["sha1"], hashlib.sha1(b"fake image").hexdigest())


class CliSearchTests(unittest.TestCase):
    def test_search_writes_markdown_json_and_html(self):
        entry = {
            "site": "iwara",
            "id": "id1",
            "title": "Demo cover",
            "url": "https://www.iwara.tv/video/id1",
            "creator": "someone",
            "score": 12,
            "score_label": "likes",
            "duration": 125,
            "rating": "ecchi",
            "tags": ["furina"],
            "thumbnail": "https://img.example/cover.jpg",
            "lookup": {"saucenao": "https://saucenao.com/search.php?url=x"},
        }
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            argv = [
                "video_radar.py",
                "furina",
                "--sites",
                "iwara",
                "--title",
                "cover",
                "--out-dir",
                str(out_dir),
            ]
            with mock.patch.object(vr, "load_credentials", return_value={}), mock.patch.object(
                sys, "argv", argv
            ), mock.patch.object(vr, "search_iwara", return_value=[entry]) as search, contextlib.redirect_stdout(
                io.StringIO()
            ):
                vr.main()
            self.assertEqual(search.call_args.kwargs["title_filters"], ["cover"])
            md_files = list(out_dir.glob("furina-*.md"))
            json_files = list(out_dir.glob("furina-*.json"))
            html_files = list(out_dir.glob("furina-*.html"))
            self.assertEqual((len(md_files), len(json_files), len(html_files)), (1, 1, 1))
            payload = json.loads(json_files[0].read_text(encoding="utf-8"))
            self.assertEqual(payload["filters"]["title"], ["cover"])
            self.assertEqual(payload["sites"]["iwara"]["entries"][0]["thumbnail"], "https://img.example/cover.jpg")
            self.assertIn('<article class="card">', html_files[0].read_text(encoding="utf-8"))


class CredentialTests(unittest.TestCase):
    def test_config_file_loaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text('[rule34]\nuser_id = "7"\napi_key = "k"\n', encoding="utf-8")
            env = {k: "" for k in ("RULE34_USER_ID", "RULE34_API_KEY", "E621_USERNAME", "E621_API_KEY")}
            env["MEDIA_SEARCH_CONFIG"] = str(path)
            with mock.patch.dict(os.environ, env):
                creds = vr.load_credentials()
            self.assertEqual(creds["rule34"], {"user_id": "7", "api_key": "k"})

    def test_media_hunter_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text('[sites.e621]\nusername = "u"\napi_key = "k"\n', encoding="utf-8")
            env = {k: "" for k in ("RULE34_USER_ID", "RULE34_API_KEY", "E621_USERNAME", "E621_API_KEY")}
            env["MEDIA_SEARCH_CONFIG"] = str(path)
            with mock.patch.dict(os.environ, env):
                creds = vr.load_credentials()
            self.assertEqual(creds["e621"], {"username": "u", "api_key": "k"})


if __name__ == "__main__":
    unittest.main()
