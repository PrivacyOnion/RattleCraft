"""Exercise village generation on the wire and check compatibility after reload."""
import shutil
import unittest
from pathlib import Path

from test_proof_world import Land, world


class VillageGeneration(unittest.TestCase):
    def test_reload_and_previous_generator(self):
        with world() as arena:
            def doors():
                return sorted(Land(arena.a, -27, 41).find(64))

            def restart(legacy=False):
                arena.a.cmd("/save-all", 1.0)
                for player in arena.players:
                    player.close()
                arena.players.clear()
                arena.srv.stop_keep()
                home = Path(arena.srv.tmpdir)
                level = home / "save" / "level.txt"
                text = level.read_text()
                self.assertIn("GEN villages-v2\n", text)
                if legacy:
                    # An unversioned save uses the original two-house generator.
                    level.write_text(text.replace("GEN villages-v2\n", ""))
                    (home / "save" / "manifest.txt").unlink()
                    shutil.rmtree(home / "save.bak", ignore_errors=True)
                arena.srv.start()
                arena.a = arena.player("Anna")

            original = doors()
            self.assertEqual(len(original), 12)
            restart()
            self.assertEqual(doors(), original)
            restart(legacy=True)
            self.assertEqual(len(doors()), 4)


if __name__ == "__main__":
    unittest.main()
