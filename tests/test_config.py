import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from omarchy_aerials import config


class ConfigTests(unittest.TestCase):
    def test_ensure_and_load(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "XDG_CONFIG_HOME": folder + "/config",
            "XDG_CACHE_HOME": folder + "/cache",
            "XDG_STATE_HOME": folder + "/state",
        }):
            file = config.ensure()
            self.assertTrue(file.exists())
            self.assertEqual(config.load()["cache_count"], 100)
            file.write_text("cache_count = 0\nquality = '4k-hdr'\nauto_pause = false\n")
            loaded = config.load()
            self.assertEqual(loaded["cache_count"], 0)
            self.assertEqual(loaded["quality"], "4k-hdr")
            self.assertFalse(loaded["auto_pause"])
            config.save({"cycle_minutes": 5})
            self.assertEqual(config.load()["cycle_minutes"], 5)
            config.save({"wanted": ["hawaii", "iceland"]})
            self.assertEqual(config.load()["wanted"], ["hawaii", "iceland"])
            self.assertIn("wanted = ['hawaii', 'iceland']", file.read_text())

