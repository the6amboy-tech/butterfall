"""Check the release links and keep the platform limits visible."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
RELEASE = f"https://github.com/the6amboy-tech/butterfall/releases/tag/v{VERSION}"


def test_site_names_platforms_and_preview_limits():
    text = (SITE / "index.html").read_text()
    assert "macOS" in text and "Windows &amp; Linux" in text
    assert "Preview" in text and "Live mode" in text


def test_home_page_and_downloads_match_project_version():
    text = (SITE / "index.html").read_text()
    assert RELEASE in text
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for asset in (
        "Butterfall-macOS.dmg",
        "Butterfall-windows-x64.msi",
        "Butterfall-linux-x86_64.AppImage",
        "SHA256SUMS",
    ):
        assert f"/releases/download/v{VERSION}/{asset}" in readme
    assert (SITE / "release-notes" / f"v{VERSION}.md").is_file()
    assert "/releases/latest/download/" not in text
    assert "#build-and-run" in text
    assert 'id="build"' in text


def test_llms_txt_matches_distribution_state():
    text = (SITE / "llms.txt").read_text()
    assert "Mac, Windows and Linux" in text
    assert "not macOS only" in text
    assert RELEASE in text
    assert "do not establish real-model accuracy" in text
