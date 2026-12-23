"""The design rules that a computer can measure: contrast, colors, fonts, and calm pages."""

from __future__ import annotations

import json
import re

import pytest

from conftest import ROOT

CSS = (ROOT / "static/css/site.css").read_text(encoding="utf-8")
RULES = re.sub(r"/\*.*?\*/", "", CSS, flags=re.DOTALL)  # without the comments
FEED_RULES = (ROOT / "static/css/feed.css").read_text(encoding="utf-8")
COLORS = {name: {"light": light, "dark": dark} for name, light, dark in
          re.findall(r"--([a-z-]+):\s*light-dark\((#[0-9a-f]{6}),\s*(#[0-9a-f]{6})\)", RULES)}
MODELS = json.loads((ROOT / "data/models.json").read_text(encoding="utf-8"))
ACCENTS = [f"model-{letter}" for letter in "abcde"]


def brightness(color: str) -> float:
    """The relative luminance from the WCAG accessibility standard."""
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = [part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts]
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first: str, second: str) -> float:
    bright, dark = sorted((brightness(first), brightness(second)), reverse=True)
    return (bright + 0.05) / (dark + 0.05)


def test_the_contrast_formula_is_right():
    assert contrast("#000000", "#ffffff") == pytest.approx(21)
    assert contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("text, background", [
    *[(text, background) for text in ("ink", "muted", "primary") for background in ("paper", "panel", "tint")],
    ("paper", "ink"), ("paper", "primary"),
])
def test_text_is_easy_to_read(mode, text, background):
    """WCAG AA asks for 4.5 to 1."""
    assert contrast(COLORS[text][mode], COLORS[background][mode]) >= 4.5


@pytest.mark.parametrize("background", ["night", "shade"])
def test_text_and_symbols_stand_out_on_navy(background):
    """Navy areas use the dark mode colors in both modes. Text may also cross the large quiet shapes."""
    for text in ("ink", "muted", "primary"):
        assert contrast(COLORS[text]["dark"], COLORS[background]["dark"]) >= 4.5, text
    for shape in ("edge", *ACCENTS):
        assert contrast(COLORS[shape]["dark"], COLORS[background]["dark"]) >= 3, shape


def test_navy_is_the_same_in_both_modes():
    for name in ("night", "shade"):
        assert COLORS[name]["light"] == COLORS[name]["dark"]
    frame = (ROOT / "templates/base.html").read_text(encoding="utf-8")
    assert f'<meta name="theme-color" content="{COLORS["night"]["light"]}">' in frame


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("shape, background", [
    *[(shape, background) for shape in ("edge", "primary", *ACCENTS) for background in ("paper", "panel")],
    ("primary", "tint"),
])
def test_borders_bars_and_symbols_are_easy_to_see(mode, shape, background):
    """WCAG AA asks for 3 to 1."""
    assert contrast(COLORS[shape][mode], COLORS[background][mode]) >= 3


@pytest.mark.parametrize("area, mode", [(":root", "light"), (".night", "dark")])
def test_old_browsers_get_the_light_colors_and_dark_ones_on_navy(area, mode):
    block = RULES.split("@supports not (color: light-dark(#000, #fff))")[1].split(f"{area} {{", 1)[1].split("}")[0]
    spare = dict(re.findall(r"--([a-z-]+):\s*(#[0-9a-f]{6})", block))
    assert spare == {name: color[mode] for name, color in COLORS.items()}


