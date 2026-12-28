# BlenderShowDesign

An open stage-gear asset library for Blender and a small add-on. A plain-text
catalog of published gear facts is the source; the tooling builds the assets
from it. Supported: Blender 5.2 LTS, tested on 5.3 as well.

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
[CONTRIBUTING.md](CONTRIBUTING.md#1-set-up-once). In the order they are used:

| Command | What it does |
|---------|--------------|
| `validate` | check every catalog entry |
| `check-sources` | check that every source address still answers |
| `contact-sheet --out docs/contact-sheets` | draw a page of every product of each series, to check them |
| `approve` | record what the owner has approved (the owner runs this) |
| `coverage --out docs/coverage.md` | write the page of what each brand has and lacks |
| `build --release --out <folder>` | build the Blender asset library |
| `package --out <folder>` | zip the add-on and the release library for download |

A product is set to `status = "approved"` only after the owner has reviewed its
contact sheet. `approve` then records it.

To install the downloads and use the add-on, see
[docs/install.md](docs/install.md).

## Development

Needs [uv](https://docs.astral.sh/uv/). Each environment takes about 1 GB.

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
[NOTICE.md](NOTICE.md).
