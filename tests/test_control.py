import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from omarchy_aerials import config, control


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "XDG_CONFIG_HOME": self.folder.name + "/config",
            "XDG_CACHE_HOME": self.folder.name + "/cache",
            "XDG_STATE_HOME": self.folder.name + "/state",
        })
        self.env.start()
        config.ensure()
        videos = config.paths()["cache"] / "videos"
        videos.mkdir(parents=True)
        self.one = videos / "one.mov"
        self.two = videos / "two.mov"
        self.one.write_bytes(b"one")
        self.two.write_bytes(b"two")

    def tearDown(self):
        self.env.stop()
        self.folder.cleanup()

    def test_history_previous_replays_last_videos(self):
        with patch("omarchy_aerials.player.play") as play:
            play.side_effect = [
                [{"video": str(self.one), "monitor": "HDMI-A-1", "pid": 1, "paused": False}],
                [{"video": str(self.two), "monitor": "HDMI-A-1", "pid": 2, "paused": False}],
                [{"video": str(self.one), "monitor": "HDMI-A-1", "pid": 3, "paused": False}],
            ]
            control.play_files([self.one])
            control.play_files([self.two])
            control.previous_aerial()
            self.assertEqual(play.call_args.args[0], [self.one])
            self.assertEqual(control.history()[-1], ["one"])

    def test_save_frequency(self):
        with patch("omarchy_aerials.control.notify"):
            control.set_frequency(5)
        self.assertEqual(config.load()["cycle_minutes"], 5)

    def test_select_by_id(self):
        with patch("omarchy_aerials.player.play") as play:
            play.return_value = [{"video": str(self.two), "monitor": "HDMI-A-1", "pid": 1, "paused": False}]
            control.select_aerial("two")
            self.assertEqual(play.call_args.args[0], [self.two])

    def test_favorite_toggle(self):
        config.paths()["state"].mkdir(parents=True, exist_ok=True)
        (config.paths()["state"] / "players.json").write_text(json.dumps({
            "players": [{"video": str(self.one), "monitor": "HDMI-A-1", "pid": 1, "paused": False}],
        }))
        with patch("omarchy_aerials.control.notify"):
            control.save_favorite()
            self.assertEqual(control.favorites(), {"one"})
            control.save_favorite()
            self.assertEqual(control.favorites(), set())


if __name__ == "__main__":
    unittest.main()
