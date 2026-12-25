import json
from pathlib import Path


def test_extension_manifest():
    root = Path(__file__).resolve().parents[2]
    manifest = json.loads((root / "extension/build/manifest.json").read_text())
    assert manifest["manifest_version"] == 3
    assert manifest["background"]["service_worker"] == "background.js"
    assert manifest["action"]["default_popup"] == "popup/popup.html"
    for name in ("icon16.png", "icon32.png", "icon48.png", "icon128.png"):
        assert (root / "extension/build/icons" / name).is_file()


def test_extension_files():
    root = Path(__file__).resolve().parents[2]
    required = [
        "extension/build/background.js",
        "extension/build/offscreen/offscreen.html",
        "extension/build/offscreen/offscreen.js",
        "extension/build/popup/popup.html",
        "extension/build/popup/popup.js",
    ]
    assert all((root / path).is_file() for path in required)
