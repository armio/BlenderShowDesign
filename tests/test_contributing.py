"""The instructions for contributors keep up with the code."""

import json
import re
import tomllib
from pathlib import Path

import pytest
import yaml

from bsd_library import load
from bsd_library.geometry import generate, size_errors
from bsd_library.props import OTHER_KIND_FIELDS
from bsd_library.validate import _PRODUCT_FACTS, _SERIES_FACTS, validate

ROOT = Path(__file__).parents[1]
REFERENCE = ROOT / "docs/catalog-format.md"
FORMS = sorted(p for p in (ROOT / ".github/ISSUE_TEMPLATE").glob("*.yml") if p.name != "config.yml")
PAGES = [ROOT / "CONTRIBUTING.md", REFERENCE, ROOT / "README.md", ROOT / "docs/roadmap.md",
         ROOT / ".github/pull_request_template.md",
         *sorted((ROOT / ".github/ISSUE_TEMPLATE").glob("*.yml"))]
# A link to a file of this repository by its address on the default branch.
_ON_GITHUB = "https://github.com/armio/BlenderShowDesign/blob/main/"
# The labels that exist in the repository.
_LABELS = {"bug", "enhancement", "documentation", "question", "good first issue", "help wanted"}


def _loader_keys(monkeypatch) -> dict[str, set[str]]:
    """The keys the loader looks for, by the heading of the reference that lists them.

    Every table the loader reads notes each key it asks for, so that a new key of
    the loader shows here. The probe holds one of each table, so that all are read.
    """
    asked: dict[str, set[str]] = {}

    class Noting(dict):
        def __init__(self, data, heading):
            super().__init__(data)
            self.keys_asked = asked.setdefault(heading, set())

        def __contains__(self, key):
            self.keys_asked.add(key)
            return super().__contains__(key)

        def pop(self, key, *default):
            self.keys_asked.add(key)
            return super().pop(key, *default)

        def __delitem__(self, key):
            self.keys_asked.add(key)
            super().__delitem__(key)

    start = load._Table.__init__

    def noting_start(table, data, file, owner=None, path="", label=""):
        start(table, data, file, owner, path, label)
        if path in ("size.", "extent."):
            return  # Its keys are axes and faces, which the reference names in a row.
        if path == "load_document.":
            heading = "load_document"
        elif path:
            heading = "A quantity"
        elif label:
            heading = "`[[source]]`"
        elif owner is None:
            heading = "The file"
        else:
            heading = "`[[product]]`" if owner.count(".") == 2 else "`[series]`"
        table.rest = Noting(table.rest, heading)

    monkeypatch.setattr(load._Table, "__init__", noting_start)
    probe = {
        "schema": 1,
        "series": {"id": "test.probe", "width": {"mm": 1}, "load_document": {}},
        "source": [{}],
        "product": [{
            "id": "test.probe.one", "length": {"mm": 1}, "weight": {"kg": 1}, "power": {"w": 1},
            "size": {"x": {"mm": 1}}, "extent": {"+x": {"mm": 1}},
        }],
    }
    load._read_file(load._File("probe.toml"), probe, [], [])
    # A quantity asks only for the value of its own unit.
    asked["A quantity"] |= set(load._UNITS)
    return asked


def _reference_keys() -> dict[str, set[str]]:
    """The first column of every table headed "Key", by the heading above it."""
    keys: dict[str, set[str]] = {}
    heading, in_table = None, False
    for line in REFERENCE.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            heading = line[3:]
        if line.startswith("| Key |"):
            in_table = True
        elif not line.startswith("|"):
            in_table = False
        elif in_table and not line.startswith("|-"):
            named = re.fullmatch(r"`([^`]+)`", line.split("|")[1].strip())
            assert named, f"a key must stand as code: {line}"
            keys.setdefault(heading, set()).add(named[1])
    return keys


def test_reference_lists_the_keys_the_loader_reads(monkeypatch):
    asked = _loader_keys(monkeypatch)
    # This table has a row, not a table of its own, and the row shows its keys in an example.
    (row,) = [line for line in REFERENCE.read_text(encoding="utf-8").splitlines()
              if line.startswith("| `load_document` |")]
    for key in asked.pop("load_document"):
        assert f"{key} = " in row

    assert _reference_keys() == asked


def test_reference_names_the_axes_and_faces():
    text = REFERENCE.read_text(encoding="utf-8")
    for name in (*(f"`{face}`" for face in load._FACES), *(f"{axis} = " for axis in load._AXES)):
        assert name in text


def _names_between(start: str, end: str) -> set[str]:
    """The names written as code in the reference after the words `start` and before the words `end`."""
    text = " ".join(REFERENCE.read_text(encoding="utf-8").split())
    return set(re.findall(r"`([a-z_0-9]+)`", text.split(start)[1].split(end)[0]))


def test_reference_lists_every_name_that_a_junction_and_not_published_know():
    assert _names_between("A junction may not have", "**") == set(OTHER_KIND_FIELDS["junction"])
    products = _names_between("The names a product may list in either are", "A series may list")
    assert products == set(_PRODUCT_FACTS)
    # A series may list any name of the list above, so its own list need not repeat one.
    series = _names_between("records, and", "A listed name ends a warning")
    assert set(_SERIES_FACTS) - products <= series <= set(_SERIES_FACTS)


