"""Static checks on the website's page and stylesheet (SPEC §4.3 W1–W6 and §6).

These tests read `site/index.html` and `site/assets/styles.css` as files. They check the
structure, labels, security headers and colour contrast that can be verified without a
browser. Rendering with real data is tested once `assets/app.js` exists.
"""

import re
import struct
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree

import pytest
from bs4 import BeautifulSoup, Tag

SITE_DIR = Path(__file__).parents[1] / "site"
INDEX_HTML = SITE_DIR / "index.html"
STYLES_CSS = SITE_DIR / "assets" / "styles.css"

DISCLAIMER = "Not legal advice. Always confirm on the official source."
SECTION_IDS = ("draws", "insights", "changes", "news")
INSIGHTS_JS = SITE_DIR / "assets" / "insights.js"
FAVICON_SVG = SITE_DIR / "assets" / "favicon.svg"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# Where a PNG stores its width and height: right after the signature and the IHDR header.
PNG_SIZE_BYTES = slice(16, 24)
DASHBOARD_JS = SITE_DIR / "assets" / "dashboard.js"
RENDER_JS = SITE_DIR / "assets" / "render.js"
STATUS_JS = SITE_DIR / "assets" / "status.js"
ENTRY_MODULE = "app.js"
# A static import of a sibling module, such as `from "./render.js"`.
SIBLING_IMPORT = re.compile(r'from\s+"\./([\w-]+\.js)"')
DRAW_COLUMNS = ["Round", "Date", "Category", "Invitations", "CRS cut-off"]
JURISDICTION_VALUES = ["all", "federal", "ontario"]
FORM_CONTROLS = ("input", "select", "textarea", "button")

# WCAG 2.1 AA: 4.5:1 for normal text (1.4.3) and 3:1 for focus rings and borders (1.4.11).
TEXT_CONTRAST = 4.5
UI_CONTRAST = 3.0
COLOUR_PAIRS = [
    ("color-text", "color-bg", TEXT_CONTRAST),
    ("color-text", "color-surface", TEXT_CONTRAST),
    ("color-text", "color-fill", TEXT_CONTRAST),
    ("color-muted", "color-bg", TEXT_CONTRAST),
    ("color-muted", "color-surface", TEXT_CONTRAST),
    ("color-accent", "color-bg", TEXT_CONTRAST),
    ("color-accent", "color-surface", TEXT_CONTRAST),
    ("color-accent", "color-fill", TEXT_CONTRAST),
    ("color-accent-text", "color-accent", TEXT_CONTRAST),
    ("color-warning-text", "color-warning-bg", TEXT_CONTRAST),
    ("color-error-text", "color-bg", TEXT_CONTRAST),
    ("color-tag-text", "color-tag-bg", TEXT_CONTRAST),
    ("color-icon-text", "color-app-icon-start", TEXT_CONTRAST),
    ("color-icon-text", "color-app-icon-end", TEXT_CONTRAST),
    ("color-icon-text", "color-federal-start", TEXT_CONTRAST),
    ("color-icon-text", "color-federal-end", TEXT_CONTRAST),
    ("color-icon-text", "color-ontario-start", TEXT_CONTRAST),
    ("color-icon-text", "color-ontario-end", TEXT_CONTRAST),
    ("color-icon-text", "color-other-start", TEXT_CONTRAST),
    ("color-icon-text", "color-other-end", TEXT_CONTRAST),
    ("color-focus", "color-bg", UI_CONTRAST),
    ("color-focus", "color-surface", UI_CONTRAST),
    ("color-border", "color-surface", UI_CONTRAST),
]

# sRGB to linear light, from the WCAG 2.1 definition of relative luminance.
SRGB_MAX = 255
SRGB_LINEAR_LIMIT = 0.04045
SRGB_LINEAR_SLOPE = 12.92
SRGB_OFFSET = 0.055
SRGB_GAMMA = 2.4
LUMINANCE_WEIGHTS = (0.2126, 0.7152, 0.0722)
CONTRAST_FLARE = 0.05


