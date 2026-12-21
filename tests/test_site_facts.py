"""The site must describe this source distribution without inventing releases."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs"


def test_site_names_platforms_and_preview_limits():
    text = (SITE / "index.html").read_text()
    assert "macOS" in text and "Windows &amp; Linux" in text
    assert "Preview" in text and "Live mode" in text


def test_home_page_does_not_offer_nonexistent_installers():
    text = (SITE / "index.html").read_text()
    assert "prebuilt installers have not been published" in text
    assert "/releases/latest/download/" not in text
    assert "#build-and-run" in text
    assert 'id="build"' in text


def test_llms_txt_matches_distribution_state():
    text = (SITE / "llms.txt").read_text()
    assert "Mac, Windows and Linux" in text
    assert "not macOS only" in text
    assert "prebuilt Butterfall installers have not been published" in text
    assert "do not establish real-model accuracy" in text
