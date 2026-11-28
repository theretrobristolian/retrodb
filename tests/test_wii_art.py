from retrodb.providers import wii_art
import httpx
import pytest

def test_region_preferences():
    assert wii_art.locales("SFWE69") == ["US", "EN"]
    assert wii_art.locales("RMGP01") == ["EN", "US"]
    assert wii_art.locales("RMGJ01")[0] == "JA"
    with pytest.raises(ValueError):
        wii_art.locales("../bad")

def test_fetch_and_reuse(tmp_path, monkeypatch):
    monkeypatch.setattr(wii_art, "CACHE", tmp_path)
    requests = []
    png = wii_art.PNG + b"x" * 32
    def respond(request):
        requests.append(str(request.url))
        return httpx.Response(200, content=png)
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assert wii_art.fetch(client, "SFWE69") == "downloaded"
        assert wii_art.fetch(client, "SFWE69") == "cached"
    assert requests == [wii_art.BASE + "/US/SFWE69.png"]
    assert (tmp_path / "SFWE69.png").read_bytes() == png

def test_missing_cover_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(wii_art, "CACHE", tmp_path)
    requests = []
    def respond(request):
        requests.append(str(request.url))
        return httpx.Response(404)
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assert wii_art.fetch(client, "SFWE69") == "unavailable"
        assert wii_art.fetch(client, "SFWE69") == "unavailable"
    assert len(requests) == 2
