"""Panel integration with an isolated server, using only the standard library."""
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

from _server_bin import require_server_bin
from prooflib import Player
from test_v26_live_world import free_port

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "panel"))
import panel


class PanelConsole(unittest.TestCase):
    def test_console_and_roster(self):
        with tempfile.TemporaryDirectory() as home:
            server = panel.Server(Path(home))
            server.dir.mkdir()
            shutil.copy2(require_server_bin(), server.binary)
            port = free_port()
            (server.dir / "server.properties").write_text(f"server-port={port}\nserver-ip=127.0.0.1\n")
            self.assertEqual(server.start(), "Starting")
            player = None
            try:
                for _ in range(100):
                    if panel.ping(port):
                        break
                    time.sleep(0.1)
                player = Player(port, "River").join()
                for _ in range(60):
                    if server.player_names(1) == ["River"]:
                        break
                    time.sleep(0.1)
                self.assertEqual(server.player_names(1), ["River"])
                self.assertFalse(any("Players (" in line for line in server.since(0)[0]))
                for cmd in ("help", "list", "op River", "deop River", "unknown-command"):
                    self.assertEqual(server.command(cmd), "Sent")
                for _ in range(50):
                    if any("Unknown command" in l for l in server.since(0)[0]):
                        break
                    time.sleep(0.1)
                lines, count, times = server.since(0)
                self.assertEqual(len(lines), len(times))
                self.assertTrue(all(t > 0 for t in times))
                for part in ("Commands:", "Players (1): River", "River is now an operator",
                             "River is no longer an operator", "Unknown command"):
                    self.assertIn(part, "\n".join(lines))
                self.assertEqual(server.since(count)[0], [])
                self.assertGreater(server.usage()[1], 0)
            finally:
                if player:
                    player.close()
                self.assertEqual(server.stop(), "Stopped")
                server.proc.stdin.close()
                server.proc.stdout.close()


if __name__ == "__main__":
    unittest.main()
