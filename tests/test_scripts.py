"""tools/test.sh runs on Linux, macOS and Windows."""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "tools/test.sh"
# By its full path: Windows would otherwise look in its own folder first, where the bash of WSL is.
BASH = shutil.which("bash")


@pytest.mark.parametrize("folder", ["bin", "Scripts"])
def test_test_sh_runs_both_environments_where_the_system_puts_them(tmp_path, folder):
    (tmp_path / "tools").mkdir()
    shutil.copy(SCRIPT, tmp_path / "tools")
    for name in (".venv-bl52", ".venv-bl53"):
        programs = tmp_path / name / folder
        programs.mkdir(parents=True)
        (programs / "pytest").write_text(f'#!/bin/sh\necho "{name} $BSD_REQUIRE_BPY $*"\n', newline="\n")
        (programs / "pytest").chmod(0o755)
    done = subprocess.run([BASH, "tools/test.sh", "-k", "size"], cwd=tmp_path, capture_output=True, text=True)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.splitlines() == ["== .venv-bl52", ".venv-bl52 1 -q -k size", "== .venv-bl53", ".venv-bl53 1 -q -k size"]
