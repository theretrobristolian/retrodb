"""Reference artwork eligibility and isolated bounded cache tests."""
from pathlib import Path
import tempfile
import json
import unittest
from unittest.mock import Mock

import httpx
from retrodb.providers import dreamcast_art as art

PNG = b"\x89PNG\r\n\x1a\nsynthetic"
JPG = b"\xff\xd8\xffsynthetic\xff\xd9"


class DreamcastArtTests(unittest.TestCase):
    def reference(self, **override):
        return dict({"title": "Aero Dancing FSD", "region": "Japan",
                     "method": "GDI_TRACKS", "modification": "network"}, **override)

    def test_exact_reference_selects_correct_fan_disc(self):
        result = art.for_reference(self.reference())
        self.assertEqual(result.key, "aero-fsd")
        self.assertIn("Todoroki%20Tsubasa", result.url)
        self.assertEqual(result.metadata["Developer"], "CRI Middleware")
        self.assertEqual(result.metadata["Released"], "16 November 2000")
        self.assertEqual(result.cover_caption, "Original Japanese release artwork")

    def test_unverified_wrong_region_and_utilities_do_not_inherit(self):
        for ref in (None, self.reference(method="filename"), self.reference(region="USA"),
                    self.reference(title="Aero Dancing F"), self.reference(modification="utility")):
            self.assertIsNone(art.for_reference(ref))

    def test_all_game_reference_titles_have_curated_art(self):
        register = json.loads((Path(__file__).resolve().parents[1] /
                               "docs/dreamcast-live-reference.json").read_text())
        titles = {a["title"] for a in register["archives"]
                  if a.get("modification") in ("network", "translation", "mod")}
        self.assertEqual(titles, {entry.title for entry in art.ART})

    def test_community_image_is_not_retail_cover(self):
        result = art.for_reference(self.reference(title="PBA Tour Bowling 2001", region="USA"))
        self.assertEqual(result.cover_source, "Dreamcast Live")
        self.assertIn("not retail", result.cover_caption)
        self.assertEqual(result.metadata["Released"], "Cancelled")

    def test_cache_reuses_valid_image_and_rejects_unknown_key(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            requests = []
            def handler(req):
                requests.append(str(req.url))
                return httpx.Response(200, content=PNG)
            with httpx.Client(transport=httpx.MockTransport(handler)) as client:
                path = art.cached_cover("aero-fsd", folder, client)
                self.assertEqual(path.read_bytes(), PNG)
                self.assertEqual(art.cached_cover("aero-fsd", folder, client), path)
                self.assertIsNone(art.cached_cover("../untrusted", folder, client))
                self.assertEqual(requests, [art.BY_KEY["aero-fsd"].url])

    def test_community_jpeg_and_bad_data_negative_cache(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            handler = Mock(side_effect=[httpx.Response(200, content=JPG),
                                        httpx.Response(200, content=b"<html>oops</html>")])
            with httpx.Client(transport=httpx.MockTransport(handler)) as client:
                path = art.cached_cover("dee-dee-planet", folder, client)
                self.assertEqual(path.suffix, ".jpg")
                self.assertEqual(path.read_bytes(), JPG)
                self.assertIsNone(art.cached_cover("aero-fsd", folder, client))
                self.assertIsNone(art.cached_cover("aero-fsd", folder, client))
                self.assertEqual(handler.call_count, 2)


if __name__ == "__main__":
    unittest.main()