@pytest.fixture(scope="module")
def page() -> BeautifulSoup:
    """Parse the page once for every test in this module."""
    return BeautifulSoup(INDEX_HTML.read_text(encoding="utf-8"), "html.parser")


@pytest.fixture(scope="module")
def css() -> str:
    """Read the stylesheet once for every test in this module."""
    return STYLES_CSS.read_text(encoding="utf-8")


def _one(page: BeautifulSoup, selector: str) -> Tag:
    """Return the only element matching `selector`, failing the test otherwise."""
    matches = page.select(selector)
    assert len(matches) == 1, f"expected one {selector!r}, found {len(matches)}"
    return matches[0]


def _root_tokens(css: str) -> dict[str, str]:
    """Return the custom properties declared in the stylesheet's `:root` rule."""
    root = re.search(r":root\s*\{(?P<body>[^}]*)\}", css)
    assert root is not None, "styles.css has no :root rule"
    return dict(re.findall(r"--([\w-]+)\s*:\s*([^;]+?)\s*;", root["body"]))


def _css_rule(css: str, selector: str) -> str:
    """Return the declarations of the first rule whose whole selector is `selector`."""
    rule = re.search(rf"(?m)^\s*{re.escape(selector)}\s*\{{(?P<body>[^}}]*)\}}", css)
    assert rule is not None, f"styles.css has no rule for {selector!r}"
    return rule["body"]


def _imported_modules(entry: str) -> set[str]:
    """Return every module that `entry` imports, directly or through other modules."""
    found: set[str] = set()
    todo = [entry]
    while todo:
        source = (SITE_DIR / "assets" / todo.pop()).read_text(encoding="utf-8")
        for name in SIBLING_IMPORT.findall(source):
            if name not in found and name != entry:
                found.add(name)
                todo.append(name)
    return found


def _luminance(hex_colour: str) -> float:
    """Return the WCAG relative luminance of a `#rrggbb` colour."""
    digits = hex_colour.removeprefix("#")
    assert re.fullmatch(r"[0-9a-fA-F]{6}", digits), f"not a #rrggbb colour: {hex_colour}"
    channels = [int(digits[i : i + 2], 16) / SRGB_MAX for i in (0, 2, 4)]
    linear = [
        c / SRGB_LINEAR_SLOPE
        if c <= SRGB_LINEAR_LIMIT
        else ((c + SRGB_OFFSET) / (1 + SRGB_OFFSET)) ** SRGB_GAMMA
        for c in channels
    ]
    return sum(weight * c for weight, c in zip(LUMINANCE_WEIGHTS, linear, strict=True))


def _contrast(foreground: str, background: str) -> float:
    """Return the WCAG contrast ratio between two `#rrggbb` colours."""
    lighter, darker = sorted((_luminance(foreground), _luminance(background)), reverse=True)
    return (lighter + CONTRAST_FLARE) / (darker + CONTRAST_FLARE)


def test_contrast_matches_known_values() -> None:
    """Black on white is 21:1 and a colour on itself is 1:1, so the formula is right."""
    assert _contrast("#000000", "#ffffff") == pytest.approx(21)
    assert _contrast("#767676", "#767676") == pytest.approx(1)
    # #767676 on white is the usual example of a colour that just passes 4.5:1.
    assert _contrast("#767676", "#ffffff") == pytest.approx(4.54, abs=0.01)


def test_document_basics(page: BeautifulSoup) -> None:
    """The page declares its language, encoding, viewport and title."""
    html = _one(page, "html")
    assert html.get("lang") == "en"
    assert _one(page, "meta[charset]").get("charset") == "utf-8"
    assert "width=device-width" in str(_one(page, "meta[name=viewport]").get("content"))
    assert _one(page, "title").get_text(strip=True) == "Canada Immigration Dashboard"


def test_page_has_landmarks_and_one_h1(page: BeautifulSoup) -> None:
    """The page has a header, a main region the skip link targets, a footer, and one h1."""
    _one(page, "header")
    main = _one(page, "main")
    _one(page, "footer")
    _one(page, "h1")
    skip_link = page.select("a")[0]
    assert skip_link.get("href") == f"#{main.get('id')}"


