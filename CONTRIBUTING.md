# Contributing

Help is welcome from anyone who knows stage gear.

## Which way fits you

| You want to | Do this | You need |
|-------------|---------|----------|
| report a wrong figure | [fill in the form](https://github.com/armio/BlenderShowDesign/issues/new?template=wrong-figure.yml) | a GitHub account |
| ask for a product or series | [fill in the form](https://github.com/armio/BlenderShowDesign/issues/new?template=gear-request.yml) | a GitHub account |
| add or correct a record | [Add a series](#add-a-series) or [Correct a record](#correct-a-record) | a GitHub account; to run the checks yourself, git and Python |
| change the add-on or the tooling | [Change the code](#change-the-code) | git, Python and Blender's Python module |

For a fault in the add-on or the tooling, use
[this form](https://github.com/armio/BlenderShowDesign/issues/new?template=problem.yml).

## Rules on facts and sources

Check your record against this list.

- Every fact is one the maker publishes. Each has its source: document, edition,
  page, address and the day you read it.
- The SI value stands beside the figure exactly as published.
- What the maker does not publish is listed as not published. What you had to
  measure from a drawing or picture is marked estimated, with its basis.
- Nothing of the maker's is copied into the repository: no sentence, drawing,
  picture, logo, CAD file or GDTF file. Facts are free to use. Files and wording
  are not.
- No allowable-load figure, ever. The record names the document that holds the
  load tables, and no more.
- Nothing is called safe or approved for rigging.
- No private stock lists, prices or client data.
- A product ID is `brand.series.model`, in lowercase. It is never renamed or
  reused.
- A product you enter is a `draft`, with a reason. `checked` means that a second
  reader has held every figure against the source. Only the owner sets
  `approved`, after looking at the contact sheet. Do not edit
  `catalog/approved.json`.
- You may use any tool to prepare a contribution. Before you open the pull
  request, you have looked at every figure in the source yourself.

## Add a series

Brands are worked through by popularity, one series at a time; the order is in
[catalog/rankings.toml](catalog/rankings.toml). You may offer any series. Only
box truss gets a model today, so for other gear, ask with the form first.

The example below adds an invented series, `example.sq333`. Use your own names.

### 1. Set up, once

You need [git](https://git-scm.com/) and Python 3.13. This is enough to enter
and check records. It does not need Blender.

Fork the repository on GitHub with the **Fork** button. Then, with your GitHub
name in place of `YOUR-NAME`:

```sh
git clone https://github.com/YOUR-NAME/BlenderShowDesign.git
cd BlenderShowDesign
python3 -m venv .venv
.venv/bin/python -m pip install -e .
git checkout -b add-example-sq333
```

The commands here are for Linux and macOS. On Windows, type
`.venv\Scripts\python` where you see `.venv/bin/python`.

### 2. Find the maker's documents

Use the maker's own public data sheets, manuals and product pages. For each,
note the title, the edition, the address and the day you read it. Do not save
them into the repository.

### 3. Write the file

Make `catalog/truss/example/sq333.toml`: the category, then the brand, then the
series. Copy the
[starter file](docs/catalog-format.md#starter-file) into it and enter the facts.
The same page explains every key.

### 4. Check it

```sh
.venv/bin/python -m bsd_library validate
```

When all is well it prints nothing. Otherwise each line names the file, the ID,
and what is wrong. Fix every `error`. Fix each `warning` too, or say in the pull
request why it stays.

### 5. Draw the contact sheet

This step needs Blender's Python module, `bpy`. It takes about 1 GB.

```sh
.venv/bin/python -m pip install "bpy==5.3.1"
.venv/bin/python -m bsd_library contact-sheet --out docs/contact-sheets --series example.sq333
```

It prints `wrote docs/contact-sheets/truss/example/sq333.svg`. A line that
starts with `skipped` names a piece that got no model, and why. On Linux the
module may need system libraries; the list is in
[ci.yml](.github/workflows/ci.yml).

Open the file in a web browser. Compare each piece with the maker's document:
the figures, the sides that connect, the bracing, and what is marked estimated.

If you cannot run this step, say so in the pull request. A maintainer draws the
sheet.

### 6. Update the coverage page

```sh
.venv/bin/python -m bsd_library coverage --out docs/coverage.md
```

It prints `wrote docs/coverage.md`.

### 7. Open the pull request

```sh
git add catalog/truss/example/sq333.toml docs/coverage.md docs/contact-sheets/truss/example/sq333.svg
git commit -m "Add the Example Maker Square 333 series"
git push -u origin add-example-sq333
```

Leave out the last file of `git add` if you did not draw the sheet. Then open a
pull request from your branch on GitHub and fill in the text it offers.

### Without installing anything

You can also write or edit a record in the browser on GitHub, and let the pull
request run the checks. In your fork, make or open the file, commit to a new
branch and open a pull request. You cannot draw the sheet or write the coverage
page there. If the check says that `docs/coverage.md` differs from the generated
page, say in the pull request that you work in the browser. A maintainer writes
the page.

## Correct a record

If you only want to report it, use
[the form](https://github.com/armio/BlenderShowDesign/issues/new?template=wrong-figure.yml).

To fix it yourself, work as above: change the file, run `validate`, draw the
sheet, update the coverage page, open a pull request. Say which document shows
the right figure.

A product that is `checked` goes back to `draft`, with a `status_reason`,
because the new figure has had no second reader.

### A product that is approved

The owner approved the record as it was. After a change, `validate` says:

```
error: changed since it was approved at revision 1: raise rev and set status to draft
```

For each product it names:

1. Raise `rev` by one.
2. Set `status = "draft"`.
3. Add `status_reason`, for example `"weight corrected, waiting for a second reader"`.

`validate` then prints nothing. Write the coverage page again. Do not edit
`catalog/approved.json` and do not run `approve`. The product stays out of
releases until it is checked and the owner approves it again.

If you raise `rev` and leave `approved`, `validate` says
`approved but not recorded`. Set it to `draft`.

A change to a fact of the series, or to a source, changes every product that
rests on it, and `validate` names them all. If the right figure is in a newer
document, add it as a new `[[source]]` with its own `key` and leave the old one
as it is. Then only the figures you move to it change.

A product that is no longer sold gets `discontinued = true`, in the same way. A
product is never deleted or renamed once approved.

## Change the code

Open an issue first if the change is large.

You need git, [uv](https://docs.astral.sh/uv/) and bash, which runs the scripts
in `tools/`. Each of the two environments takes about 1 GB.

```sh
tools/setup_venvs.sh   # create .venv-bl52 and .venv-bl53
tools/test.sh          # run the tests on both Blender versions
```

- Write the test first. See it fail, then make it pass.
- Both Blender versions, 5.2 LTS and 5.3, must pass.
- Tests use invented products (`test.*`, `other.*`) and invented figures. No
  real maker's figure goes into a test.
- Add no dependency. The add-on uses only Python's standard library and what
  Blender brings, and the tooling lists no dependencies in `pyproject.toml`.
- `addon/bsd_gear/core/props.py` is a copy of `src/bsd_library/props.py`. Change
  both alike; a test compares them.
- A new key in a record goes into
  [docs/catalog-format.md](docs/catalog-format.md) too; a test compares them.

## What happens to a pull request

1. The checks run: the tests on both Blender versions, `validate`, the coverage
   page and a trial build. If this is your first contribution, a maintainer may
   have to start them.
2. A second reader holds every figure against the source. A product that passes
   becomes `checked`.
3. The owner looks at the contact sheet.
4. The owner approves the products that are right, and records them.
5. Approved products are in the next release.

No time is promised for any of these steps.

## Licences

Code is GPL-3.0-or-later. Catalog data and generated assets are CC0-1.0. What
you contribute is offered under the licence of the part it changes. See
[NOTICE.md](NOTICE.md).
