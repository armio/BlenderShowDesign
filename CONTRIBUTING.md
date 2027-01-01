# Contributing

Help is welcome from anyone who knows stage gear.

## Which way fits you

| You want to | Do this | You need |
|-------------|---------|----------|
| take a task from the list | [Take a task](#take-a-task) | a GitHub account, and what the task needs |
| report a wrong figure or model shape | [fill in the form](https://github.com/armio/BlenderShowDesign/issues/new?template=wrong-figure.yml) | a GitHub account |
| ask for a product or series | [fill in the form](https://github.com/armio/BlenderShowDesign/issues/new?template=gear-request.yml) | a GitHub account |
| add or correct a record | [Add a series](#add-a-series) or [Correct a record](#correct-a-record) | a GitHub account; to run the checks yourself, git and Python |
| change the add-on or the tooling | [Change the code](#change-the-code) | git, uv and bash |

For a fault in the add-on or the tooling, use
[this form](https://github.com/armio/BlenderShowDesign/issues/new?template=problem.yml).

## Take a task

The task list shows who is working on what, so that no work is done twice. Look
there before you start.

- [Free tasks](https://github.com/armio/BlenderShowDesign/issues?q=is%3Aissue+is%3Aopen+label%3Atask+no%3Aassignee)
- [Tasks somebody is working on](https://github.com/armio/BlenderShowDesign/issues?q=is%3Aissue+is%3Aopen+label%3Atask+assignee%3A*)

To take a free task, write a comment on it with `/claim` on a line of its own.
The task is then assigned to you, and the list shows your name on it. If somebody
has it already, the reply says who.

- Take one or two tasks at a time.
- Open a draft pull request early, and write `Closes #` and the number of the
  task in it. Others can see how far you are, and the task closes when the pull
  request is merged.
- To give a task back, write a comment with `/release` on a line of its own. You
  need no reason.
- A claim does not end by itself. If nothing has been heard for 30 days, ask on
  the task. A maintainer can then free it.

If what you want to do is not on the list:

- For a series, go to
  [Before you start](#before-you-start-see-that-nobody-else-is-at-it).
- For a wrong record, go to [Correct a record](#correct-a-record).
- For anything else, search the
  [open issues](https://github.com/armio/BlenderShowDesign/issues), then open
  [an empty issue](https://github.com/armio/BlenderShowDesign/issues/new). Say
  that you want to do it yourself. When a maintainer has added the label `task`,
  look whether your name stands under **Assignees**. If it does not, write
  `/claim`. Until you do, the list shows the task as free.

For a spelling mistake in a page, you can open a pull request at once.

For maintainers: an issue becomes a task with the label `task`. If its writer
has said that they are doing it, assign it to them in the same step. To free a
task, remove its assignee.

## Rules on facts and sources

Check your record against this list.

- Every fact is one the maker publishes. Each has its source: document, edition,
  page, address and the day you read it.
- The SI value stands beside the figure exactly as published; for commas, points
  and spaces in it, see [the format](docs/catalog-format.md#a-quantity).
- What the maker does not publish is listed as not published. What you had to
  measure from a drawing or picture is marked estimated, with its basis. A
  weight is never measured or guessed. Only where the maker prints a weight per
  length and no total, a straight may carry the
  [worked out weight](docs/catalog-format.md#a-quantity), marked as estimated.
- Nothing of the maker's is copied into the repository: no sentence, drawing,
  picture, logo, CAD file or GDTF file. Facts are free to use. Files and wording
  are not. The repository holds no photographs, your own included.
- No allowable-load figure, ever. The record names the document that holds the
  load tables, and no more.
- Nothing is called safe or approved for rigging.
- No private stock lists, prices or client data.
- A product ID is `brand.series.model`, in lowercase. It is never renamed or
  reused.
- A product you enter is a `draft`, with a reason. `checked` means that a second
  reader has verified the figures and [model accuracy](#model-accuracy).
  Only the owner sets
  `approved`, after looking at the contact sheet. Do not edit
  `catalog/approved.json` and do not run the `approve` command, even where a
  message of `validate` names it. If you see `approved but not recorded`, set
  `status` back to `draft`.
- You may use any tool to prepare a contribution, [AI tools](#use-an-ai-tool)
  included. Before you open the pull request, you have looked at every figure in
  the source yourself.

## Use an AI tool

You are welcome to. The owner has had good results with GPT-6.3 Astra for
entering series (December 2026). Any other tool is fine too.

Ask it for the record, not for a 3D file. The project draws every model from the
record, so a mesh that a tool made cannot be used. Give it this page, the
[description of the format](docs/catalog-format.md) and the maker's documents.
[Tomcat's Light Duty 12 in](catalog/truss/tomcat/ld12-plated.toml) shows what a
full record looks like.

What it writes is your contribution. That the tool has checked its own work does
not count as your check. Before you open the pull request:

- Hold every figure, code and weight against the maker's document.
- Look for figures the maker does not publish. A tool may fill a gap with a
  likely number. List the fact as not published, or mark it estimated and give
  the basis. For a weight, the
  [format](docs/catalog-format.md#a-quantity) allows one estimate only.
- Count again what was read from a drawing or picture: the brace panels, the
  braces inside the truss, the sides that have a plate.
- Compare the shape too, not only the figures: the outline of the plates, their
  edges and holes. A plate can have the right size and still the wrong shape.
- Open every address, and see that the page named says what the record says.
- Look for sentences of the maker and for load figures. Neither may stay.
- See that every new product is a `draft`, and that `catalog/approved.json` is
  unchanged.

## Model accuracy

The standard model must match the maker's dimensions and visible geometry
for the exact part number, length and connection type. This applies to new
records, corrections and changes to the generator. A correct bounding box
can still hide a wrong plate or a missing brace.

1. Check the outside dimensions, offsets, connection positions and directions
   against the dimensioned drawing. Compare the standard model with the
   maker's end, side, top and angled views. Where the contact sheet is too
   small to tell, [look at the model in Blender](#look-at-the-model-in-blender)
   and zoom in.
2. Trace the outline of each connecting face. Check the corner radii, steps,
   recesses, returns, openings and bolt pattern. Check the number, spacing and
   direction of the braces on each face, including cross tubes and internal
   braces. For example, a flat rectangle with four holes fails the check if
   the drawing shows rounded shoulders and a recessed edge.
3. Check each variant separately. Name the source pages or product views in
   the pull request and include a close-up of your generated model for details
   the sheet cannot show. Attach the close-up to the pull request; you need
   not commit it. Link to the maker's originals without copying them.
   Identify every estimate and its basis. Never describe an estimate as exact.
4. If a view is missing, sources disagree or the generator cannot reproduce
   a feature, say which part and feature are affected. Keep that product
   `draft` with a specific `status_reason` until the difference is resolved
   and the model can be verified. A contributor without Blender can submit
   the record as a draft and ask a maintainer to run the comparison.

Check the simplified mesh and plan symbol for overall size and orientation.
Their reduced detail is intentional. The standard model is the one to use
for the shape comparison. A passing build alone cannot verify its shape.

## Add a series

Brands are worked through by popularity, one series at a time; the order is in
[catalog/rankings.toml](catalog/rankings.toml). You may offer any series. Only
box truss gets a model today, so for other gear, ask with
[the gear form](https://github.com/armio/BlenderShowDesign/issues/new?template=gear-request.yml)
first.

The example below adds an invented series, `example.sq333`. Use your own names.

### Before you start: see that nobody else is at it

[docs/coverage.md](docs/coverage.md) shows what is entered. Search the
[open issues](https://github.com/armio/BlenderShowDesign/issues) and
[pull requests](https://github.com/armio/BlenderShowDesign/pulls) for the brand
and the series.

If there is an open pull request for this series, somebody is at it. Do not
start; ask there whether you can help. A pull request for another series of the
maker does not stop you: take `brand` and `brand_id` from it. If the series is a
task, [claim it](#take-a-task).

If there is an issue that is not a task, read it first. Its writer or somebody
else may say there, or in an open pull request, that they are at it. Then do not
start; ask there whether you can help. If nobody is at it, write in that issue
that you will enter it. You can start at once. If the issue gets the label `task`
later and your name does not stand under **Assignees**, write `/claim`.

Only if there is no issue and no pull request for the series, open an issue with
[the gear form](https://github.com/armio/BlenderShowDesign/issues/new?template=gear-request.yml)
and answer that you will enter it yourself. You need not wait for the label
before you start: the open issue already tells others. When it gets the label
`task` and your name is not under **Assignees**, write `/claim`.

### 1. Set up, once

You need [git](https://git-scm.com/) and Python 3.13, not older and not newer:
Blender's module in step 5 is made for 3.13 only. See whether you have it with
`python3.13 --version`, on Windows with `py -3.13 --version`. If the command is
not found, get Python 3.13:

- On Windows and macOS, from [python.org](https://www.python.org/downloads/).
  Take the newest 3.13 release that has an installer; the very newest has none.
- On Linux, with the system's package manager or `uv python install 3.13`.

Git and Python are enough to enter and check records. They do not need Blender.

Fork the repository on GitHub with the **Fork** button. Then, with your GitHub
name in place of `YOUR-NAME`:

```sh
git clone https://github.com/YOUR-NAME/BlenderShowDesign.git
cd BlenderShowDesign
python3.13 -m venv .venv
.venv/bin/python -m pip install -e .
git checkout -b add-example-sq333
```

The commands here are for Linux and macOS. On Windows, make the environment
with `py -3.13 -m venv .venv`. Where you see `.venv/bin/python`, type
`.venv\Scripts\python` in PowerShell or the Command Prompt, and
`.venv/Scripts/python` in Git Bash.

For each later change, start a new branch from the newest state of the project.
The first line is needed only once:

```sh
git remote add upstream https://github.com/armio/BlenderShowDesign.git
git fetch upstream
git checkout -b correct-example-sq333 upstream/main
```

### 2. Find the maker's documents

Use the maker's own data sheets, manuals and product pages. A document counts if
anyone can get it at no cost, openly or after a free registration, with no
confidentiality terms. One that needs a dealer account or a non-disclosure
agreement does not count. For each, note the title, the edition, the address and
the day you read it. Do not save them into the repository.

Not a source: a dealer's own figures, a forum, another library, or a piece you
measured or weighed yourself. If only a dealer hosts a maker's document, ask
with [the gear form](https://github.com/armio/BlenderShowDesign/issues/new?template=gear-request.yml)
first. A printed catalogue that is not online cannot be entered, because every
source needs an `https://` address that a second reader can open. Tell us about it
with the same form; do not invent an address.

### 3. Write the file

Make `catalog/truss/example/sq333.toml`: the category, then the brand, then the
series. Copy the
[starter file](docs/catalog-format.md#starter-file) into it and enter the facts.
The same page explains every key. Before you choose an ID, read
[how to choose the names](docs/catalog-format.md#names-that-are-never-changed).

### 4. Check it

```sh
.venv/bin/python -m bsd_library validate
```

When all is well, no line says `error` and no line names your file. Warnings
about other files were there before; leave them. Each line names the file, the
ID, and what is wrong. Fix every `error`. Fix each `warning` in your file too,
or say in the pull request why it stays.

An `error` can start with the name of a file you did not touch, for example when
you spell a brand another way. It comes from your change too: further on, the
line names your file or your ID. Correct your own file, never the other one.

### 5. Draw the contact sheet

This step needs Blender's Python module, `bpy`. It takes about 1 GB.

```sh
.venv/bin/python -m pip install "bpy==5.3.1"
.venv/bin/python -m bsd_library contact-sheet --out docs/contact-sheets --series example.sq333
```

It prints `wrote docs/contact-sheets/truss/example/sq333.svg`. Warnings about
other files can stand before that line. A line that starts with `skipped` names
a piece that got no model, and why. On Linux the module may need system
libraries; the list is in [ci.yml](.github/workflows/ci.yml).

Open the file in a web browser. Follow the [model accuracy check](#model-accuracy)
for every piece. Draw the sheet again after any change to the record: it shows
weights, notes and reasons too.

The pictures of a sheet can differ a little from one computer to another. So Git
may show your sheet as changed where no piece has changed. That is no fault;
commit the sheet of your own series as it is.

Always give `--series`; without it every sheet is drawn again. If Git shows the
sheet of another series as changed, put it back. Use its path in place of this
one:

```sh
git checkout docs/contact-sheets/truss/other/name.svg
```

If you cannot run this step, say so in the pull request. A maintainer draws the
sheet.

#### Look at the model in Blender

You need Blender 5.2 or newer. First build the library with the drafts in it:

```sh
.venv/bin/python -m bsd_library build --out build/check
```

Open `build/check/truss/example.blend` in Blender. Use your `brand_id` in place
of `example`. Blender 5.2 may warn that a newer version wrote the file; you can
go on. Git ignores the folder `build`.

Every piece is an object, and all of them stand at the same place. So show one
piece alone:

1. Click the piece in the list at the top right. If the names are cut off, drag
   the left edge of the list to widen it. The full name of the piece you clicked
   stands at the top left of the 3D view.
2. Move the pointer over the large 3D view.
3. In the menu of that view, choose **View > Local View > Toggle Local View**.
   Or press `/` on the number pad.

Do step 3 again to see all pieces.

**View > Viewpoint** turns the view. For a truss that runs along x:

- **Front** shows the side.
- **Right** shows one end, **Left** the other.
- **Top** shows the plan.

For a corner block, **Top** shows it as the record describes it: `+x` to the
right, `+y` up and `+z` towards you.

To see the simple model of a piece, click the piece. Open the **Data** tab, a
green triangle, at the bottom right. Open the list of meshes to the left of the
mesh name. Choose the same name with `.simple` at the end.

After a change to the record, run the build again and open the file again. Do
not save it.

### 6. Update the coverage page

```sh
.venv/bin/python -m bsd_library coverage --out docs/coverage.md
```

It prints `wrote docs/coverage.md`. Warnings can stand before that line too.

Open `docs/coverage.md` and look for your brand in the table. If a `-` stands in
place of its rank and `rankings.toml` spells the maker another way, correct
`brand` and run steps 4 to 6 again. If the maker is not in that file, leave the
`-`.

### 7. Open the pull request

```sh
git add catalog/truss/example/sq333.toml docs/coverage.md docs/contact-sheets/truss/example/sq333.svg
git commit -m "Add the Example Square 333 series"
git push -u origin add-example-sq333
```

Leave out the last file of `git add` if you did not draw the sheet. Then open a
pull request from your branch on GitHub and fill in the text it offers.

If you opened a draft pull request earlier, push to the same branch. Press
**Ready for review** when you are done.

If GitHub says that `docs/coverage.md` conflicts, leave it. A maintainer writes
the page again.

### Without installing anything

You can also write or edit a record in the browser on GitHub, and let the pull
request run the checks. In your fork, make or open the file, commit to a new
branch and open a pull request. Then open its **Checks** tab and read the step
`python -m bsd_library validate`, even when it is green, and look for the name
of your file: a warning does not make it fail. If the checks have not started, a
maintainer has to start them.

You cannot draw the sheet or write the coverage page there. If the check says that `docs/coverage.md` differs from the generated
page, say in the pull request that you work in the browser. A maintainer writes
the page.

## Correct a record

If you only want to report it, use
[the form](https://github.com/armio/BlenderShowDesign/issues/new?template=wrong-figure.yml).

Before you fix it yourself, search the
[open issues](https://github.com/armio/BlenderShowDesign/issues) and
[pull requests](https://github.com/armio/BlenderShowDesign/pulls) for the
product or series.

If there is an open pull request for it, somebody is at it. Do not start; ask
there whether you can help.

If you find an issue, read it first. Its writer or somebody else may say there
that they are at it. Then do not start; ask there whether you can help. If it has
the label `task`, [claim it](#take-a-task). If it is not a task and nobody is at
it, write in that issue that you will fix it. You can start at once. If the issue
gets the label `task` later and your name does not stand under **Assignees**,
write `/claim`.

Only if there is no issue and no pull request, fill in the form and answer that
you will fix it yourself, or open a draft pull request at once.

For a shape correction, take a picture of the old model before you change the
file. See [Look at the model in Blender](#look-at-the-model-in-blender).

To fix it yourself, work as above, on a new branch:

1. Change the file. If the product is `checked`, set it to `draft` with a
   `status_reason` in the same step, because the new figure has had no second
   reader. For an approved one, see [below](#a-product-that-is-approved).
2. Run `validate`.
3. Draw the sheet of that series, with `--series` as in
   [step 5](#5-draw-the-contact-sheet).
4. Update the coverage page.
5. Commit the record, the coverage page and that sheet, and open a pull request.

Say which document shows the right figure or shape. For a shape correction,
show the same view of the generated model before and after the change.

The PNG pictures beside the contact sheets are close-ups and overviews made for
an earlier check. No command draws them. If your change makes one wrong, say so
in the pull request.

Raise `rev` only for a product whose `status` is `approved` when you start, or
where `validate` asks for it.

### A product that is approved

The owner approved the record as it was. After a change, `validate` says:

```
error: changed since it was approved at revision 1: raise rev and set status to draft
```

For each product it names:

1. Raise `rev` by one.
2. Set `status = "draft"`.
3. Add `status_reason`, for example `"weight corrected, waiting for a second reader"`.

`validate` then has no `error` for the product. Write the coverage page again.
Do not edit `catalog/approved.json` and do not run `approve`. The product stays
out of releases until it is checked and the owner approves it again.

If you raise `rev` and leave `approved`, `validate` says
`approved but not recorded`. Set it to `draft`.

A change to a fact of the series, or to a source, changes every product that
rests on it. `validate` names those that are approved. It does not name those
that are `checked`: set them back to `draft` yourself, with a `status_reason`. If
the right figure is in a newer
document, add it as a new `[[source]]` with its own `key` and leave the old one
as it is. Then only the figures you move to it change.

A product that is no longer sold gets `discontinued = true`, in the same way. An
approved product is never deleted, and its ID never changes.

## Change the code

See the [task list](#take-a-task) first. If the change is not on it, do as said
there.

You need git, [uv](https://docs.astral.sh/uv/) and bash, which runs the scripts
in `tools/`. On Windows, type the commands in Git Bash, which comes with
[Git for Windows](https://gitforwindows.org/). Each of the two environments
takes about 1 GB.

```sh
tools/setup_venvs.sh   # create .venv-bl52 and .venv-bl53
tools/test.sh          # run the tests on both Blender versions
```

- Write the test first: every change comes with a test that fails without it.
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

Every change goes through a pull request. Nobody pushes to main.

1. The checks run: the tests on both Blender versions, `validate`, the coverage
   page and a trial build. If this is your first contribution, a maintainer may
   have to start them.
2. A second reader verifies the figures and repeats the
   [model accuracy check](#model-accuracy) for each product with a model.
   A maintainer sets a product that passes to `checked`; you need not change
   it. If the reader finds a fault, correct it on the same branch, run steps 4
   to 6 again, commit and push. The pull request takes it up.
3. The owner reviews the contact sheet and any close-ups. A product with
   an unresolved shape difference cannot be approved.
4. The pull request is merged. A product that cannot be approved, for example
   because the maker publishes no weight and no weight per length, stays in the
   file as a `draft` with its reason.
5. Approved products that have a model go into the next release.

No time is promised for any of these steps.

The owner is the owner of this repository on GitHub. The maintainers are the
owner and those who may merge here. You can help as a second reader: hold the
figures and model in someone else's pull request against the maker's sources
and write in it which views you checked and what you found.

## Licences

Code is GPL-3.0-or-later. Catalog data and generated assets are CC0-1.0. What
you contribute is offered under the licence of the part it changes. See
[NOTICE.md](NOTICE.md).