def test_header_says_the_site_is_unofficial(page: BeautifulSoup) -> None:
    """The header tells visitors this isn't a government site (frontend rules, "Look")."""
    assert "Unofficial" in _one(page, "header").get_text(" ", strip=True)


def test_headings_never_skip_a_level(page: BeautifulSoup) -> None:
    """Each heading is at most one level below the one before it."""
    levels = [int(h.name[1]) for h in page.find_all(re.compile(r"^h[1-6]$"))]
    assert levels[0] == 1
    for before, after in zip(levels, levels[1:], strict=False):
        assert after <= before + 1, f"heading levels jump from h{before} to h{after}"


def test_element_ids_are_unique(page: BeautifulSoup) -> None:
    """No two elements share an id, so labels and ARIA references are unambiguous."""
    ids = [str(element["id"]) for element in page.find_all(id=True)]
    assert len(ids) == len(set(ids))


def test_aria_and_label_references_exist(page: BeautifulSoup) -> None:
    """Every id named by `for`, `aria-labelledby` or a fragment link exists on the page."""
    ids = {str(element["id"]) for element in page.find_all(id=True)}
    referenced = [str(label["for"]) for label in page.find_all("label", attrs={"for": True})]
    for element in page.find_all(attrs={"aria-labelledby": True}):
        referenced += str(element["aria-labelledby"]).split()
    referenced += [str(a["href"])[1:] for a in page.select("a[href^='#']")]
    assert set(referenced) <= ids


@pytest.mark.parametrize("section_id", SECTION_IDS)
def test_each_section_starts_in_its_loading_state(page: BeautifulSoup, section_id: str) -> None:
    """Each section is named by its h2 and shows a loading message until data arrives (W6)."""
    section = _one(page, f"section#{section_id}")
    heading = _one(page, f"#{section['aria-labelledby']}")
    assert heading.name == "h2"
    assert heading.find_parent("section") is section
    state = _one(page, f"#{section_id}-state")
    assert state.find_parent("section") is section
    assert state.get("role") == "status"
    assert state.get_text(strip=True).startswith("Loading")
    assert "state-loading" in state.get_attribute_list("class")
    assert not state.has_attr("hidden")


def test_draws_loading_message_holds_the_table_space(page: BeautifulSoup, css: str) -> None:
    """While the draws load, their message keeps the table's space, so nothing below jumps."""
    assert "section-draws" in _one(page, "section#draws").get_attribute_list("class")
    assert "min-height: var(--draws-reserve)" in _css_rule(css, ".section-draws .state-loading")
    status_js = STATUS_JS.read_text(encoding="utf-8")
    assert 'const LOADING_CLASS = "state-loading";' in status_js
    assert "state.classList.remove(LOADING_CLASS)" in status_js, "messages must give the space back"


def test_draws_table_keeps_its_roles(page: BeautifulSoup) -> None:
    """The draws table states its roles and name, which its phone layout could otherwise hide."""
    table = _one(page, "#draws table")
    assert table.get("role") == "table"
    assert table.get("aria-labelledby") == "draws-caption"
    assert [group.get("role") for group in table.select("thead, tbody")] == ["rowgroup"] * 2
    assert _one(page, "#draws thead tr").get("role") == "row"
    assert {th.get("role") for th in table.select("thead th")} == {"columnheader"}
    render_js = RENDER_JS.read_text(encoding="utf-8")
    for role in ("row", "rowheader", "cell"):
        assert f'setAttribute("role", "{role}")' in render_js


def test_health_banner_starts_hidden(page: BeautifulSoup) -> None:
    """The stale-data banner is hidden until app.js finds out-of-date data, then alerts (W1)."""
    banner = _one(page, "#health-banner")
    assert banner.has_attr("hidden")
    assert banner.get("role") == "alert"
    assert banner.find(id="health-message") is not None


