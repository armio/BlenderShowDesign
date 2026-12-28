#!/usr/bin/env bash
# Create the two test environments, one per supported Blender. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."

setup() {
    local dir=$1 version=$2
    uv venv --allow-existing --python 3.13 "$dir"
    uv pip install --python "$dir/bin/python" "bpy==$version" pytest pyyaml -e .
}

setup .venv-bl52 5.2.6
setup .venv-bl53 5.3.1