def test_every_color_comes_from_the_list():
    """Colors may be written only in the list at the top, so both modes always match."""
    rest = RULES.split("@supports not (color: light-dark(#000, #fff))")[1].split("}\n}", 1)[1]
    assert set(re.findall(r"#[0-9a-fA-F]{3,8}\b", rest)) <= {"#fff"}  # white paper in print
    assert not re.search(r"\b(rgb|hsl|oklch)a?\(", rest)
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|\b(rgb|hsl|oklch)a?\(", FEED_RULES)
    assert {*re.findall(r"var\(--([a-z-]+)\)", FEED_RULES)} <= {*COLORS, "serif", "sans"}


def test_each_model_has_its_own_symbol_and_color():
    assert [model["name"] for model in MODELS] == [f"Model {letter}" for letter in "ABCDE"]
    assert len({model["symbol"] for model in MODELS}) == 5
    for mode in ("light", "dark"):
        assert len({COLORS[accent][mode] for accent in ACCENTS}) == 5
    for accent in ACCENTS:
        assert f".symbol.{accent} {{ color: var(--{accent}); }}" in RULES
        assert f".response.{accent} {{ border-top-color: var(--{accent}); }}" in RULES


def test_the_logo_is_the_same_everywhere():
    """The browser tab icon and the pages must show the same drawing."""
    pages = (ROOT / "templates/_macros.html").read_text(encoding="utf-8")
    logo = re.search(r'<svg class="logo".*?</svg>', pages)[0]
    icon = (ROOT / "static/icons/favicon.svg").read_text(encoding="utf-8")
    ring, letter = re.search(r'cx="41.77" cy="54.79" r="34.43"', logo), re.search(r' d="(M81[^"]+)"', logo)
    assert ring and letter and ring[0] in icon and letter[1] in icon
    assert f'fill="{COLORS["night"]["light"]}"' in icon  # navy, like the header


def test_model_colors_appear_only_in_small_details():
    uses = re.findall(r"([^{}]+)\{[^{}]*var\(--model-[a-e]\)", RULES)
    assert all(use.strip().startswith((".symbol.model-", ".response.model-")) for use in uses)


def test_the_device_chooses_the_color_mode_until_the_reader_does():
    assert re.search(r":root \{\s*color-scheme: light dark;", RULES)
    for mode in ("light", "dark"):
        assert re.search(rf':root\[data-theme="{mode}"\]\s*\{{ color-scheme: {mode}; \}}', RULES)
    printed = RULES.split("@media print {", 1)[1]
    assert re.match(r"\s*:root, \.night \{ color-scheme: light !important; \}", printed)  # paper is always white


def test_nothing_jumps_while_a_page_loads():
    """The dark mode switch and the filters need a script. Their places are kept until it has run."""
    assert 'classList.add("js")' in (ROOT / "static/js/theme.js").read_text(encoding="utf-8")
    for control in (".theme-switch", ".filters"):
        assert re.search(rf"\.js \{control}\[hidden\] \{{[^}}]*visibility: hidden;", RULES), control


def test_the_site_stays_calm():
    """No gradients, animation, or moving parts."""
    assert not re.search(r"gradient\(|@keyframes|\banimation|\btransition|scroll-behavior|marquee", RULES)


def test_nothing_comes_from_another_website():
    scripts = [file.read_text(encoding="utf-8") for file in (ROOT / "static/js").glob("*.js")]
    assert scripts
    for code in (RULES, FEED_RULES, *scripts):
        assert not re.search(r"https?:|@import|url\(\s*[\"']?//", code)
    for code in scripts:
        assert not re.search(r"document\.cookie|fetch\(|XMLHttpRequest|sendBeacon|WebSocket|innerHTML|\beval\(", code)


def test_fonts_are_stored_with_their_licenses():
    folder = ROOT / "static/fonts"
    for font in folder.glob("*.woff2"):
        family = next(name for name in ("source-serif-4", "jost") if font.name.startswith(name))
        assert "SIL OPEN FONT LICENSE" in (folder / f"{family}-LICENSE.txt").read_text(encoding="utf-8").upper()
    assert len(list(folder.glob("*.woff2"))) >= 4


def test_keyboard_focus_is_always_visible():
    assert re.search(r":focus-visible \{[^}]*outline: 3px solid var\(--primary\)", RULES)
    hidden = re.findall(r"([^{}]+)\{[^{}]*outline:\s*(?:none|0)", RULES)
    assert [name.strip() for name in hidden] == ["main:focus"]  # the skip link moves here; it is not a control
