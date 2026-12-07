import sys
from pathlib import Path
import struct
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from media_structure import check

class MediaStructureTests(unittest.TestCase):
    def test_cue(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "game.cue"
            p.with_suffix(".bin").write_bytes(b"data")
            p.write_text('FILE "game.bin" BINARY\n TRACK 01 MODE1/2352\n INDEX 01 00:00:00\n')
            self.assertEqual(check(p, "playstation")[0], "DESCRIPTOR_CHECKED")
            p.with_suffix(".bin").unlink()
            with self.assertRaises(ValueError):
                check(p, "playstation")

    def test_gdi(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "game.gdi"
            (p.parent / "track01.bin").write_bytes(b"data")
            p.write_text("1\n1 0 4 2352 track01.bin 0\n")
            self.assertEqual(check(p, "dreamcast")[0], "DESCRIPTOR_CHECKED")
            p.write_text("2\n1 0 4 2352 track01.bin 0\n")
            with self.assertRaises(ValueError):
                check(p, "dreamcast")

    def test_wbfs(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "game.wbfs"
            p.write_bytes(b"WBFS" + struct.pack(">I", 100) + bytes([9, 21, 0, 0]))
            self.assertEqual(check(p, "wii")[0], "STRUCTURE_CHECKED")
            p.write_bytes(b"broken")
            with self.assertRaises(ValueError):
                check(p, "wii")

    def test_chd(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "game.chd"
            p.write_bytes(b"MComprHD" + struct.pack(">II", 124, 5) + bytes(108))
            self.assertEqual(check(p, "saturn")[0], "STRUCTURE_CHECKED")
            p.write_bytes(b"MComprHD" + struct.pack(">II", 124, 5))
            with self.assertRaises(ValueError):
                check(p, "saturn")

if __name__ == "__main__":
    unittest.main()
