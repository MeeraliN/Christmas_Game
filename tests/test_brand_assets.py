from pathlib import Path
import struct
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
SYMBOLS = (
    "office",
    "azure",
    "github",
    "linkedin",
    "clipchamp",
    "xbox",
    "copilot",
)
THIRD_PARTY_COLOR_MARKERS = (
    "#f25022",
    "#7fba00",
    "#00a4ef",
    "#ffb900",
)


def test_game_cards_are_original_square_svg_artwork() -> None:
    for symbol in SYMBOLS:
        path = ROOT / "static" / "assets" / "symbols" / f"{symbol}.svg"
        source = path.read_text(encoding="utf-8")
        root = ElementTree.fromstring(source)
        title = root.find("{http://www.w3.org/2000/svg}title")

        assert root.attrib["viewBox"] == "0 0 96 96"
        assert title is not None
        assert title.text and title.text.startswith("Original ")
        assert not any(marker in source.lower() for marker in THIRD_PARTY_COLOR_MARKERS)


def test_product_identity_is_not_used_as_the_game_logo() -> None:
    logo = (ROOT / "static" / "assets" / "logo.svg").read_text(
        encoding="utf-8",
    ).lower()
    sign_in = (ROOT / "static" / "index.html").read_text(
        encoding="utf-8",
    ).lower()

    assert "camera and gift logo" in logo
    assert "sign in with microsoft" in sign_in
    assert not any(marker in logo for marker in THIRD_PARTY_COLOR_MARKERS)
    assert not any(marker in sign_in for marker in THIRD_PARTY_COLOR_MARKERS)


def test_social_preview_is_a_wide_png() -> None:
    path = ROOT / "static" / "assets" / "social-preview.png"
    data = path.read_bytes()

    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (1200, 630)
