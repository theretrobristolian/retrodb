"""Exercise reference-backed rename without commercial image data."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from dreamcast_patch_reference import digest_stream, gdi_layout
from dreamcast_reference_match import ReferenceMatcher
from dreamcast_rename import apply, canonical, plan, reference_name, tracks


class ReferenceRenameTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.root = base / "collection"
        self.folder = self.root / "gdi" / "Aero Dancing FSD (Server Patched)"
        self.folder.mkdir(parents=True)
        self.disc = self.folder / "Aero Dancing F - Todoroki Tsubasa no Hatsu Hikou v2.000 (2000)(CRI)(JP)[!].gdi"
        self.disc.write_text('1\n1 0 4 2048 track01.iso 0\n')
        self.track = self.folder / "track01.iso"
        self.track.write_bytes(b"x" * 2048)
        with self.track.open("rb") as f:
            h = digest_stream(f)
        layout = gdi_layout(self.disc, {self.track: h})
        self.boot = b"b" * 32768
        self.register = base / "register.json"
        self.register.write_text(json.dumps({
            "schema_version": 1, "archives": [{
                "archive": "aero-fsd-patched-gdi.zip", "source": "reference",
                "title": "Aero Dancing FSD", "variant": "Private-server patch",
                "modification": "network",
                "images": [dict(layout, format="gdi", name="release/disc.gdi")],
                "members": [{"name": "release/IP.BIN", "size_bytes": len(self.boot),
                             "sha256": hashlib.sha256(self.boot).hexdigest()}]}]}))
        self.matcher = ReferenceMatcher(self.root, self.register, base / "cache", chdman="")
        self.addCleanup(self.matcher.close)
        self.resolver = Mock()
        self.resolver.resolve.side_effect = AssertionError("Must not resolve verified or folder-labelled patch with RA")
        self.journal = base / "journal.jsonl"

    def test_exact_match_renames_isolated_release_and_preserves_tracks(self):
        original_descriptor = self.disc.read_bytes()
        original_track = self.track.read_bytes()
        target = self.root / "gdi/Aero Dancing FSD (Japan) (DREAMPI)/Aero Dancing FSD (Japan) (DREAMPI).gdi"
        rows = plan(self.root, reference=self.matcher, resolver=self.resolver)
        self.assertEqual(rows[0]["status"], "PROPOSED")
        self.assertEqual(rows[0]["destination"], target.relative_to(self.root).as_posix())
        self.assertIn("GDI_TRACKS", rows[0]["reason"])
        apply(self.root, rows, self.journal)
        self.assertEqual(target.read_bytes(), original_descriptor)
        self.assertEqual((target.parent / "track01.iso").read_bytes(), original_track)
        self.assertEqual(tracks(target), ["track01.iso"])
        self.assertFalse(self.folder.exists())
        self.assertEqual(plan(self.root, reference=self.matcher, resolver=self.resolver)[0]["status"], "VALID")

    def test_registered_boot_file_moves_with_release_without_rehashing_tracks(self):
        boot = self.folder / "IP.BIN"
        boot.write_bytes(self.boot)
        rows = plan(self.root, reference=self.matcher, resolver=self.resolver)
        self.assertEqual(rows[0]["status"], "PROPOSED")
        self.assertIn("verified IP.BIN", rows[0]["reason"])
        checked = self.matcher.checked
        rows = plan(self.root, reference=self.matcher, resolver=self.resolver)
        self.assertEqual(self.matcher.checked, checked)
        self.assertEqual(rows[0]["size_bytes"], self.disc.stat().st_size + self.track.stat().st_size + len(self.boot))
        apply(self.root, rows, self.journal)
        dest = self.root / rows[0]["destination"]
        self.assertEqual((dest.parent / "IP.BIN").read_bytes(), self.boot)
        self.assertFalse(self.folder.exists())
        self.assertIn("IP.BIN", self.journal.read_text())
        self.assertEqual(plan(self.root, reference=self.matcher, resolver=self.resolver)[0]["status"], "VALID")

    def test_modified_boot_file_held_for_review(self):
        (self.folder / "IP.BIN").write_bytes(b"x" * len(self.boot))
        row = plan(self.root, reference=self.matcher, resolver=self.resolver)[0]
        self.assertEqual(row["status"], "REVIEW")
        self.assertIn("SHA-256", row["reason"])

    def test_verified_boot_and_unknown_extra_held_for_review(self):
        (self.folder / "IP.BIN").write_bytes(self.boot)
        (self.folder / "notes.txt").write_text("unknown")
        row = plan(self.root, reference=self.matcher, resolver=self.resolver)[0]
        self.assertEqual(row["status"], "REVIEW")

    def test_symlink_boot_held_for_review(self):
        actual = Path(self.tmp.name) / "actual.bin"
        actual.write_bytes(self.boot)
        (self.folder / "IP.BIN").symlink_to(actual)
        row = plan(self.root, reference=self.matcher, resolver=self.resolver)[0]
        self.assertEqual(row["status"], "REVIEW")

    def test_folder_patch_but_wrong_hash_not_renamed(self):
        self.track.write_bytes(b"z" * 2048)
        row = plan(self.root, reference=self.matcher, resolver=self.resolver)[0]
        self.assertEqual(row["status"], "REVIEW")
        self.assertIn("parent folder", row["reason"])

    def test_reference_match_still_respects_target_collision(self):
        target = self.root / "gdi/Aero Dancing FSD (Japan) (DREAMPI)"
        target.mkdir()
        row = plan(self.root, reference=self.matcher, resolver=self.resolver)[0]
        self.assertEqual(row["status"], "REVIEW")
        self.assertIn("Destination folder exists", row["reason"])

    def test_tosec_and_variants(self):
        self.assertIn("(Japan)", canonical("Game (2000)(CRI)(JP)[!]"))
        self.assertEqual(canonical("Game (US)"), "Game (USA)")
        self.assertEqual(canonical("Game (EU)"), "Game (Europe)")
        self.assertEqual(reference_name({"title": "Aero Dancing iSD", "region": "Japan",
                         "modification": "network", "variant": "English menus and private-server patch"}),
                         "Aero Dancing iSD (Japan) (English) (DREAMPI)")
        self.assertEqual(reference_name({"title": "PBA Tour Bowling 2001", "region": "USA",
                         "modification": "network", "variant": "DC Now support"}),
                         "PBA Tour Bowling 2001 (USA) (DC Now)")


if __name__ == "__main__":
    unittest.main()
