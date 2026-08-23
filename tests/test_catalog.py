import unittest

from omarchy_aerials.catalog import choose_url, downloadable, films, plan_sync, select


class CatalogTests(unittest.TestCase):
    def test_prefers_4k_sdr_without_high_fps(self):
        asset = {
            "url-4K-SDR-240FPS": "fast.mov",
            "url-4K-SDR": "normal.mov",
            "url-4K-HDR": "hdr.mov",
        }
        self.assertEqual(choose_url(asset, "4k-sdr"), "normal.mov")

    def test_hdr_preference_and_fallback(self):
        self.assertEqual(choose_url({"url-4K-HDR": "hdr.mov", "url-4K-SDR": "sdr.mov"}, "4k-hdr"), "hdr.mov")
        self.assertEqual(choose_url({"url-1080-SDR": "hd.mov"}, "4k-sdr"), "hd.mov")

    def test_downloadable_normalizes_assets(self):
        result = downloadable([{"id": "one", "accessibilityLabel": "Earth", "url-4K-SDR": "one.mov"}], "4k-sdr")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["id"], "one")
        self.assertEqual(result[0]["name"], "Earth")
        self.assertEqual(result[0]["url"], "one.mov")

    def test_films_disambiguates_duplicate_names(self):
        assets = [
            {"id": "a", "accessibilityLabel": "Hawaii", "shotID": "H007_C003", "url-4K-SDR": "a.mov", "categories": ["A33A55D9-EDEA-4596-A850-6C10B54FBBB5"]},
            {"id": "b", "accessibilityLabel": "Hawaii", "shotID": "H004_C009", "url-4K-SDR": "b.mov", "categories": ["A33A55D9-EDEA-4596-A850-6C10B54FBBB5"]},
            {"id": "c", "accessibilityLabel": "Korea and Japan Night", "shotID": "GMT026", "url-4K-SDR": "c.mov", "categories": ["55B7C95D-CEAF-4FD8-ADEF-F5BC657D8F6D"]},
        ]
        result = films(assets, "4k-sdr")
        labels = {item["id"]: item["label"] for item in result}
        self.assertEqual(labels["a"], "Hawaii  ·  H007_C003")
        self.assertEqual(labels["c"], "Korea and Japan Night")
        self.assertEqual({item["id"]: item["category"] for item in result}["c"], "Space")

    def test_select_prefers_exact_name(self):
        items = films([
            {"id": "beach", "accessibilityLabel": "China Beach, Curry County, Oregon", "shotID": "B1", "url-4K-SDR": "beach.mov"},
            {"id": "china-1", "accessibilityLabel": "China", "shotID": "C1", "url-4K-SDR": "c1.mov"},
            {"id": "china-2", "accessibilityLabel": "China", "shotID": "C2", "url-4K-SDR": "c2.mov"},
        ], "4k-sdr")
        self.assertEqual([item["id"] for item in select(items, names=["China"])], ["china-1", "china-2"])
        self.assertEqual([item["id"] for item in select(items, names=["japan"])], [])
        self.assertEqual([item["id"] for item in select(items, names=["China Beach"])], ["beach"])

    def test_plan_sync_named_wanted_and_none(self):
        items = films([
            {"id": "hawaii", "accessibilityLabel": "Hawaii", "shotID": "H1", "url-4K-SDR": "h.mov"},
            {"id": "iceland", "accessibilityLabel": "Iceland", "shotID": "I1", "url-4K-SDR": "i.mov"},
        ], "4k-sdr")
        pending, extra, mode = plan_sync(items, set(), [], names=["Hawaii"])
        self.assertEqual(mode, "named")
        self.assertEqual(extra, ["hawaii"])
        self.assertEqual([item["id"] for item in pending], ["hawaii"])

        pending, extra, mode = plan_sync(items, {"hawaii"}, ["hawaii", "iceland"])
        self.assertEqual(mode, "wanted")
        self.assertEqual(extra, [])
        self.assertEqual([item["id"] for item in pending], ["iceland"])

        pending, extra, mode = plan_sync(items, set(), [])
        self.assertEqual(mode, "none")
        self.assertEqual(pending, [])

        pending, extra, mode = plan_sync(items, set(), [], count=1)
        self.assertEqual(mode, "count")
        self.assertEqual(len(pending), 1)

    def test_safe_id_and_contained_paths(self):
        from omarchy_aerials.catalog import contained_file, display_text, films, media_suffix, safe_id
        import tempfile
        from pathlib import Path

        self.assertEqual(safe_id("009BA758-7060-4479-8EE8-FB9B40C8FB97"), "009BA758-7060-4479-8EE8-FB9B40C8FB97")
        self.assertIsNone(safe_id("../etc/passwd"))
        self.assertIsNone(safe_id("foo/bar"))
        self.assertIsNone(safe_id("foo\\bar"))
        self.assertIsNone(safe_id(""))
        self.assertEqual(display_text("<b>Hawaii</b>\nNight"), "bHawaii/b Night")
        self.assertEqual(media_suffix("https://sylvan.apple.com/x/y.MOV"), ".mov")
        self.assertEqual(media_suffix("https://sylvan.apple.com/x/y.exe"), ".mov")
        skipped = films([{"id": "../escape", "accessibilityLabel": "Bad", "url-4K-SDR": "https://sylvan.apple.com/a.mov"}], "4k-sdr")
        self.assertEqual(skipped, [])
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder) / "videos"
            target = contained_file(directory, "ok.mov")
            self.assertTrue(str(target).startswith(str(directory.resolve())))
            with self.assertRaises(RuntimeError):
                contained_file(directory, "../escape.mov")

    def test_check_url_rejects_private_and_non_apple_hosts(self):
        from omarchy_aerials.catalog import check_url

        with self.assertRaises(RuntimeError):
            check_url("http://sylvan.apple.com/a.mov")
        with self.assertRaises(RuntimeError):
            check_url("https://127.0.0.1/a.mov")
        with self.assertRaises(RuntimeError):
            check_url("https://example.com/a.mov")
        with self.assertRaises(RuntimeError):
            check_url("https://user:pass@sylvan.apple.com/a.mov")

    def test_catalog_entry_member_rejects_unsafe_tar_files(self):
        import tarfile
        from omarchy_aerials.catalog import MAX_ENTRIES_BYTES, catalog_entry_member

        good = tarfile.TarInfo("entries.json")
        good.size = 100
        good.type = tarfile.REGTYPE
        self.assertTrue(catalog_entry_member(good))

        other = tarfile.TarInfo("other.json")
        other.size = 100
        other.type = tarfile.REGTYPE
        self.assertFalse(catalog_entry_member(other))

        link = tarfile.TarInfo("entries.json")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        with self.assertRaises(RuntimeError):
            catalog_entry_member(link)

        huge = tarfile.TarInfo("entries.json")
        huge.size = MAX_ENTRIES_BYTES + 1
        huge.type = tarfile.REGTYPE
        with self.assertRaises(RuntimeError):
            catalog_entry_member(huge)

        nested = tarfile.TarInfo("../entries.json")
        nested.size = 100
        nested.type = tarfile.REGTYPE
        with self.assertRaises(RuntimeError):
            catalog_entry_member(nested)

    def test_entries_from_tar_reads_capped_json(self):
        import io
        import json
        import tarfile
        from omarchy_aerials.catalog import entries_from_tar

        payload = json.dumps({"assets": [{"id": "ok"}]}).encode()
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as archive:
            info = tarfile.TarInfo("entries.json")
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))
        self.assertEqual(entries_from_tar(buf.getvalue())[0]["id"], "ok")

    def test_cache_download_limit_never_exceeds_cap(self):
        import tempfile
        from pathlib import Path
        from omarchy_aerials.catalog import CacheLimitReached, cache_download_limit

        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            directory.joinpath("one.mov").write_bytes(b"x" * 700)
            self.assertEqual(cache_download_limit(directory, 1000 / 1024**3), 300)
            directory.joinpath("two.mov").write_bytes(b"x" * 300)
            with self.assertRaises(CacheLimitReached):
                cache_download_limit(directory, 1000 / 1024**3)

    def test_capped_download_removes_partial_file(self):
        import io
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from omarchy_aerials.catalog import CacheLimitReached, download

        item = {"id": "safe-id", "url": "https://sylvan.apple.com/video.mov"}
        response = io.BytesIO(b"x" * 11)
        with tempfile.TemporaryDirectory() as folder, \
                patch("omarchy_aerials.catalog.check_url"), \
                patch("omarchy_aerials.catalog.open_url", return_value=response):
            with self.assertRaises(CacheLimitReached):
                download(item, Path(folder), max_bytes=10)
            self.assertEqual(list(Path(folder).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
