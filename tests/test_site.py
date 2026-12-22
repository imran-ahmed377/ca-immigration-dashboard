"""Static checks on the website's pages and stylesheet (SPEC §4.3 W1–W9 and §6).

These tests read `site/index.html`, `site/oinp.html` and `site/assets/styles.css` as files.
They check the structure, labels, security headers and colour contrast that can be verified
without a browser. Checks that apply to every page run on both pages.
"""

import functools
import re
import struct
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree

import pytest
from bs4 import BeautifulSoup, Tag

SITE_DIR = Path(__file__).parents[1] / "site"
# Each page and the module that fills it.
PAGES = {"index.html": "app.js", "oinp.html": "oinp-app.js"}
SITE_NAME = "Canada Immigration Dashboard"
STYLES_CSS = SITE_DIR / "assets" / "styles.css"

DISCLAIMER = "Not legal advice. Always confirm on the official source."
# Each page's sections, which start in their loading state.
SECTIONS = [
    ("index.html", "draws"),
    ("index.html", "insights"),
    ("index.html", "changes"),
    ("index.html", "news"),
    ("oinp.html", "oinp-draws"),
    ("oinp.html", "oinp-insights"),
]
INSIGHTS_JS = SITE_DIR / "assets" / "insights.js"
FAVICON_SVG = SITE_DIR / "assets" / "favicon.svg"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# Where a PNG stores its width and height: right after the signature and the IHDR header.
PNG_SIZE_BYTES = slice(16, 24)
DASHBOARD_JS = SITE_DIR / "assets" / "dashboard.js"
RENDER_JS = SITE_DIR / "assets" / "render.js"
STATUS_JS = SITE_DIR / "assets" / "status.js"
OINP_RENDER_JS = SITE_DIR / "assets" / "oinp-render.js"
OINP_DATA_JS = SITE_DIR / "assets" / "oinp-data.js"
OINP_INSIGHTS_JS = SITE_DIR / "assets" / "oinp-insights.js"
OINP_DASHBOARD_JS = SITE_DIR / "assets" / "oinp-dashboard.js"
# A static import of a sibling module, such as `from "./render.js"`.
SIBLING_IMPORT = re.compile(r'from\s+"\./([\w-]+\.js)"')
DRAW_COLUMNS = ["Round", "Date", "Category", "Invitations", "CRS cut-off"]
OINP_COLUMNS = ["Date", "Draw", "Invitations", "Lowest score by stream"]
JURISDICTION_VALUES = ["all", "federal", "ontario"]
FORM_CONTROLS = ("input", "select", "textarea", "button")

