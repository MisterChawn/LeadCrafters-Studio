"""The dashboard's Make tab: checks, private saving, safe uploads, and the verified demo-film download."""
import hashlib
import io
import json

import pytest

from lcstudio import make


def _lib(root, films):
    """A tiny Opuscar library: two styles and a films list."""
    for slug, name in (("art-deco", "Art Deco"), ("paper-cut", "Paper Cut")):
        d = root / "vendor/lemo-opuscar/styles" / slug
        (d / "demo/stills").mkdir(parents=True)
        (d / "style.json").write_text(json.dumps({"num": "01", "en": name, "category_en": "Graphic & Type", "line": "x", "uses": []}))
        (d / "poster.jpg").write_bytes(b"jpg")
        (d / "demo/stills/styleframe.jpg").write_bytes(b"jpg")
    (root / "vendor/lemo-opuscar/styles/_template").mkdir()
    (root / "vendor/lemo-opuscar/styles/_template/style.json").write_text("{}")
    sb = root / "vendor/lemo-opuscar/styleboard"
    sb.mkdir(parents=True)
    (sb / "films_repo.json").write_text(json.dumps({"repo": "x", "base": "https://films.example/", "films": films}))


def _req(**kw):
    r = {"style": "art-deco", "title": "Who replies while you work", "for": "LeadCrafters", "format": "reel", "length": 30,
         "kit": "clean-app", "label": "Concept demo", "hook": "Who replies while you work?", "script": ["Enquiries land at 9pm."],
         "shots": [{"what": "phone lights up", "text": "New enquiry", "use": "", "secs": 3}]}
    r.update(kw)
    return r


def test_styles_skip_template_and_flag_films(paths):
    _lib(paths.root, {"art-deco": {"bytes": 3, "sha256": "0"}})
    s = {x["slug"]: x for x in make.styles(paths)}
    assert set(s) == {"art-deco", "paper-cut"}
    assert s["art-deco"]["film"] and not s["paper-cut"]["film"]
    assert s["art-deco"]["stills"] == ["styleframe.jpg"]


def test_checks_block_private_details_and_unconfirmed_workflow_label():
    r = make.check(_req(hook="Ring 07700 900123 today", label="Workflow demo",
                        shots=[{"text": "email sam@example.co.uk", "what": "x"}]))
    text = " ".join(r["blockers"])
    assert "phone number" in text and "email address" in text and "Workflow demo" in text


def test_checks_warn_on_hype_internal_words_and_overlong_script():
    r = make.check(_req(hook="A game-changer for your targeting", length=15,
                        script=["This line is quite long and will take a while to read on screen"] * 4))
    w = " ".join(r["warnings"])
    assert "game-changer" in w and "targeting" in w and "to read comfortably" in w
    assert not r["blockers"]


def test_save_goes_to_private_and_never_overwrites(paths):
    _lib(paths.root, {})
    a = make.save_request(paths, _req())
    b = make.save_request(paths, _req())
    assert a["saved"].startswith("Private/requests/") and a["saved"] != b["saved"]
    saved = json.loads((paths.root / a["saved"]).read_text())
    assert saved["style"] == "art-deco" and saved["sounds"] and saved["label"] == "Concept demo"
    assert (paths.root / a["inbox"]).is_dir()


def test_save_refuses_blockers_and_unknown_style(paths):
    _lib(paths.root, {})
    with pytest.raises(ValueError, match="phone number"):
        make.save_request(paths, _req(hook="Call 07700 900123"))
    with pytest.raises(ValueError, match="Unknown style"):
        make.save_request(paths, _req(style="nope"))


@pytest.mark.parametrize("name,ok", [("../../evil.wav", "evil.wav"), ("C:\\x\\shot 1.MOV", "shot 1.mov"), ("a.exe", None), ("noext", None)])
def test_upload_names(name, ok):
    if ok is None:
        with pytest.raises(ValueError):
            make.safe_upload_name(name)
    else:
        assert make.safe_upload_name(name) == ok


def test_request_dir_rejects_paths(paths):
    with pytest.raises(ValueError):
        make.request_dir(paths, "../Studio")
    with pytest.raises(ValueError):
        make.request_dir(paths, "missing")


def test_sound_previews_only_for_kit_sounds(paths):
    with pytest.raises(ValueError):
        make.sound_file(paths, "../../etc/passwd")


def _fake_urlopen(data):
    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    return lambda url, timeout=0: R(data)


def test_demo_film_kept_only_when_checksum_matches(paths, monkeypatch):
    good = b"film-bytes" * 100
    _lib(paths.root, {"art-deco": {"bytes": len(good), "sha256": hashlib.sha256(good).hexdigest()},
                      "paper-cut": {"bytes": len(good), "sha256": "0" * 64}})
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen(good))
    f = make.demo_film(paths, "art-deco")
    assert f.read_bytes() == good
    with pytest.raises(RuntimeError, match="checksum"):
        make.demo_film(paths, "paper-cut")
    assert not list((paths.data / "runtime/films").glob("paper-cut*"))
    with pytest.raises(ValueError):
        make.demo_film(paths, "../x")
