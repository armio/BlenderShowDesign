# BlenderShowDesign

An open stage-gear asset library for Blender and a small add-on. A plain-text
catalog of published gear facts is the source; the tooling builds the assets
from it. Supported: Blender 5.2 LTS, tested on 5.3 as well.

## Development

Needs [uv](https://docs.astral.sh/uv/). Each environment takes about 1 GB.

```sh
tools/setup_venvs.sh   # create .venv-bl52 and .venv-bl53
tools/test.sh          # run the tests on both Blender versions
```

## Licences

Code is GPL-3.0-or-later. Catalog data and generated assets are CC0-1.0. See
[NOTICE.md](NOTICE.md).
