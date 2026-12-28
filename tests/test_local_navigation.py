import pytest

from butterfly import instant, sky


@pytest.mark.parametrize(
    "phrase,mac,pc",
    [
        ("Switch to the third tab", "3", "3"),
        ("Go to the last browser tab", "9", "9"),
        ("Jump to tab eight", "8", "8"),
        ("Focus the URL bar", "l", "l"),
        ("Reset page zoom", "0", "0"),
        ("Scroll all the way to the bottom of this page", "down", "end"),
        ("Jump to the top", "up", "home"),
    ],
)
def test_local_navigation(phrase, mac, pc):
    assert instant.match(phrase, platform="macos", app="Safari").keys == ("cmd", mac)
    assert instant.match(phrase, platform="windows", app="msedge.exe").keys == ("control", pc)
    assert sky.preview_shortcut(phrase).keys == ("control", pc)
    for app in ("Terminal", "TextEdit", None):
        assert instant.match(phrase, platform="macos", app=app) is None


@pytest.mark.parametrize(
    "phrase",
    [
        "switch to the third tab and reply",
        "go to the first tab then close",
        "“focus the URL bar”",
        "jump to tab ninety",
    ],
)
def test_compound_or_uncertain_navigation_needs_planning(phrase):
    assert instant.match(phrase, platform="macos", app="Safari") is None
    assert sky.preview_shortcut(phrase) is None
