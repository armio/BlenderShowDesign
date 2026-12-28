#!/usr/bin/env bash
# Run the tests on both supported Blenders. Arguments are passed on to pytest.
set -u
cd "$(dirname "$0")/.." || exit 1

status=0
for dir in .venv-bl52 .venv-bl53; do
    echo "== $dir"
    # Windows keeps the programs of an environment in Scripts, Linux and macOS in bin.
    bin=$dir/bin
    [ -d "$dir/Scripts" ] && bin=$dir/Scripts
    BSD_REQUIRE_BPY=1 "$bin/pytest" -q "$@" || status=1
done
exit "$status"
