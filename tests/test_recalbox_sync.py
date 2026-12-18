import json
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

from retrodb.recalbox_sync import plan, local_title, apply, digest, relative, catalogue


class RecalboxTests(unittest.TestCase):
    def test_root_catalogue_runs_as_service_user(self):
        env_file = Path("/etc/retrodb/retrodb.env")
        titles = {"gdi/Game.gdi": "Game"}
        response = subprocess.CompletedProcess([], 0, json.dumps(titles))
        with patch("retrodb.recalbox_sync.os.geteuid", return_value=0), \
             patch("retrodb.recalbox_sync.subprocess.run", return_value=response) as run, \
             patch("retrodb.recalbox_sync._catalogue") as direct:
            self.assertEqual(catalogue("dreamcast", env_file), titles)
            self.assertEqual(run.call_args.args[0], [
                "/usr/sbin/runuser", "-u", "retrodb", "--", "/usr/bin/env",
                f"PYTHONPATH={Path(__file__).resolve().parents[1] / 'backend'}", sys.executable,
                "-m", "retrodb.recalbox_sync", "catalogue",
                "--system", "dreamcast", "--env-file", str(env_file)])
            direct.assert_not_called()

    def test_root_catalogue_failure_stops_sync(self):
        response = subprocess.CompletedProcess([], 1, "")
        with patch("retrodb.recalbox_sync.os.geteuid", return_value=0), \
             patch("retrodb.recalbox_sync.subprocess.run", return_value=response):
            with self.assertRaisesRegex(ValueError, "Catalogue read failed"):
                catalogue("ps2")

    def test_nonroot_catalogue_reads_directly(self):
        with patch("retrodb.recalbox_sync.os.geteuid", return_value=1001), \
             patch("retrodb.recalbox_sync._catalogue", return_value={"Game.iso": "Game"}) as direct:
            self.assertEqual(catalogue("ps2"), {"Game.iso": "Game"})
            direct.assert_called_once_with("ps2", Path("/etc/retrodb/retrodb.env"))

    def test_dreamcast_cleanup_and_idempotence(self):
        source = b"""<gameList>
<game><path>gdi/Illbleed (USA)/Illbleed (USA).gdi</path><name>Marvel vs. Capcom 2</name><image>wrong.png</image><id>23</id><favorite>true</favorite><md5>bad</md5></game>
<game><path>gdi/Illbleed (USA)/track03.bin</path><name>Crazy Taxi</name></game>
<game><path>gdi/Crazy Taxi (USA)/Crazy Taxi (USA).gdi</path><name>Crazy Taxi</name><box>good.png</box><md5>descriptor</md5></game>
</gameList>"""
        titles = {"gdi/Illbleed (USA)/Illbleed (USA).gdi": "Illbleed",
                  "gdi/Crazy Taxi (USA)/Crazy Taxi (USA).gdi": "Crazy Taxi",
                  "chd/New (USA).chd": "New"}
        output, counts, review = plan(Path("/"), "dreamcast", source, titles, lambda _: True)
        games = ET.fromstring(output).findall("game")
        self.assertEqual(len(games), 3)
        self.assertEqual(counts["excluded_tracks"], 1)
        self.assertEqual(counts["metadata_reset"], 1)
        self.assertEqual(games[0].findtext("favorite"), "true")
        self.assertIsNone(games[0].find("image"))
        self.assertEqual(games[1].findtext("box"), "good.png")
        self.assertIsNone(games[1].find("md5"))
        self.assertEqual(plan(Path("/"), "dreamcast", output, titles, lambda _: True)[0], output)

    def test_revision_label_preserves_matching_game_art_only(self):
        source = b"""<gameList>
<game><path>gdi/Mortal Kombat Gold (USA) (Rev 1).gdi</path><name>Mortal Kombat Gold</name><image>mk.png</image><md5>descriptor</md5></game>
<game><path>gdi/NFL Blitz 2000 (USA) (Rev 1).gdi</path><name>NFL Blitz 2001</name><image>wrong.png</image></game>
<game><path>gdi/Fur Fighters (USA) (Rev B).gdi</path><name>Fur Fighters</name><box>fur.png</box></game>
</gameList>"""
        titles = {
            "gdi/Mortal Kombat Gold (USA) (Rev 1).gdi": "Mortal Kombat Gold (Rev 1)",
            "gdi/NFL Blitz 2000 (USA) (Rev 1).gdi": "NFL Blitz 2000 (Rev 1)",
            "gdi/Fur Fighters (USA) (Rev B).gdi": "Fur Fighters (Rev B)",
        }
        output, counts, _ = plan(Path("/"), "dreamcast", source, titles, lambda _: True)
        games = ET.fromstring(output).findall("game")
        self.assertEqual(counts["metadata_reset"], 1)
        self.assertEqual(games[0].findtext("name"), "Mortal Kombat Gold (Rev 1)")
        self.assertEqual(games[0].findtext("image"), "mk.png")
        self.assertIsNone(games[0].find("md5"))
        self.assertIsNone(games[1].find("image"))
        self.assertEqual(games[2].findtext("box"), "fur.png")

    def test_ps2_preserves_folder_and_unindexed_and_clears_wrong_art(self):
        source = b"""<gameList><folder><name>dvd</name><path>dvd</path></folder>
<game><path>dvd/SCUS_974.81.God of War II.iso</path><name>God of War</name><image>wrong.png</image></game>
<game><path>cd/SLES_535.99.The Ultimate Music Quiz.iso</path><name>SLES_535.99.The Ultimate Music Quiz</name></game>
<game><path>dvd/Missing.iso</path><name>Missing</name></game></gameList>"""
        output, counts, review = plan(Path("/"), "ps2", source, {"dvd/SCUS_974.81.God of War II.iso": "God of War II"}, lambda p: "Missing" not in p)
        tree = ET.fromstring(output)
        self.assertEqual(tree.findtext("folder/path"), "dvd")
        self.assertEqual(counts["unindexed"], 1)
        self.assertEqual(counts["metadata_reset"], 1)
        self.assertEqual(tree.findall("game")[1].findtext("name"), "The Ultimate Music Quiz")
        self.assertTrue(any("Missing" in x for x in review))
        self.assertEqual(local_title("Simpsons, The - Hit & Run (USA).iso", "ps2"), "The Simpsons - Hit & Run")

    def test_unsafe_path_rejected(self):
        for path in ("../game.iso", "/tmp/game.iso", "a/../game.iso", "a\\game.iso"):
            with self.assertRaises(ValueError):
                relative(path)

    def test_case_variant_not_added(self):
        source = b"<gameList><game><path>dvd/GAME.iso</path><name>Game</name></game></gameList>"
        output, counts, review = plan(Path("/"), "ps2", source, {"dvd/Game.iso": "Game"}, lambda _: True)
        self.assertEqual(counts["games"], 1)
        self.assertTrue(any("Case-variant" in x for x in review))

    def test_verified_case_duplicates_merge_canonical_and_user_fields(self):
        source = b"""<gameList>
<game><path>./cd/GAME.iso</path><name>Game</name><favorite>true</favorite><playcount>1</playcount><image>cover.png</image></game>
<game><path>./cd/Game.iso</path><name>Game</name><playcount>4</playcount></game>
</gameList>"""
        titles = {"cd/Game.iso": "Game"}
        data, counts, review = plan(Path("/"), "ps2", source, titles, lambda _: True, lambda a,b: True)
        games = ET.fromstring(data).findall("game")
        self.assertEqual(counts["case_duplicates_removed"], 1)
        self.assertEqual(counts["games"], 1)
        self.assertNotIn("unindexed", counts)
        self.assertEqual(games[0].findtext("path"), "./cd/Game.iso")
        self.assertEqual(games[0].findtext("favorite"), "true")
        self.assertEqual(games[0].findtext("playcount"), "4")
        self.assertEqual(games[0].findtext("image"), "cover.png")
        self.assertTrue(any("Conflicting playcount" in x for x in review))
        self.assertEqual(plan(Path("/"), "ps2", data, titles, lambda _: True)[0], data)

    def test_verified_single_case_alias_corrects_path(self):
        source = b"<gameList><game><path>./cd/GAME.iso</path><name>Game</name></game></gameList>"
        data, counts, _ = plan(Path("/"), "ps2", source, {"cd/Game.iso": "Game"}, lambda _: True, lambda a,b: True)
        self.assertEqual(counts["case_paths_corrected"], 1)
        self.assertEqual(ET.fromstring(data).findtext("game/path"), "./cd/Game.iso")

    def test_distinct_case_paths_not_collapsed(self):
        source = b"""<gameList><game><path>cd/GAME.iso</path><name>Game</name></game>
<game><path>cd/Game.iso</path><name>Game</name></game></gameList>"""
        for titles in ({"cd/Game.iso": "Game"}, {"cd/Game.iso": "Game", "cd/GAME.iso": "Game"}):
            data, counts, _ = plan(Path("/"), "ps2", source, titles, lambda _: True, lambda a,b: False)
            self.assertEqual(counts["games"], 2)
            self.assertNotIn("case_duplicates_removed", counts)

    def test_wrong_alias_art_not_copied(self):
        source = b"""<gameList><game><path>cd/GAME.iso</path><name>Other Game</name><image>wrong.png</image></game>
<game><path>cd/Game.iso</path><name>Game</name></game></gameList>"""
        data, _, _ = plan(Path("/"), "ps2", source, {"cd/Game.iso": "Game"}, lambda _: True, lambda a,b: True)
        self.assertIsNone(ET.fromstring(data).find("game/image"))

    def test_apply_refuses_changed_live_list_and_preserves_user_data(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "plan"
            folder.mkdir()
            (root / "Game.iso").touch()
            old = b"<gameList/>"
            xml = root / "gamelist.xml"
            xml.write_bytes(old)
            userdata = root / "gamelist-userdata.ini"
            userdata.write_text("Game.iso:playcount=1")
            titles = {"Game.iso": "Game"}
            output, _, _ = plan(root, "ps2", old, titles)
            (folder / "proposed.xml").write_bytes(output)
            (folder / "plan.json").write_text(json.dumps({"system":"ps2","before":digest(old),"after":digest(output),"existed":True}))
            with patch("retrodb.recalbox_sync.system_root", return_value=root), patch("retrodb.recalbox_sync.catalogue", return_value=titles):
                xml.write_bytes(b"<gameList>changed</gameList>")
                with self.assertRaises(ValueError):
                    apply(root, "ps2", folder)
                xml.write_bytes(old)
                apply(root, "ps2", folder)
                self.assertEqual(xml.read_bytes(), output)
                self.assertEqual((folder / "original.xml").read_bytes(), old)
                self.assertEqual(userdata.read_text(), "Game.iso:playcount=1")
