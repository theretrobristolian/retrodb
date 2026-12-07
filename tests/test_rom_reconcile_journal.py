import json
from pathlib import Path
from types import SimpleNamespace

from retrodb.rom_reconcile import journal_moves

MD5 = "a" * 32

def fixture(tmp_path):
    root = Path("roms/nintendo/gameboy")
    folder = tmp_path / root / "A"
    folder.mkdir(parents=True)
    target = "A/GAME.gb"
    source = "A/Game.gb"
    (tmp_path / root / target).write_bytes(b"test")
    journal = tmp_path / "journal.json"
    journal.write_text(json.dumps([dict(source=source, target=target, md5=MD5, state="done")]))
    incoming = {(root / target).as_posix(): {"ra_md5": MD5}}
    stats = {target: (tmp_path / root / target).stat()}
    old = SimpleNamespace(ra_hash=MD5, size_bytes=4)
    by_path = {(root / source).as_posix(): old}
    return journal, root, incoming, stats, by_path, tmp_path

def test_case_only_rename(tmp_path):
    args = fixture(tmp_path)
    moves, conflicts = journal_moves(*args)
    assert not conflicts
    assert moves == [("roms/nintendo/gameboy/A/Game.gb", "roms/nintendo/gameboy/A/GAME.gb")]

def test_duplicate_hash_does_not_block_explicit_move(tmp_path):
    args = fixture(tmp_path)
    args[4]["roms/nintendo/gameboy/A/Other.gb"] = SimpleNamespace(ra_hash=MD5, size_bytes=4)
    assert len(journal_moves(*args)[0]) == 1

def test_destination_conflict(tmp_path):
    args = fixture(tmp_path)
    args[4]["roms/nintendo/gameboy/A/GAME.gb"] = SimpleNamespace(ra_hash=MD5, size_bytes=4)
    moves, conflicts = journal_moves(*args)
    assert not moves and conflicts

def test_replay(tmp_path):
    args = fixture(tmp_path)
    args[4]["roms/nintendo/gameboy/A/GAME.gb"] = args[4].pop("roms/nintendo/gameboy/A/Game.gb")
    assert journal_moves(*args) == ([], [])

def test_changed_hash(tmp_path):
    args = fixture(tmp_path)
    args[2]["roms/nintendo/gameboy/A/GAME.gb"]["ra_md5"] = "b" * 32
    moves, conflicts = journal_moves(*args)
    assert not moves and conflicts

def test_incomplete_operation(tmp_path):
    args = fixture(tmp_path)
    data = json.loads(args[0].read_text())
    data[0]["state"] = "temporary"
    args[0].write_text(json.dumps(data))
    moves, conflicts = journal_moves(*args)
    assert not moves and conflicts