def test_draws_table_has_the_spec_columns(page: BeautifulSoup) -> None:
    """The draws table has a caption and one column header per field in W2."""
    table = _one(page, "#draws table")
    assert table.caption is not None
    assert table.caption.get_text(strip=True)
    headers = table.select("thead th")
    assert [th.get_text(strip=True) for th in headers] == DRAW_COLUMNS
    assert all(th.get("scope") == "col" for th in headers)
    _one(page, "tbody#draws-rows")


def test_draws_caption_fits_any_number_of_rows(page: BeautifulSoup) -> None:
    """The caption names no number, because "View more" changes how many rounds show (W2)."""
    caption = _one(page, "#draws caption").get_text(strip=True)
    assert caption == "The most recent rounds of invitations"
    assert not re.search(r"\d", caption)


@pytest.mark.parametrize("section_id", ["draws", "news"])
def test_lists_have_a_view_more_button(page: BeautifulSoup, section_id: str) -> None:
    """Each long list has a "View more" button, hidden until its data shows (W2, W4)."""
    button = _one(page, f"#{section_id}-more")
    assert button.name == "button"
    assert button.get("type") == "button", "a button in no form should still say its type"
    assert button.has_attr("hidden")
    assert button.find_parent("section") is _one(page, f"section#{section_id}")
    assert button.get_text(" ", strip=True).startswith("View more")
    count = _one(page, f"#{section_id}-count")
    assert count.get("role") == "status"
    assert count.has_attr("hidden")


def test_draws_table_scrolls_inside_a_focusable_region(page: BeautifulSoup) -> None:
    """Keyboard users can focus and scroll the table when it is wider than the screen."""
    wrapper = _one(page, "#draws table").parent
    assert wrapper is not None
    assert wrapper.get("role") == "region"
    assert wrapper.get("tabindex") == "0"
    assert wrapper.has_attr("aria-labelledby")


def test_draws_section_links_to_the_official_rounds_page(page: BeautifulSoup) -> None:
    """The draws section links to IRCC's own list of rounds (W2)."""
    links = [str(a["href"]) for a in page.select("#draws a[href]")]
    assert any(urlparse(link).hostname == "www.canada.ca" for link in links)


def _group_ids() -> list[str]:
    """Return the program group ids in insights.js, in their colour order."""
    source = INSIGHTS_JS.read_text(encoding="utf-8")
    groups = re.search(r"GROUPS = Object\.freeze\(\[(?P<body>.*?)\]\);", source, re.DOTALL)
    assert groups is not None
    return re.findall(r'\{ id: "(\w+)"', groups["body"])


def test_every_program_group_has_a_colour(css: str) -> None:
    """Each group in insights.js has a colour rule, taken in order from the series tokens."""
    groups = _group_ids()
    assert len(groups) == len(set(groups)) > 1
    for slot, group in enumerate(groups, start=1):
        rule = re.search(rf"\.group-{group}\s*\{{\s*color:\s*var\(--([\w-]+)\);", css)
        assert rule is not None, f"no .group-{group} rule"
        assert rule[1] == f"color-series-{slot}", f"{group} should use series colour {slot}"


def test_trend_controls_match_the_dashboard(page: BeautifulSoup) -> None:
    """The trend's choices are groups that dashboard.js can chart, and periods it knows (W7)."""
    programs = page.select("#trend-controls input[type=radio][name=program]")
    values = [str(radio["value"]) for radio in programs]
    assert values
    assert set(values) <= set(_group_ids())
    # Targeted rounds mix occupations with very different cut-offs, so one line would mislead.
    assert "targeted" not in values
    periods = page.select("#trend-controls input[type=radio][name=period]")
    dashboard = DASHBOARD_JS.read_text(encoding="utf-8")
    known = re.search(r"const PERIODS = Object\.freeze\(\{ (?P<body>[^}]*) \}\);", dashboard)
    assert known is not None
    keys = re.findall(r'"?([\w]+)"?:', known["body"])
    assert [str(radio["value"]) for radio in periods] == keys
    for group in (programs, periods):
        assert sum(radio.has_attr("checked") for radio in group) == 1


