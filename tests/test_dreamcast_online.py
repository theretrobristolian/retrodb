"""Regression fixtures for historical Dreamcast networking hints."""
import unittest

from retrodb.dreamcast_online import classify, matches_filter, display_name, patch_tags, indicators


class DreamcastOnlineTests(unittest.TestCase):
    def test_release_and_filter(self):
        cases = [
            ("Quake III Arena (USA) (v1.001).gdi", "", "multiplayer", "Modem / BBA"),
            ("Quake III Arena (Europe) (v1.001).chd", "", "multiplayer", "Modem / BBA"),
            ("Power Stone 2 (Japan).gdi", "", "multiplayer", "Modem"),
            ("Power Stone 2 (USA).gdi", "", "na", ""),
            ("Daytona USA 2001 (Europe).chd", "", "features", "Modem"),
            ("Daytona USA (USA).gdi", "", "multiplayer", "Modem"),
            ("Sonic Adventure 2 (USA).gdi", "", "features", "Modem"),
            ("101 Dalmatians - Puppies to the Rescue (USA).gdi", "", "na", ""),
            ("Speed Devils (USA).gdi", "", "na", ""),
            ("Speed Devils - Online Racing (USA).gdi", "", "multiplayer", "Modem"),
            ("Phantasy Star Online Ver. 2 (Europe) (v1.002).chd", "", "multiplayer", "Modem / BBA"),
            ("Shenmue (USA) (Disc 1).gdi", "", "na", ""),
            ("Shenmue (USA) (Disc 4).gdi", "", "features", "Modem"),
            ("Quake III Arena.gdi", "", "review", ""),
            ("Power Stone 2 (World).chd", "", "review", ""),
            ("Unclear edition (USA).gdi", "Power Stone 2", "review", ""),
            ("Street Fighter Zero 3 (Japan).gdi", "", "na", ""),
            ("Street Fighter Zero 3 (For Matching Service) (Japan).gdi", "", "multiplayer", "Modem"),
        ]
        for filename, title, kind, connection in cases:
            with self.subTest(filename=filename):
                result = classify(filename, title)
                self.assertEqual((result.kind, result.connection), (kind, connection))
                self.assertEqual(matches_filter(result, "candidate"), kind in ("multiplayer", "features"))
                self.assertEqual(matches_filter(result, "bba"), "BBA" in connection)
                self.assertEqual(matches_filter(result, "modem"), "Modem" in connection)
                self.assertTrue(matches_filter(result, kind))
                self.assertTrue(matches_filter(result, "all"))
                self.assertEqual(result.label == "N/A", kind == "na")


    def test_display_names_and_patch_labels(self):
        self.assertEqual(display_name("4X4 EVO (USA).gdi", "4X4 EVO (USA)"), "4x4 Evolution")
        self.assertEqual(display_name("4x4 Evolution (USA).chd"), "4x4 Evolution")
        self.assertEqual(display_name("Daytona USA (USA).chd", "Daytona USA (USA)"), "Daytona USA")
        self.assertEqual(display_name("ChuChu Rocket! (Japan).gdi", "ChuChu Rocket"), "ChuChu Rocket!")
        self.assertEqual(display_name("Sonic Adventure (Disc 1) (USA) (Rev A).gdi", "Sonic Adventure"),
                         "Sonic Adventure (Disc 1) (Rev A)")
        self.assertEqual(display_name("Sega Tetris (Japan) [DCNet Patch].chd", "Sega Tetris"), "Sega Tetris (DCNet)")
        self.assertEqual(display_name("Sega Tetris (Japan) (Patched for DreamPi).chd", "Sega Tetris"), "Sega Tetris (DreamPi)")
        self.assertEqual(display_name("Sega Tetris (Japan) (DCNET).gdi", "Sega Tetris (DCNET)"), "Sega Tetris (DCNet)")
        self.assertEqual(display_name("Sonic Adventure (USA) (Hack).chd", "Sonic Adventure"), "Sonic Adventure (Hack)")
        self.assertEqual(patch_tags("Sega Tetris (Japan) (Patched).gdi"), ())
        self.assertEqual(patch_tags("DCNET unrelated title.gdi"), ())

    def test_passport_friendly_display_and_disc_identity(self):
        filename = "Shenmue (USA) (Disc 4 of 4)[Passport v1.004].gdi"
        self.assertEqual(display_name(filename), "Shenmue Passport (Disc 4 of 4)")
        self.assertEqual(display_name(filename, "Shenmue"), "Shenmue Passport (Disc 4 of 4)")
        self.assertEqual(display_name("Shenmue (USA) (Disc 4).chd"), "Shenmue Passport (Disc 4)")
        self.assertEqual(display_name("Shenmue Passport (USA).gdi"), "Shenmue Passport")
        self.assertEqual(display_name("Shenmue (USA) (Disc 1 of 4).gdi"), "Shenmue (Disc 1 of 4)")
        self.assertEqual(classify(filename).kind, "features")
        self.assertEqual(classify("Shenmue (USA) (Disc 1 of 4).gdi").kind, "na")

    def test_patch_branding_does_not_change_internal_tags(self):
        filename = "Sega Tetris (Japan) (English) (DREAMPI).gdi"
        self.assertEqual(display_name(filename), "Sega Tetris (English) (DreamPi)")
        self.assertEqual(patch_tags(filename), ("DREAMPI",))
        self.assertEqual(display_name("Game (USA) [Flycast Patch].gdi"), "Game (Flycast)")
        ref = {"title": "Sega Tetris", "variant": "English menus and private-server patch",
               "modification": "network", "region": "Japan"}
        self.assertEqual(display_name(filename, reference=ref), "Sega Tetris (English) (DreamPi)")

    def test_service_requirements_are_separate(self):
        original = classify("Daytona USA 2001 (Japan).gdi")
        self.assertEqual(original.dreampi, "Patch-required")
        self.assertTrue(matches_filter(original, "patch-required"))
        self.assertFalse(matches_filter(original, "patched"))
        usa = classify("Daytona USA (USA).chd")
        self.assertEqual(usa.dreampi, "Setup")
        self.assertTrue(matches_filter(usa, "dcnet"))
        pal = classify("Daytona USA (Europe).chd")
        self.assertFalse(matches_filter(pal, "dcnet"))
        patched = classify("Daytona USA 2001 (Japan) [DCNet Patch].gdi")
        self.assertEqual(patched.kind, "multiplayer")
        self.assertEqual(patched.patches, ("DCNET",))
        self.assertEqual(patched.dreampi, "Patch-required")
        self.assertTrue(matches_filter(patched, "patched"))
        self.assertEqual(classify("Sega Tetris (Japan).gdi").dreampi, "Patch-optional")
        self.assertEqual(classify("4x4 Evolution (USA).chd").dcnet, "Listed")
        self.assertIn("region check", classify("ChuChu Rocket! (USA).gdi").dcnet)
        self.assertEqual(classify("Phantasy Star Online Ver. 2 (Europe).gdi").dcnet, "External · region check")
        self.assertFalse(matches_filter(classify("Power Stone 2 (USA).gdi"), "dcnet"))
    def test_online_indicators_use_separate_evidence(self):
        def states(filename):
            return tuple(x.state for x in indicators(classify(filename)))

        # US 4x4: modem, documented DreamPi/DCNet, no disc patch listed.
        self.assertEqual(states("4x4 Evolution (USA).gdi"), ("red", "green", "red", "green", "green"))
        # DreamPi patch label is not verification of the patched disc.
        self.assertEqual(states("Daytona USA 2001 (Japan).gdi"), ("red", "green", "amber", "amber", "amber"))
        self.assertEqual(states("Daytona USA 2001 (Japan) (DREAMPI).gdi"), ("red", "green", "amber", "amber", "amber"))
        self.assertEqual(states("Daytona USA 2001 (Japan) (DCNET).gdi"), ("red", "green", "amber", "amber", "amber"))
        self.assertEqual(states("Quake III Arena (USA).chd")[:4], ("green", "green", "red", "green"))
        self.assertEqual(states("Gundam Battle Online (Japan).gdi")[3], "red")
        self.assertEqual(states("Power Stone 2 (Japan).gdi")[3], "amber")
        self.assertEqual(states("Power Stone 2 (USA).gdi"), ("na",)*5)
        self.assertEqual(states("Quake III Arena.gdi"), ("amber",)*5)
        self.assertEqual(states("Bomberman Online (USA).gdi"), ("green", "green", "red", "green", "green"))
        self.assertEqual(states("Outtrigger (Japan).gdi")[-1], "green")
        self.assertEqual(states("Sonic Adventure (USA).gdi")[3], "amber")
        self.assertEqual(states("Sega Tetris (Japan).gdi")[2:4], ("amber", "green"))

    def test_verified_reference_precedes_filename(self):
        ref = {"archive": "daytona_jp_patched_gdi.zip", "title": "Daytona USA 2001",
               "region": "Japan", "method": "CHD_VERIFIED", "variant": "Japanese private-server patch",
               "modification": "network"}
        result = classify("wrong name.chd", "", ref)
        self.assertEqual(result.kind, "multiplayer")
        self.assertEqual(indicators(result)[2].state, "green")
        self.assertEqual(indicators(result)[3].state, "green")
        self.assertTrue(matches_filter(result, "patch-verified"))
        self.assertTrue(matches_filter(result, "reference-verified"))
        self.assertEqual(display_name("wrong name.chd", reference=ref), "Daytona USA 2001 (DreamPi)")
        translation = dict(ref, title="Culdcept II", modification="translation", variant="English translation")
        result = classify("wrong (DREAMPI).cdi", "", translation)
        self.assertNotIn("DREAMPI", result.patches)
        self.assertFalse(matches_filter(result, "patch-verified"))
        self.assertEqual(indicators(result)[2].state, "red")

    def test_download_reference_not_generic_mod_or_boot_disc(self):
        self.assertTrue(matches_filter(classify("Rune Jade (Japan).chd"), "patch-available"))
        self.assertTrue(matches_filter(classify("PBA Tour Bowling 2001 (USA).gdi"), "patch-available"))
        for filename in ("Quake III Arena (USA).gdi", "Phantasy Star Online (USA).gdi", "Culdcept II (Japan).gdi"):
            self.assertFalse(matches_filter(classify(filename), "patch-available"))
        self.assertTrue(matches_filter(classify("Aero Dancing i (Japan).gdi"), "patch-required"))
        self.assertFalse(matches_filter(classify("Aero Dancing i (Japan).gdi"), "patch-available"))
        self.assertTrue(matches_filter(classify("Sega Tetris (Japan) (DREAMPI).chd"), "dreampi-patched"))
        self.assertFalse(matches_filter(classify("Sega Tetris (Japan) (DCNET).chd"), "dreampi-patched"))
        self.assertTrue(matches_filter(classify("4x4 Evo (USA).gdi"), "dreampi-ready"))
        self.assertFalse(matches_filter(classify("Rune Jade (Japan).gdi"), "dreampi-ready"))
        self.assertFalse(matches_filter(classify("Rune Jade (Japan) (DREAMPI).gdi"), "dreampi-ready"))
        self.assertFalse(matches_filter(classify("Gundam Battle Online (Japan).gdi"), "dreampi"))


if __name__ == "__main__":
    unittest.main()
