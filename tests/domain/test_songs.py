"""Valid search text (FR-005)."""

import pytest

from app.domain.songs import clean_search_text


@pytest.mark.parametrize(
    ("text", "cleaned"),
    [
        ("a", "a"),
        ("a" * 250, "a" * 250),
        # Spaces around it do not count.
        ("  " + "a" * 250 + "  ", "a" * 250),
        ("\t dreams \n", "dreams"),
        # Everything inside it stays as it is.
        ("Fleetwood  Mac", "Fleetwood  Mac"),
        ("Beyoncé 東京 🎵 AC/DC #1?", "Beyoncé 東京 🎵 AC/DC #1?"),
    ],
)
def test_valid_text(text: str, cleaned: str) -> None:
    assert clean_search_text(text) == cleaned


@pytest.mark.parametrize("text", ["", "   ", "\t\n", "a" * 251])
def test_wrong_length(text: str) -> None:
    with pytest.raises(ValueError, match="^Must be 1 to 250 characters$"):
        clean_search_text(text)


@pytest.mark.parametrize("text", ["a\x00b", "a\nb", "a\x7fb", "a\ud800b"])
def test_control_characters_and_broken_unicode(text: str) -> None:
    with pytest.raises(ValueError, match="^Contains characters that are not allowed$"):
        clean_search_text(text)
