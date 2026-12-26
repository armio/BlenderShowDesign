#!/usr/bin/env bash
# Run the tests on both supported Blenders. Arguments are passed on to pytest.
set -u
cd "$(dirname "$0")/.." || exit 1

status=0
for dir in .venv-bl52 .venv-bl53; do
    echo "== $dir"
    BSD_REQUIRE_BPY=1 "$dir/bin/pytest" -q "$@" || status=1
done
exit "$status"
