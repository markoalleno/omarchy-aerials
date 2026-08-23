import json
import os
import signal
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

from omarchy_aerials.player import signal_player, stop, update_covered


class PlayerTests(unittest.TestCase):
    def test_covered_monitor_pauses_and_exposed_monitor_resumes(self):
        monitors = [{"name": "DP-1", "x": 0, "y": 0, "width": 100, "height": 100, "activeWorkspace": {"id": 1}}]
        clients = [{"workspace": {"id": 1}, "at": [0, 0], "size": [100, 95], "floating": False, "hidden": False}]
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            state.joinpath("players.json").write_text(json.dumps({"players": [{"pid": 42, "monitor": "DP-1", "video": "x.mov", "paused": False, "comm": "mpvpaper", "starttime": "99"}]}))
            outputs = [json.dumps(monitors), json.dumps(clients)]
            identity = {"pid": 42, "comm": "mpvpaper", "starttime": "99"}
            with patch("subprocess.check_output", side_effect=outputs), patch("omarchy_aerials.player.process_fingerprint", return_value=identity), patch("os.kill") as kill:
                update_covered(state, .9)
                kill.assert_called_once_with(42, signal.SIGSTOP)
            saved = json.loads(state.joinpath("players.json").read_text())
            self.assertTrue(saved["players"][0]["paused"])

    def test_signal_player_ignores_reused_pids(self):
        record = {"pid": 42, "comm": "mpvpaper", "starttime": "10"}
        with patch("omarchy_aerials.player.process_fingerprint", return_value={"pid": 42, "comm": "bash", "starttime": "10"}), patch("os.kill") as kill:
            self.assertFalse(signal_player(record, signal.SIGTERM))
            kill.assert_not_called()
        with patch("omarchy_aerials.player.process_fingerprint", return_value={"pid": 42, "comm": "mpvpaper", "starttime": "99"}), patch("os.kill") as kill:
            self.assertFalse(signal_player(record, signal.SIGTERM))
            kill.assert_not_called()
        with patch("omarchy_aerials.player.process_fingerprint", return_value={"pid": 42, "comm": "mpvpaper", "starttime": "10"}), patch("os.kill") as kill:
            self.assertTrue(signal_player(record, signal.SIGTERM))
            kill.assert_called_once_with(42, signal.SIGTERM)

    def test_legacy_integer_pid_records_are_not_signaled(self):
        with patch("omarchy_aerials.player.process_fingerprint", return_value={"pid": 42, "comm": "mpvpaper", "starttime": "10"}), patch("os.kill") as kill:
            self.assertFalse(signal_player(42, signal.SIGTERM))
            kill.assert_not_called()
        with patch("omarchy_aerials.player.process_fingerprint", return_value={"pid": 42, "comm": "mpvpaper", "starttime": "10"}), patch("os.kill") as kill:
            self.assertFalse(signal_player({"pid": 42, "comm": "mpvpaper", "starttime": ""}, signal.SIGTERM))
            kill.assert_not_called()

    def test_stop_continues_paused_player_before_terminating(self):
        record = {"pid": 42, "comm": "mpvpaper", "starttime": "10", "paused": True}
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            state.joinpath("players.json").write_text(json.dumps({"players": [record]}))
            with patch("omarchy_aerials.player.signal_player", return_value=True) as send:
                stop(state)
            self.assertEqual(send.call_args_list, [
                call(record, signal.SIGCONT),
                call(record, signal.SIGTERM),
            ])
            self.assertFalse(state.joinpath("players.json").exists())


if __name__ == "__main__":
    unittest.main()
