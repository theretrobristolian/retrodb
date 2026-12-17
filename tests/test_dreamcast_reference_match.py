"""Synthetic hash checks; no ROM content stored in the repository."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
from dreamcast_patch_reference import digest_stream, gdi_layout
from dreamcast_reference_match import ReferenceMatcher


class ReferenceMatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.track = self.root / "track.bin"
        self.track.write_bytes(b"x" * 2048)
        self.gdi = self.root / "game.gdi"
        self.gdi.write_text("1\n1 0 4 2048 track.bin 0\n")
        with self.track.open("rb") as f:
            hashes = digest_stream(f)
        layout = gdi_layout(self.gdi, {self.track: hashes})
        self.chd = self.root / "game.chd"
        self.chd.write_bytes(b"MComprHD" + b"x" * 32)
        self.cdi = self.root / "game.cdi"
        self.cdi.write_bytes(b"synthetic")
        self.register = self.root / "register.json"
        self.register.write_text(json.dumps({
            "schema_version": 1, "archives": [{
                "archive": "sega-tetris-patched-gdi.zip", "source": "reference",
                "title": "Sega Tetris", "variant": "Japanese private-server patch", "modification": "network",
                "images": [dict(layout, format="gdi", reference_chd={"sha1": "a"*40, "data_sha1":"b"*40}),
                           {"format": "cdi", "size_bytes": self.cdi.stat().st_size,
                            "sha256": hashlib.sha256(self.cdi.read_bytes()).hexdigest()}]}]}))
        self.matcher = ReferenceMatcher(self.root, self.register, self.root / "cache", chdman="synthetic")
        self.addCleanup(self.matcher.close)

    def test_gdi_and_cdi_cache_and_change(self):
        self.assertEqual(self.matcher.match(self.gdi, [self.gdi,self.track])["method"], "GDI_TRACKS")
        self.assertEqual(self.matcher.match(self.cdi, [self.cdi])["method"], "CDI_SHA256")
        with patch("dreamcast_reference_match.digest_stream", side_effect=AssertionError("should not hash")):
            self.assertTrue(self.matcher.match(self.gdi, [self.gdi,self.track]))
            self.assertTrue(self.matcher.match(self.cdi, [self.cdi]))
        self.track.write_bytes(b"y" * 2048)
        self.assertIsNone(self.matcher.match(self.gdi, [self.gdi,self.track]))
        self.assertEqual(self.matcher.hits, 2)

    def test_chd_header_candidate_must_verify(self):
        with patch("dreamcast_reference_match.chd_info", return_value={"sha1":"a"*40,"data_sha1":"b"*40}), patch("dreamcast_reference_match.subprocess.run") as verify:
            verify.side_effect = subprocess.CalledProcessError(1,"chdman")
            with self.assertRaises(subprocess.CalledProcessError):
                self.matcher.match(self.chd,[self.chd])
            verify.side_effect = None
            self.assertEqual(self.matcher.match(self.chd,[self.chd])["method"], "CHD_VERIFIED")
            self.assertEqual(verify.call_count, 2)
            self.assertTrue(self.matcher.match(self.chd,[self.chd]))
            self.assertEqual(verify.call_count, 2)

    def test_geometry_mismatch_skips_track_read(self):
        self.track.write_bytes(b"x"*4096)
        with patch("dreamcast_reference_match.digest_stream", side_effect=AssertionError("should not hash")):
            self.assertIsNone(self.matcher.match(self.gdi,[self.gdi,self.track]))

    def test_real_reference_catalogue(self):
        m = ReferenceMatcher(self.root, cache_dir=self.root / "other", chdman="synthetic")
        self.addCleanup(m.close)
        self.assertEqual(len(m.chd), 13)
        self.assertEqual(len(m.gdi), 13)
        self.assertEqual(len(m.cdi), 15)
        self.assertTrue(all(len(v)==1 for v in m.chd.values()))


if __name__ == "__main__":
    unittest.main()