# WCAG 2.1 AA: 4.5:1 for normal text (1.4.3) and 3:1 for focus rings and borders (1.4.11).
TEXT_CONTRAST = 4.5
UI_CONTRAST = 3.0
COLOUR_PAIRS = [
    ("color-text", "color-bg", TEXT_CONTRAST),
    ("color-text", "color-surface", TEXT_CONTRAST),
    ("color-text", "color-fill", TEXT_CONTRAST),
    ("color-surface", "color-text", TEXT_CONTRAST),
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


@functools.cache
def _parse(name: str) -> BeautifulSoup:
    """Parse one page of the site, once for every test in this module."""
    return BeautifulSoup((SITE_DIR / name).read_text(encoding="utf-8"), "html.parser")


@pytest.fixture(scope="module")
def page() -> BeautifulSoup:
    """Return the Express Entry page, the site's home."""
    return _parse("index.html")


@pytest.fixture(scope="module")
def oinp() -> BeautifulSoup:
    """Return the OINP page."""
    return _parse("oinp.html")


@pytest.fixture(scope="module", params=sorted(PAGES))
def any_page(request: pytest.FixtureRequest) -> BeautifulSoup:
    """Return each page in turn, for checks that apply to every page."""
    return _parse(request.param)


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


def test_document_basics(any_page: BeautifulSoup) -> None:
    """Each page declares its language, encoding, viewport and a title naming the site."""
    html = _one(any_page, "html")
    assert html.get("lang") == "en"
    assert _one(any_page, "meta[charset]").get("charset") == "utf-8"
    assert "width=device-width" in str(_one(any_page, "meta[name=viewport]").get("content"))
    assert _one(any_page, "title").get_text(strip=True).endswith(SITE_NAME)


def test_page_has_landmarks_and_one_h1(any_page: BeautifulSoup) -> None:
    """The page has a header, a main region the skip link targets, a footer, and one h1."""
    _one(any_page, "header")
    main = _one(any_page, "main")
    _one(any_page, "footer")
    _one(any_page, "h1")
    skip_link = any_page.select("a")[0]
    assert skip_link.get("href") == f"#{main.get('id')}"


def test_header_says_the_site_is_unofficial(any_page: BeautifulSoup) -> None:
    """The header tells visitors this isn't a government site (frontend rules, "Look")."""
    assert "Unofficial" in _one(any_page, "header").get_text(" ", strip=True)


def test_header_has_a_copy_link_button(any_page: BeautifulSoup, css: str) -> None:
    """The header's "Copy link" button and its status line start as W10 says."""
    header = _one(any_page, "header")
    button = _one(header, "button#copy-link")
    assert button.get("type") == "button"
    assert button.get_text(strip=True) == "Copy link"
    # Unseen until share.js makes it work, so a page without JavaScript has no dead button.
    assert "is-pending" in button.get_attribute_list("class")
    assert "visibility: hidden" in _css_rule(css, ".share-button.is-pending")
    status = _one(header, "#copy-link-status")
    assert status.get("role") == "status"
    assert status.get_text(strip=True) == ""


def test_headings_never_skip_a_level(any_page: BeautifulSoup) -> None:
    """Each heading is at most one level below the one before it."""
    levels = [int(h.name[1]) for h in any_page.find_all(re.compile(r"^h[1-6]$"))]
    assert levels[0] == 1
    for before, after in zip(levels, levels[1:], strict=False):
        assert after <= before + 1, f"heading levels jump from h{before} to h{after}"


def test_element_ids_are_unique(any_page: BeautifulSoup) -> None:
    """No two elements share an id, so labels and ARIA references are unambiguous."""
    ids = [str(element["id"]) for element in any_page.find_all(id=True)]
    assert len(ids) == len(set(ids))


def test_aria_and_label_references_exist(any_page: BeautifulSoup) -> None:
    """Every id named by `for`, `aria-labelledby` or a fragment link exists on the page."""
    ids = {str(element["id"]) for element in any_page.find_all(id=True)}
    referenced = [str(label["for"]) for label in any_page.find_all("label", attrs={"for": True})]
    for element in any_page.find_all(attrs={"aria-labelledby": True}):
        referenced += str(element["aria-labelledby"]).split()
    referenced += [str(a["href"])[1:] for a in any_page.select("a[href^='#']")]
    assert set(referenced) <= ids


@pytest.mark.parametrize(("name", "section_id"), SECTIONS)
def test_each_section_starts_in_its_loading_state(name: str, section_id: str) -> None:
    """Each section is named by its h2 and shows a loading message until data arrives (W6)."""
    page = _parse(name)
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


def test_health_banner_starts_hidden(any_page: BeautifulSoup) -> None:
    """The stale-data banner is hidden until app.js finds out-of-date data, then alerts (W1)."""
    banner = _one(any_page, "#health-banner")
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


@pytest.mark.parametrize(
    ("name", "section_id"),
    [("index.html", "draws"), ("index.html", "news"), ("oinp.html", "oinp-draws")],
)
def test_lists_have_a_view_more_button(name: str, section_id: str) -> None:
    """Each long list has a "View more" button, hidden until its data shows (W2, W4, W8)."""
    page = _parse(name)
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


def test_pages_have_their_own_titles(page: BeautifulSoup, oinp: BeautifulSoup) -> None:
    """A tab or bookmark tells the two pages apart."""
    assert _one(page, "title").get_text(strip=True) == SITE_NAME
    assert _one(oinp, "title").get_text(strip=True) == f"OINP draws · {SITE_NAME}"


@pytest.mark.parametrize("name", sorted(PAGES))
def test_page_switch_links_both_pages_and_marks_this_one(name: str) -> None:
    """Both pages carry the "Express Entry | OINP" switch, which marks the current page (W8)."""
    switch = _one(_parse(name), "header nav[aria-label=Programs]")
    links = switch.select("a[href]")
    assert [link.get_text(strip=True) for link in links] == ["Express Entry", "OINP"]
    # Relative links keep working under the GitHub Pages subfolder.
    assert [str(link["href"]) for link in links] == ["./", "oinp.html"]
    files = ["index.html", "oinp.html"]
    assert all((SITE_DIR / file).is_file() for file in files)
    marked = [f for f, link in zip(files, links, strict=True) if link.get("aria-current") == "page"]
    assert marked == [name]


def test_pages_share_their_footer(page: BeautifulSoup, oinp: BeautifulSoup) -> None:
    """Both pages carry the same footer, so the disclaimer and sources never differ (W5)."""
    assert str(_one(page, "footer")) == str(_one(oinp, "footer"))


def test_oinp_loading_message_holds_the_table_space(oinp: BeautifulSoup, css: str) -> None:
    """While the OINP draws load, their message keeps the table's space (ARCHITECTURE D23)."""
    assert "section-oinp" in _one(oinp, "section#oinp-draws").get_attribute_list("class")
    assert "min-height: var(--oinp-reserve)" in _css_rule(css, ".section-oinp .state-loading")


def test_oinp_table_keeps_its_roles(oinp: BeautifulSoup) -> None:
    """The OINP table states its roles and name, which its phone layout could otherwise hide."""
    table = _one(oinp, "#oinp-draws table")
    assert table.get("role") == "table"
    assert table.get("aria-labelledby") == "oinp-caption"
    assert [group.get("role") for group in table.select("thead, tbody")] == ["rowgroup"] * 2
    assert _one(oinp, "#oinp-draws thead tr").get("role") == "row"
    assert {th.get("role") for th in table.select("thead th")} == {"columnheader"}
    render_js = OINP_RENDER_JS.read_text(encoding="utf-8")
    for role in ("row", "rowheader", "cell"):
        assert f'setAttribute("role", "{role}")' in render_js


def test_oinp_table_has_the_spec_columns(oinp: BeautifulSoup) -> None:
    """The OINP table has a caption without a number, and one column header per field (W8)."""
    table = _one(oinp, "#oinp-draws table")
    caption = _one(oinp, "#oinp-draws caption").get_text(strip=True)
    assert caption
    assert not re.search(r"\d", caption), '"View more" changes how many draws show'
    headers = table.select("thead th")
    assert [th.get_text(strip=True) for th in headers] == OINP_COLUMNS
    assert all(th.get("scope") == "col" for th in headers)
    _one(oinp, "tbody#oinp-rows")


def test_oinp_table_scrolls_inside_a_focusable_region(oinp: BeautifulSoup) -> None:
    """Keyboard users can focus and scroll the OINP table when it is wider than the screen."""
    wrapper = _one(oinp, "#oinp-draws table").parent
    assert wrapper is not None
    assert wrapper.get("role") == "region"
    assert wrapper.get("tabindex") == "0"
    assert wrapper.has_attr("aria-labelledby")


def test_oinp_section_links_to_ontarios_updates(oinp: BeautifulSoup) -> None:
    """The OINP section links to ontario.ca, and oinp-render.js knows the link (W8)."""
    link = _one(oinp, "#oinp-source-link")
    assert link.find_parent("section") is _one(oinp, "section#oinp-draws")
    assert urlparse(str(link["href"])).hostname == "www.ontario.ca"
    assert 'sourceLink: "oinp-source-link"' in OINP_RENDER_JS.read_text(encoding="utf-8")


def _series_ids(script: Path, name: str) -> list[str]:
    """Return the ids in a script's list of chart series, such as GROUPS, in colour order."""
    source = script.read_text(encoding="utf-8")
    series = re.search(rf"{name} = Object\.freeze\(\[(?P<body>.*?)\n?\]\);", source, re.DOTALL)
    assert series is not None
    return re.findall(r'id: "(\w+)"', series["body"])


def _group_ids() -> list[str]:
    """Return the program group ids in insights.js, in their colour order."""
    return _series_ids(INSIGHTS_JS, "GROUPS")


@pytest.mark.parametrize(
    ("script", "name"), [(INSIGHTS_JS, "GROUPS"), (OINP_INSIGHTS_JS, "DRAW_TYPES")]
)
def test_every_chart_series_has_a_colour(css: str, script: Path, name: str) -> None:
    """Each program group and OINP draw type has a colour rule, in order from the series tokens."""
    series = _series_ids(script, name)
    assert len(series) == len(set(series)) > 1
    for slot, group in enumerate(series, start=1):
        rule = re.search(rf"\.group-{group}\s*\{{\s*color:\s*var\(--([\w-]+)\);", css)
        assert rule is not None, f"no .group-{group} rule"
        assert rule[1] == f"color-series-{slot}", f"{group} should use series colour {slot}"


def test_every_chart_has_a_summary_and_a_table_view(any_page: BeautifulSoup) -> None:
    """Each chart has a one-sentence summary and a focusable "Show as table" view (W7, W9)."""
    charts = any_page.select("figure.chart")
    assert charts
    for chart in charts:
        _one(chart, ".chart-plot")
        assert _one(chart, "figcaption").get("class") == ["chart-summary"]
        assert _one(chart, "details.table-view summary").get_text(strip=True) == "Show as table"
        table = _one(chart, "details.table-view .table-scroll")
        assert table.get("role") == "region"
        assert table.get("tabindex") == "0"
        assert table.has_attr("aria-label")


def test_oinp_stream_choices_match_the_dashboard(oinp: BeautifulSoup) -> None:
    """The trend offers every stream oinp-data.js names, in order, with the default chosen (W9)."""
    radios = oinp.select("#oinp-trend-controls input[type=radio][name=stream]")
    streams = re.search(
        r"STREAMS = Object\.freeze\(\{(?P<body>.*?)\}\);",
        OINP_DATA_JS.read_text(encoding="utf-8"),
        re.DOTALL,
    )
    assert streams is not None
    assert [str(radio["value"]) for radio in radios] == re.findall(r'"([\w-]+)":', streams["body"])
    default = re.search(
        r'DEFAULT_STREAM = "([\w-]+)";', OINP_DASHBOARD_JS.read_text(encoding="utf-8")
    )
    assert default is not None
    assert [str(radio["value"]) for radio in radios if radio.has_attr("checked")] == [default[1]]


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


def test_every_control_has_a_label(any_page: BeautifulSoup) -> None:
    """Every form control has an accessible name, and every fieldset has a legend (§6)."""
    controls = any_page.find_all(FORM_CONTROLS)
    assert controls
    unlabelled = [str(c) for c in controls if not _has_accessible_name(any_page, c)]
    assert unlabelled == []
    for fieldset in any_page.find_all("fieldset"):
        legend = fieldset.find("legend")
        assert legend is not None
        assert legend.get_text(strip=True)


def test_footer_shows_the_disclaimer(any_page: BeautifulSoup) -> None:
    """The footer carries the exact disclaimer from W5."""
    footer = _one(any_page, "footer")
    assert DISCLAIMER in footer.get_text(" ", strip=True)


def test_footer_lists_data_sources(any_page: BeautifulSoup) -> None:
    """The footer links to the official sources the data comes from (W5)."""
    links = any_page.select("footer .source-list a[href]")
    assert links
    for link in links:
        assert urlparse(str(link["href"])).scheme == "https"
        assert link.get_text(strip=True)


def test_external_links_use_https(any_page: BeautifulSoup) -> None:
    """Every absolute link on the page uses https."""
    for link in any_page.select("a[href]"):
        href = str(link["href"])
        if urlparse(href).scheme:
            assert href.startswith("https://"), href


def test_page_loads_only_its_own_files(any_page: BeautifulSoup) -> None:
    """Scripts and styles are local files, never inline or from another site (§6)."""
    assert any_page.find("style") is None
    assert any_page.find(attrs={"style": True}) is None
    for script in any_page.find_all("script"):
        src = script.get("src")
        assert src is not None, "inline scripts are blocked by the CSP"
        assert not urlparse(str(src)).scheme
        assert (SITE_DIR / str(src)).is_file()
    stylesheets = any_page.select("link[rel=stylesheet]")
    assert stylesheets
    for stylesheet in stylesheets:
        href = str(stylesheet["href"])
        assert not urlparse(href).scheme
        assert not href.startswith("/"), "absolute paths break under the GitHub Pages subfolder"
        assert (SITE_DIR / href).is_file()


@pytest.mark.parametrize(("name", "entry"), PAGES.items())
def test_every_imported_module_is_preloaded(name: str, entry: str) -> None:
    """Each page preloads exactly the modules its entry imports, so they download at once."""
    page = _parse(name)
    assert _one(page, "script[type=module]").get("src") == f"assets/{entry}"
    preloaded = [str(link["href"]) for link in page.select("link[rel=modulepreload]")]
    assert len(preloaded) == len(set(preloaded))
    assert {href.removeprefix("assets/") for href in preloaded} == _imported_modules(entry)


def test_footer_links_are_tall_enough_to_tap(css: str) -> None:
    """The stacked source links get padding, so they are at least 24 px apart (WCAG 2.5.8)."""
    rule = _css_rule(css, ".source-list a")
    assert "display: inline-block" in rule, "padding only adds height to an inline-block link"
    assert "padding: var(--space-1) 0" in rule


def test_icons_are_local_files_of_their_stated_size(any_page: BeautifulSoup) -> None:
    """The favicons and home-screen icon are the site's own files, so the CSP allows them."""
    icons = any_page.select("link[rel~=icon], link[rel~=apple-touch-icon]")
    types = {str(icon.get("type", "")) for icon in icons}
    assert {"image/svg+xml", "image/png"} <= types
    assert any_page.select("link[rel~=apple-touch-icon]")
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


def test_content_security_policy_allows_only_this_site(any_page: BeautifulSoup) -> None:
    """The CSP blocks third-party and inline scripts, so injected feed text can't run."""
    meta = _one(any_page, "meta[http-equiv=Content-Security-Policy]")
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
