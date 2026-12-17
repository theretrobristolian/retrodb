"""Synthetic fixtures only; no commercial disc data required."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile

spec = importlib.util.spec_from_file_location(
    "reference", Path(__file__).resolve().parents[1] / "server/dreamcast_patch_reference.py")
ref = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ref)


class ReferenceTests(unittest.TestCase):
    def test_gdi_layout_independent_of_names(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            records = []
            for name in ("disc", "renamed"):
                archive = root / (name + ".zip")
                with zipfile.ZipFile(archive, "w") as z:
                    z.writestr(f"folder/{name}.gdi", f'1\n1 0 4 2048 "{name}.bin" 0\n')
                    z.writestr(f"folder/{name}.bin", b"x" * 2048)
                record = ref.inspect_archive(archive, None, root)
                records.append(record)
                self.assertEqual(record["archive_hashes"]["sha256"], hashlib.sha256(archive.read_bytes()).hexdigest())
                self.assertEqual(record["images"][0]["tracks"][0]["sha256"], hashlib.sha256(b"x"*2048).hexdigest())
            self.assertEqual(records[0]["images"][0]["layout_sha256"], records[1]["images"][0]["layout_sha256"])
            self.assertEqual(len(list(root.iterdir())), 2)

    def test_known_cdi_is_not_gdi(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "aero-isd-english-cdi.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("image.cdi", b"fake synthetic bytes")
            entry = ref.inspect_archive(path, None, Path(td))
            self.assertEqual(entry["modification"], "network")
            self.assertEqual(entry["images"][0]["format"], "cdi")
            self.assertIn("source filename matched only", entry["provenance"])

    def test_unsafe_and_missing_track_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            archive = root / "bad.zip"
            for name, content in [
                ("../escape", b"bad"),
                ("missing.gdi", b"1\n1 0 4 2048 absent.bin 0\n"),
            ]:
                with zipfile.ZipFile(archive, "w") as z:
                    z.writestr(name, content)
                with self.assertRaises(ValueError):
                    ref.inspect_archive(archive, None, root)
            self.assertEqual(len(list(root.iterdir())), 1)


if __name__ == "__main__":
    unittest.main()
