# BlenderShowDesign

**The mission: close the gap between Blender and Vectorworks for live show
design and production, with open tools.**

Blender gives a show designer the model and the renders, then stops. Vectorworks
Spotlight carries a show further, because an object in it is a piece of gear: it
has a 3D model, a plan symbol and data. Gear lists, drawings and file exchange
are all read from those objects.

This project brings that way of working to Blender, for the whole show: rigging,
staging, lighting, LED and audio. It starts with a complete, open library of
stage gear, because everything else reads from it.

## Development plan

| Stage | What it gives you | State |
|-------|-------------------|-------|
| 1. Gear library | real products to drag into a scene, each with a model to size, a plan symbol and its published data | in progress |
| 2. Rigging | truss runs, hoists and hang points, trim heights, and the weight that hangs from each truss | planned |
| 3. Staging | stages built from real decks, with legs, stairs, rails and skirts, and the count of every part | planned |
| 4. Lighting | fixtures on their positions, with unit numbers, patch and focus | planned |
| 5. LED and video | walls built from real panels, with pixels, weight, power, and data and power runs | planned |
| 6. Audio | arrays, subwoofers and fills, with angles, trim heights and weight | planned |
| 7. Power and cable | circuits, distribution, cable runs and cable lists for all of the above | planned |
| 8. Paperwork | one set of lists for the whole show, also for rental systems | planned |
| 9. Drawings | plan, elevation and section sheets to scale, with symbols and labels, as PDF and DXF | planned |
| 10. Exchange | MVR and GDTF in and out, working alongside BlenderDMX | planned |

The library grows one brand at a time, the most used brands first, and truss
comes before all other gear. The tools for a kind of gear can start as soon as its
first brands are in. The first release is 0.1.0. The [roadmap](docs/roadmap.md) says
what comes next and what finishes each step, and the
[coverage page](docs/coverage.md) shows what each brand has and lacks so far.

## What is here today

A plain-text catalog of published gear facts, the tooling that builds the Blender
assets from it, and a small add-on. Supported: Blender 5.2 LTS, tested on 5.3 as
well.

## Install

You need Blender 5.2 or newer.

1. From the [releases page](https://github.com/armio/BlenderShowDesign/releases),
   download the library, `bsd-library-` and the version number, and the add-on,
   `bsd_gear-` and the version number. Both are `.zip` files.
2. Unzip the library into a folder of its own. In Blender, add that folder under
   **Edit > Preferences > Asset Libraries**.
3. Do not unzip the add-on. Install it with **Install from Disk...** under
   **Edit > Preferences > Get Extensions**.

[docs/install.md](docs/install.md) has each step in full, how to place gear, the
tools and their limits. The download holds the approved products only;
[CHANGELOG.md](CHANGELOG.md) lists them. [docs/coverage.md](docs/coverage.md)
shows what each brand has and lacks in the catalog.

## The catalog

The facts are in [`catalog/`](catalog), one file for each series, at
`catalog/<category>/<brand_id>/<series>.toml`. Every key of a file is explained
in [docs/catalog-format.md](docs/catalog-format.md). For a worked example with an
invented product, see
[`tests/fixtures/catalog/truss/test/box.toml`](tests/fixtures/catalog/truss/test/box.toml).

## Commands

Run each command as `python -m bsd_library <command>`, from the top folder of
the repository, with the Python of one of the environments below, or, for
`validate`, `check-sources` and `coverage`, of the small one in
[CONTRIBUTING.md](CONTRIBUTING.md#1-set-up-once). With `bpy` added, as its
[step 5](CONTRIBUTING.md#5-draw-the-contact-sheet) says, the small one runs
`contact-sheet` and `build` too. In the order they are used:

| Command | What it does |
|---------|--------------|
| `validate` | check every catalog entry |
| `check-sources` | check that every source address still answers |
| `contact-sheet --out docs/contact-sheets` | draw a page of every product of each series, to check them; add `--series <id>` for one series |
| `build --out <folder>` | build every product that has a model, drafts included, to look at in Blender |
| `approve` | record what the owner has approved (the owner runs this) |
| `coverage --out docs/coverage.md` | write the page of what each brand has and lacks |
| `build --release --out <folder>` | build the Blender asset library |
| `package --out <folder>` | zip the add-on and the release library for download |

A product is set to `status = "approved"` only after the
[model accuracy check](CONTRIBUTING.md#model-accuracy) and the owner's review
of the contact sheet. `approve` then records it.

To install the downloads and use the add-on, see
[docs/install.md](docs/install.md).

## Development

Needs [uv](https://docs.astral.sh/uv/). Each environment takes about 1 GB. On
Windows, type the commands in Git Bash.

```sh
tools/setup_venvs.sh   # create .venv-bl52 and .venv-bl53
tools/test.sh          # run the tests on both Blender versions
```

## Contributing

You can report a wrong figure, ask for gear, add records or work on the code.
[CONTRIBUTING.md](CONTRIBUTING.md) says how, and the rules on facts and sources.
To see what needs doing, look at the
[free tasks](https://github.com/armio/BlenderShowDesign/issues?q=is%3Aissue+is%3Aopen+label%3Atask+no%3Aassignee).

## Licences

Code is GPL-3.0-or-later. Catalog data and generated assets are CC0-1.0. See
[NOTICE.md](NOTICE.md). The project is not affiliated with the Blender Foundation,
Vectorworks or any maker of gear.
