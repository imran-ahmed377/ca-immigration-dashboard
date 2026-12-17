"""Static checks on the website's JavaScript modules in `site/assets/`.

The project has no JavaScript test runner, so these tests read the modules as text. They
enforce the frontend rules that can be checked without a browser: no HTML injection
sinks, JSDoc on every function, relative imports, and ids and classes that exist in the
page and stylesheet. Rendering is checked by loading the page in a browser.
"""

import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

SITE_DIR = Path(__file__).parents[1] / "site"
ASSETS_DIR = SITE_DIR / "assets"
STYLES_CSS = ASSETS_DIR / "styles.css"
# Each page and the module that fills it.
PAGES = {"index.html": "app.js", "oinp.html": "oinp-app.js"}

SCRIPTS = sorted(ASSETS_DIR.glob("*.js"))
SCRIPT_IDS = [script.name for script in SCRIPTS]

# Ways to turn a string into markup or code. Feed text is untrusted (CLAUDE.md hard rules).
UNSAFE_SINKS = re.compile(
    r"\.innerHTML\b|\.outerHTML\b|insertAdjacentHTML|document\.write|\beval\s*\("
    r"|\bnew\s+Function\b|setAttribute\(\s*[\"']on|\.srcdoc\b|createContextualFragment"
)
# The CSP (style-src 'self') silently blocks style attributes. Scripts set styles through
# CSSOM properties such as `node.style.width`, which it allows.
STYLE_ATTRIBUTE = re.compile(r"setAttribute\(\s*[\"']style[\"']|\.style\.cssText\b")
DECLARATION = re.compile(
    r"^(?:export\s+)?(?:async\s+)?(?P<kind>function|class)\s+(?P<name>\w+)\s*(?P<params>\([^)]*\))?",
    re.MULTILINE,
)
JSDOC_BEFORE = re.compile(r"/\*\*(?:(?!\*/).)*\*/\s*$", re.DOTALL)
IMPORT_SOURCE = re.compile(r"^\s*(?:import|export)\b[^;]*?\bfrom\s+\"([^\"]+)\"", re.MULTILINE)
ID_OBJECT = re.compile(
    r"const (?:IDS|SECTIONS) = Object\.freeze\(\{(?P<body>.*?)\n\}\);", re.DOTALL
)
# A single section's ids written on one line, as in oinp-render.js.
SECTION_OBJECT = re.compile(r"const SECTION = Object\.freeze\(\{(?P<body>[^}]*)\}\);")
STRING_LITERAL = re.compile(r"\"([^\"]*)\"")
# element("tag", "class", ...), svgElement(...) and cell(content, "class") are the helpers
# in dom.js and render.js. A template string's fixed start counts too, such as the
# "legend-swatch" in `legend-swatch group-${id}`.
CLASS_USES = re.compile(
    r"\b(?:element|svgElement)\(\s*\"\w+\"\s*,\s*\"([\w -]+)\""
    r"|\b(?:element|svgElement)\(\s*\"\w+\"\s*,\s*`([\w -]*)\$\{"
    r"|\bcell\((?:[^,()]|\([^()]*\))+,\s*\"([\w-]+)\"\)"
    r"|\blinkOrText\([^()]*,\s*\"([\w-]+)\"\)"
    r"|classList\.\w+\(\s*\"([\w-]+)\"|className = \"([\w-]+)\""
)


def _source(script: Path) -> str:
    """Read a module's text."""
    return script.read_text(encoding="utf-8")


def _jsdoc_before(source: str, position: int) -> str | None:
    """Return the JSDoc block that ends right before `position`, if there is one."""
    match = JSDOC_BEFORE.search(source[:position])
    return match.group(0) if match else None


def _parameter_names(params: str) -> list[str]:
    """Return the parameter names in a `(a, b = 1, ...rest)` list."""
    inner = params.strip("()")
    names = [part.split("=")[0].strip().removeprefix("...") for part in inner.split(",")]
    return [name for name in names if name]


def _modules(entry: str) -> list[Path]:
    """Return a page's entry module and every module it imports, directly or not."""
    found = {entry}
    todo = [entry]
    while todo:
        for source in IMPORT_SOURCE.findall(_source(ASSETS_DIR / todo.pop())):
            name = source.removeprefix("./")
            if name not in found:
                found.add(name)
                todo.append(name)
    return [ASSETS_DIR / name for name in sorted(found)]


def test_there_are_scripts() -> None:
    """The glob finds the modules, so the parametrized tests below aren't empty."""
    assert set(PAGES.values()) <= set(SCRIPT_IDS)


