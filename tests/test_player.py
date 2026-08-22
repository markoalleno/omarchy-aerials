import json
import os
import signal
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from omarchy_aerials.player import update_covered


class PlayerTests(unittest.TestCase):
    def test_covered_monitor_pauses_and_exposed_monitor_resumes(self):
        monitors = [{"name": "DP-1", "x": 0, "y": 0, "width": 100, "height": 100, "activeWorkspace": {"id": 1}}]
        clients = [{"workspace": {"id": 1}, "at": [0, 0], "size": [100, 95], "floating": False, "hidden": False}]
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            state.joinpath("players.json").write_text(json.dumps({"players": [{"pid": 42, "monitor": "DP-1", "video": "x.mov", "paused": False}]}))
            outputs = [json.dumps(monitors), json.dumps(clients)]
            with patch("subprocess.check_output", side_effect=outputs), patch("os.kill") as kill:
                update_covered(state, .9)
                kill.assert_called_once_with(42, signal.SIGSTOP)
            saved = json.loads(state.joinpath("players.json").read_text())
            self.assertTrue(saved["players"][0]["paused"])