def test_news_filters_match_the_spec(page: BeautifulSoup) -> None:
    """The news section has jurisdiction, tag and search filters (W4)."""
    form = _one(page, "#news form")
    assert form.get("role") == "search"
    radios = form.select("input[type=radio][name=jurisdiction]")
    assert [radio.get("value") for radio in radios] == JURISDICTION_VALUES
    assert radios[0].has_attr("checked")
    _one(page, "#news form #tag-options")
    _one(page, "#news form input[type=search]")


def test_filter_controls_match_the_url_parameters(page: BeautifulSoup) -> None:
    """Control names are the URL parameters in filters.js, and the search limits agree (W4)."""
    filters_js = (SITE_DIR / "assets" / "filters.js").read_text(encoding="utf-8")
    params = re.search(
        r'PARAMS = Object\.freeze\(\{ jurisdiction: "(\w+)", tag: "(\w+)", query: "(\w+)" \}\)',
        filters_js,
    )
    limit = re.search(r"MAX_QUERY_LENGTH = (\d+);", filters_js)
    assert params is not None
    assert limit is not None
    radios = page.select("#news form input[type=radio]")
    assert {radio.get("name") for radio in radios} == {params[1]}
    search = _one(page, "#news form input[type=search]")
    assert search.get("name") == params[3]
    assert search.get("maxlength") == limit[1]
    count = _one(page, "#news-count")
    assert count.get("role") == "status"


def _has_accessible_name(page: BeautifulSoup, control: Tag) -> bool:
    """Return whether a form control has a label, an ARIA name, or (a button) its own text."""
    if control.has_attr("aria-label") or control.has_attr("aria-labelledby"):
        return True
    if control.name == "button" and control.get_text(strip=True):
        return True
    if control.find_parent("label") is not None:
        return True
    control_id = control.get("id")
    return control_id is not None and page.find("label", attrs={"for": control_id}) is not None


def test_every_control_has_a_label(page: BeautifulSoup) -> None:
    """Every form control has an accessible name, and every fieldset has a legend (§6)."""
    controls = page.find_all(FORM_CONTROLS)
    assert controls
    unlabelled = [str(c) for c in controls if not _has_accessible_name(page, c)]
    assert unlabelled == []
    for fieldset in page.find_all("fieldset"):
        legend = fieldset.find("legend")
        assert legend is not None
        assert legend.get_text(strip=True)


def test_footer_shows_the_disclaimer(page: BeautifulSoup) -> None:
    """The footer carries the exact disclaimer from W5."""
    footer = _one(page, "footer")
    assert DISCLAIMER in footer.get_text(" ", strip=True)


def test_footer_lists_data_sources(page: BeautifulSoup) -> None:
    """The footer links to the official sources the data comes from (W5)."""
    links = page.select("footer .source-list a[href]")
    assert links
    for link in links:
        assert urlparse(str(link["href"])).scheme == "https"
        assert link.get_text(strip=True)


def test_external_links_use_https(page: BeautifulSoup) -> None:
    """Every absolute link on the page uses https."""
    for link in page.select("a[href]"):
        href = str(link["href"])
        if urlparse(href).scheme:
            assert href.startswith("https://"), href


def test_page_loads_only_its_own_files(page: BeautifulSoup) -> None:
    """Scripts and styles are local files, never inline or from another site (§6)."""
    assert page.find("style") is None
    assert page.find(attrs={"style": True}) is None
    for script in page.find_all("script"):
        src = script.get("src")
        assert src is not None, "inline scripts are blocked by the CSP"
        assert not urlparse(str(src)).scheme
        assert (SITE_DIR / str(src)).is_file()
    stylesheets = page.select("link[rel=stylesheet]")
    assert stylesheets
    for stylesheet in stylesheets:
        href = str(stylesheet["href"])
        assert not urlparse(href).scheme
        assert not href.startswith("/"), "absolute paths break under the GitHub Pages subfolder"
        assert (SITE_DIR / href).is_file()