def test_starter_file_passes_as_it_stands(tmp_path):
    text = REFERENCE.read_text(encoding="utf-8").split("## Starter file")[1]
    starter = re.search(r"^```toml\n(.*?)^```", text, re.MULTILINE | re.DOTALL)[1]
    series = tomllib.loads(starter)["series"]
    path = tmp_path / series["category"] / series["brand_id"] / f"{series['id'].split('.')[1]}.toml"
    path.parent.mkdir(parents=True)
    path.write_text(starter, encoding="utf-8")
    # The path the reference tells a reader to save it under.
    assert f"catalog/{path.relative_to(tmp_path).as_posix()}" in text

    catalog = load.load_catalog(tmp_path)

    assert validate(catalog) == []
    assert [product.kind for product in catalog.products] == ["straight"]
    assert size_errors(generate(catalog.products[0])) == []


def _anchors(page: Path) -> set[str]:
    """The anchors GitHub gives the headings of a Markdown page."""
    # A "#" in a block of code starts a comment, not a heading.
    text = re.sub(r"^```.*?^```", "", page.read_text(encoding="utf-8"), flags=re.MULTILINE | re.DOTALL)
    return {re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")
            for heading in re.findall(r"^#+ (.+)$", text, re.MULTILINE)}


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_relative_links_lead_to_files(page):
    text = page.read_text(encoding="utf-8")
    targets = re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(rf"{re.escape(_ON_GITHUB)}[^\s)>\"]+", text)
    for target in targets:
        if target.startswith(_ON_GITHUB):
            name, _, anchor = target.removeprefix(_ON_GITHUB).partition("#")
            path = ROOT / name
        elif re.match(r"[a-z]+:", target):
            continue
        else:
            name, _, anchor = target.partition("#")
            path = page.parent / name if name else page
        assert path.exists(), f"{page.name}: {target} leads nowhere"
        if anchor:
            assert anchor in _anchors(path), f"{page.name}: {target} names no heading"
    for form in re.findall(r"issues/new\?template=([\w.-]+)", text):
        assert (ROOT / ".github/ISSUE_TEMPLATE" / form).exists(), f"{page.name}: no issue form {form}"


@pytest.mark.parametrize("form", FORMS, ids=lambda form: form.name)
def test_issue_form_uses_what_github_knows(form):
    # Read as lines: a parser takes a key that stands twice without a word.
    text = form.read_text(encoding="utf-8")
    labels = json.loads(re.search(r"^labels: (\[.*\])$", text, re.MULTILINE)[1])
    assert labels and set(labels) <= _LABELS
    types = re.findall(r"^  - type: (.+)$", text, re.MULTILINE)
    assert types and set(types) <= {"markdown", "input", "textarea", "dropdown", "checkboxes"}
    ids = re.findall(r"^    id: (.+)$", text, re.MULTILINE)
    assert len(ids) == len(set(ids)) == len(types) - types.count("markdown")


@pytest.mark.parametrize("form", FORMS, ids=lambda form: form.name)
def test_issue_form_parses(form):
    data = yaml.safe_load(form.read_text(encoding="utf-8"))
    assert data["name"] and data["description"] and data["body"]
    assert set(data["labels"]) <= _LABELS
    ids = [item["id"] for item in data["body"] if item["type"] != "markdown"]
    assert len(ids) == len(set(ids))
    assert all(item["attributes"]["label"] for item in data["body"] if item["type"] != "markdown")
    for item in data["body"]:
        # A misspelt key is taken without a word, and the field is then not required.
        if "validations" in item:
            assert set(item["validations"]) == {"required"} and isinstance(item["validations"]["required"], bool)
        if item["type"] == "dropdown":
            options = item["attributes"]["options"]
            assert options and all(isinstance(option, str) for option in options)


def test_issue_form_chooser_parses():
    data = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE/config.yml").read_text(encoding="utf-8"))
    assert data["blank_issues_enabled"] is True
    assert data["contact_links"]
    for link in data["contact_links"]:
        assert set(link) == {"name", "url", "about"} and all(link.values())


def test_the_task_list_is_the_one_the_claim_script_goes_by():
    script = (ROOT / "tools/claim.py").read_text(encoding="utf-8")
    query = re.search(r"/issues\?q=(\S+)\"$", script, re.MULTILINE)[1]
    free = f"https://github.com/armio/BlenderShowDesign/issues?q={query}"
    taken = free.replace("no%3Aassignee", "assignee%3A*")
    # Each address as a whole: one with a longer ending would hold the right one too.
    for page, wanted in (("CONTRIBUTING.md", {free, taken}), ("README.md", {free}),
                         (".github/ISSUE_TEMPLATE/config.yml", {free})):
        text = (ROOT / page).read_text(encoding="utf-8")
        assert set(re.findall(r"https://[^\s)>\"]+/issues\?q=[^\s)>\"]+", text)) == wanted, page
    guide = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    for word in ("`/claim`", "`/release`", "`task`", "30 days"):
        assert word in guide.split("## Take a task")[1].split("\n## ")[0]
        assert word.strip("`") in script
