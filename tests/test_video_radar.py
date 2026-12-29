"""Unit tests for the pure helpers in video_radar.py.

Run from the repository root:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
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
        }
        entry = vr._e621_entry(raw)
        self.assertEqual(entry["creator"], "foo")
        self.assertEqual(entry["score"], 42.0)
        self.assertIsNone(vr._e621_entry({**raw, "file": {"ext": "jpg"}}))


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
