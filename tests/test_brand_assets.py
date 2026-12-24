import json
from pathlib import Path
import struct
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "static" / "assets" / "symbols" / "manifest.json"
THIRD_PARTY_COLOR_MARKERS = (
    "#f25022",
    "#7fba00",
    "#00a4ef",
    "#ffb900",
)


def brand_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def test_game_cards_match_their_documented_manifest_state() -> None:
    entries = brand_manifest()["entries"]
    assert {entry["key"] for entry in entries} == {
        "office",
        "azure",
        "github",
        "linkedin",
        "clipchamp",
        "xbox",
        "copilot",
    }

    for entry in entries:
        path = ROOT / entry["localFile"]
        raw = path.read_bytes()

        if entry["status"] == "blocked-by-terms":
            assert entry["blocker"]
            source = raw.decode("utf-8")
            root = ElementTree.fromstring(source)
            title = root.find("{http://www.w3.org/2000/svg}title")
            assert root.attrib["viewBox"] == "0 0 96 96"
            assert title is not None
            assert title.text and title.text.startswith("Original ")
            assert not any(
                marker in source.lower()
                for marker in THIRD_PARTY_COLOR_MARKERS
            )
        else:
            assert entry["status"] == "official"
            assert b"Original " not in raw
            assert entry["sourceUrl"]
            assert entry["termsUrl"]


def test_every_official_candidate_has_a_visible_attribution_entry() -> None:
    notice = (ROOT / "NOTICE.md").read_text(encoding="utf-8")
    for entry in brand_manifest()["entries"]:
        assert entry["sourceUrl"] in notice
        assert entry["candidateAssetUrl"] in notice
        assert entry["termsUrl"] in notice
        assert entry["product"] in notice
        assert entry["status"].replace("-", " ").title() in notice or (
            entry["status"] == "blocked-by-terms"
            and "Blocked by terms" in notice
        )


def test_official_marks_are_excluded_from_the_mit_license() -> None:
    notice = " ".join(
        (ROOT / "NOTICE.md").read_text(encoding="utf-8").lower().split()
    )
    assert "excluded from the mit grant" in notice
    assert "no current game file is an official third-party mark" in notice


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