@pytest.mark.parametrize(("name", "entry"), PAGES.items())
def test_page_loads_the_entry_module_as_a_module(name: str, entry: str) -> None:
    """Each page loads its entry module as an ES module, the only script it loads."""
    page = BeautifulSoup((SITE_DIR / name).read_text(encoding="utf-8"), "html.parser")
    scripts = page.find_all("script")
    assert [(s.get("src"), s.get("type")) for s in scripts] == [(f"assets/{entry}", "module")]


@pytest.mark.parametrize("script", SCRIPTS, ids=SCRIPT_IDS)
def test_module_starts_with_a_header_comment(script: Path) -> None:
    """Every module opens with a comment that explains its purpose."""
    assert _source(script).startswith("/**\n")


@pytest.mark.parametrize("script", SCRIPTS, ids=SCRIPT_IDS)
def test_module_never_parses_text_as_html(script: Path) -> None:
    """No module uses innerHTML or any other way to run untrusted text as markup or code."""
    assert UNSAFE_SINKS.findall(_source(script)) == []


@pytest.mark.parametrize("script", SCRIPTS, ids=SCRIPT_IDS)
def test_module_never_sets_a_style_attribute(script: Path) -> None:
    """No module writes a style attribute, which the CSP would silently ignore."""
    assert STYLE_ATTRIBUTE.findall(_source(script)) == []


@pytest.mark.parametrize("script", SCRIPTS, ids=SCRIPT_IDS)
def test_module_has_no_debug_logging(script: Path) -> None:
    """Only warnings and errors reach the console, so it stays readable."""
    assert "console.log" not in _source(script)


@pytest.mark.parametrize("script", SCRIPTS, ids=SCRIPT_IDS)
def test_every_function_has_jsdoc_with_params_and_returns(script: Path) -> None:
    """Every function documents each parameter and its return type (frontend rules)."""
    source = _source(script)
    # An entry module may only list its data files, with no function of its own.
    for found in DECLARATION.finditer(source):
        doc = _jsdoc_before(source, found.start())
        assert doc is not None, f"{found['name']} has no JSDoc comment"
        if found["kind"] == "class":
            continue
        for name in _parameter_names(found["params"]):
            assert re.search(rf"@param \{{[^}}]+\}} \[?{name}\b", doc), f"{found['name']}: {name}"
        assert "@returns {" in doc, f"{found['name']} has no @returns"


@pytest.mark.parametrize("script", SCRIPTS, ids=SCRIPT_IDS)
def test_imports_are_relative_and_exist(script: Path) -> None:
    """Modules import only each other, by relative path, so there is no CDN or build step."""
    for source in IMPORT_SOURCE.findall(_source(script)):
        assert source.startswith("./"), source
        assert (script.parent / source).is_file(), source


@pytest.mark.parametrize(("name", "entry"), PAGES.items())
def test_element_ids_used_by_scripts_exist_in_the_page(name: str, entry: str) -> None:
    """Every id the page's modules look up is on the page, so no section fails to render."""
    page = BeautifulSoup((SITE_DIR / name).read_text(encoding="utf-8"), "html.parser")
    page_ids = {str(element["id"]) for element in page.find_all(id=True)}
    used: set[str] = set()
    for script in _modules(entry):
        source = _source(script)
        used.update(re.findall(r"getElementById\(\s*\"([\w-]+)\"", source))
        for block in ID_OBJECT.finditer(source):
            used.update(STRING_LITERAL.findall(block["body"]))
        # A section's ids, such as { state: "oinp-draws-state", content: "oinp-table-wrap" }.
        for block in SECTION_OBJECT.finditer(source):
            used.update(STRING_LITERAL.findall(block["body"]))
    assert used, "no ids found; has the IDS object been renamed?"
    assert used <= page_ids, f"missing from {name}: {sorted(used - page_ids)}"


def test_jsdoc_check_finds_functions() -> None:
    """The JSDoc check reads declarations, so a module with functions isn't skipped."""
    assert len(list(DECLARATION.finditer(_source(ASSETS_DIR / "render.js")))) > 1


def test_css_classes_used_by_scripts_exist_in_the_stylesheet() -> None:
    """Every class the scripts add has a rule in styles.css."""
    css = STYLES_CSS.read_text(encoding="utf-8")
    used = {
        name
        for script in SCRIPTS
        for groups in CLASS_USES.findall(_source(script))
        for value in groups
        for name in value.split()
        # A name ending in "-" is completed by the template, such as "group-${id}".
        if not name.endswith("-")
    }
    assert used, "no classes found; has the element() helper been renamed?"
    missing = sorted(name for name in used if not re.search(rf"\.{name}\b", css))
    assert missing == []


def test_parameter_names_handles_defaults_and_rest() -> None:
    """The JSDoc check reads plain, default, and rest parameters correctly."""
    assert _parameter_names("()") == []
    assert _parameter_names("(a, b = 1, ...rest)") == ["a", "b", "rest"]
