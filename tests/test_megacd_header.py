"""Regression coverage for optional Mega CD header read failures."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
import report_megacd_audit as audit


class MegaCDHeaderTests(unittest.TestCase):
    def make_disc(self, root, name, header):
        folder = root / name
        folder.mkdir()
        binfile = folder / (name + ".bin")
        data = bytearray(2048)
        data[:len(header)] = header
        binfile.write_bytes(data)
        cue = folder / (name + ".cue")
        cue.write_text(f'FILE "{binfile.name}" BINARY\n TRACK 01 MODE1/2048\n INDEX 01 00:00:00\n')
        return cue, binfile

    def test_none_and_short_reads_continue_inventory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _, first = self.make_disc(root, "A", b"SEGADISCSYSTEM")
            _, second = self.make_disc(root, "B", b"SEGADISCSYSTEM")
            header = bytearray(512)
            header[:len(b"SEGADISCSYSTEM")] = b"SEGADISCSYSTEM"
            header[0x180:0x18e] = b"TEST-123456789"
            self.make_disc(root, "C", header)
            original_open = Path.open

            def open_file(path, *args, **kwargs):
                if path in (first, second):
                    handle = Mock()
                    handle.read.return_value = None if path == first else b"SEGADISCSYSTEM"
                    context = Mock()
                    context.__enter__ = Mock(return_value=handle)
                    context.__exit__ = Mock(return_value=False)
                    return context
                return original_open(path, *args, **kwargs)

            with patch.object(Path, "open", open_file), patch.object(audit, "ra_hash", return_value="a"*32) as hasher:
                rows = audit.reconcile(list(audit.inventory(root, Path("RAHasher"), {})), {})
            self.assertEqual(len(rows), 3)
            self.assertEqual(hasher.call_count, 3)
            for row in rows[:2]:
                self.assertEqual(row["status"], "VALID")
                self.assertEqual(row["ra_status"], "UNMATCHED")
                self.assertEqual(row["serial"], "")
                self.assertIn("Disc header read incomplete", row["reason"])
            self.assertEqual(rows[2]["serial"], "TEST-123456789")

    def test_unrecognised_full_header_is_not_read_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            cue, _ = self.make_disc(Path(temp), "Disc", b"unrecognised")
            _, blocks = audit.parse(cue)
            self.assertEqual(audit.serial(blocks), "")


if __name__ == "__main__":
    unittest.main()
