import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from dreamcast_release_names import ReleaseNames


class NetworkPatchRenameTests(unittest.TestCase):
    def test_labelled_network_patches_keep_existing_identity(self):
        resolver = ReleaseNames.__new__(ReleaseNames)

        def forbidden(*args):
            self.fail("Labelled patch must not be renamed from RA hash")

        resolver.identify = forbidden
        for token in ("DCNET", "DC-Net", "DREAMPI", "Dream Pi", "Flycast", "DC Now"):
            with self.subTest(token=token):
                name = f"Sega Tetris (Japan) ({token})"
                self.assertEqual(resolver.resolve(Path(name + ".gdi"), name)[0], name)
