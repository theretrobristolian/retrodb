"""Regression fixtures for historical Dreamcast networking hints."""
import unittest

from retrodb.dreamcast_online import classify, matches_filter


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


if __name__ == "__main__":
    unittest.main()
