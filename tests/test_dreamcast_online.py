"""Regression fixtures for historical Dreamcast networking hints."""
import unittest

from retrodb.dreamcast_online import classify, matches_filter, display_name, patch_tags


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
        self.assertEqual(display_name("Sega Tetris (Japan) [DCNet Patch].chd", "Sega Tetris"), "Sega Tetris (DCNET)")
        self.assertEqual(display_name("Sega Tetris (Japan) (Patched for DreamPi).chd", "Sega Tetris"), "Sega Tetris (DREAMPI)")
        self.assertEqual(display_name("Sega Tetris (Japan) (DCNET).gdi", "Sega Tetris (DCNET)"), "Sega Tetris (DCNET)")
        self.assertEqual(display_name("Sonic Adventure (USA) (Hack).chd", "Sonic Adventure"), "Sonic Adventure (Hack)")
        self.assertEqual(patch_tags("Sega Tetris (Japan) (Patched).gdi"), ())
        self.assertEqual(patch_tags("DCNET unrelated title.gdi"), ())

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

if __name__ == "__main__":
    unittest.main()