def test_every_imported_module_is_preloaded(page: BeautifulSoup) -> None:
    """index.html preloads exactly the modules app.js imports, so they download at once."""
    entry = _one(page, "script[type=module]")
    assert entry.get("src") == f"assets/{ENTRY_MODULE}"
    preloaded = [str(link["href"]) for link in page.select("link[rel=modulepreload]")]
    assert len(preloaded) == len(set(preloaded))
    assert {href.removeprefix("assets/") for href in preloaded} == _imported_modules(ENTRY_MODULE)


def test_footer_links_are_tall_enough_to_tap(css: str) -> None:
    """The stacked source links get padding, so they are at least 24 px apart (WCAG 2.5.8)."""
    rule = _css_rule(css, ".source-list a")
    assert "display: inline-block" in rule, "padding only adds height to an inline-block link"
    assert "padding: var(--space-1) 0" in rule


def test_icons_are_local_files_of_their_stated_size(page: BeautifulSoup) -> None:
    """The favicons and home-screen icon are the site's own files, so the CSP allows them."""
    icons = page.select("link[rel~=icon], link[rel~=apple-touch-icon]")
    types = {str(icon.get("type", "")) for icon in icons}
    assert {"image/svg+xml", "image/png"} <= types
    assert page.select("link[rel~=apple-touch-icon]")
    for icon in icons:
        href = str(icon["href"])
        assert not urlparse(href).scheme
        assert not href.startswith("/"), "absolute paths break under the GitHub Pages subfolder"
        path = SITE_DIR / href
        assert path.is_file(), href
        if path.suffix == ".png":
            data = path.read_bytes()
            assert data.startswith(PNG_SIGNATURE), href
            width, height = struct.unpack(">II", data[PNG_SIZE_BYTES])
            assert width == height, href
            stated = icon.get("sizes")
            assert stated is None or stated == f"{width}x{height}", href


def test_favicon_is_well_formed_svg() -> None:
    """Browsers skip an icon that isn't valid XML, such as one with "--" in a comment."""
    root = ElementTree.fromstring(FAVICON_SVG.read_bytes())
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert root.get("viewBox") == "0 0 64 64"


def test_favicon_matches_the_header_icon(css: str) -> None:
    """The favicon's gradient uses the header icon's colours, so the two always match."""
    stops = re.findall(r'stop-color="(#[0-9a-fA-F]{6})"', FAVICON_SVG.read_text(encoding="utf-8"))
    tokens = _root_tokens(css)
    assert stops == [tokens["color-app-icon-start"], tokens["color-app-icon-end"]]


def test_content_security_policy_allows_only_this_site(page: BeautifulSoup) -> None:
    """The CSP blocks third-party and inline scripts, so injected feed text can't run."""
    meta = _one(page, "meta[http-equiv=Content-Security-Policy]")
    directives = {
        name: values
        for name, _, values in (
            part.strip().partition(" ") for part in str(meta["content"]).split(";")
        )
    }
    assert directives["default-src"] == "'self'"
    assert directives["script-src"] == "'self'"
    assert directives["connect-src"] == "'self'"
    assert "unsafe" not in str(meta["content"])


def test_every_css_variable_is_defined(css: str) -> None:
    """Every `var(--name)` in the stylesheet refers to a token declared in :root."""
    defined = set(_root_tokens(css))
    used = set(re.findall(r"var\(--([\w-]+)\)", css))
    assert used <= defined, f"undefined: {sorted(used - defined)}"


def test_colours_come_from_tokens(css: str) -> None:
    """Hex colours appear only in :root, so the contrast checks below cover every colour."""
    outside_root = re.sub(r":root\s*\{[^}]*\}", "", css)
    assert re.findall(r"#[0-9a-fA-F]{3,8}\b", outside_root) == []


@pytest.mark.parametrize(("foreground", "background", "minimum"), COLOUR_PAIRS)
def test_colour_pairs_meet_wcag_aa(
    css: str, foreground: str, background: str, minimum: float
) -> None:
    """Each colour pair the page uses meets WCAG 2.1 AA contrast."""
    tokens = _root_tokens(css)
    ratio = _contrast(tokens[foreground], tokens[background])
    assert ratio >= minimum, f"{foreground} on {background} is {ratio:.2f}:1"
