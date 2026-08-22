import unittest

from omarchy_aerials.catalog import choose_url, downloadable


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
        self.assertEqual(result, [{"id": "one", "name": "Earth", "url": "one.mov"}])


if __name__ == "__main__":
    unittest.main()
