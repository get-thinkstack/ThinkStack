"""The build scripts do not depend on tools that change underneath them.

On 2026-12-14 a beta failed on two platforms with no change of ours to blame:
the Windows runner image stopped shipping `unzip`, and `appimagetool`, fetched
from a tag that is rebuilt in place, began rejecting the AppRun Tauri writes.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = sorted((ROOT / "scripts").glob("*.sh"))


def _commands(script: Path) -> str:
    """The script without its comment lines."""
    return "\n".join(
        line for line in script.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_no_download_comes_from_a_tag_that_moves(script):
    assert "/download/continuous/" not in _commands(script)


def test_the_tex_archive_is_unpacked_without_unzip():
    assert not re.search(r"^\s*unzip\b", _commands(ROOT / "scripts" / "fetch-tex.sh"), re.M)


@pytest.mark.skipif(sys.platform != "linux", reason="AppImages are built on Linux")
def test_apprun_is_executable_by_everyone_when_it_is_packaged(tmp_path):
    """A stand-in packager records the mode of AppRun at the moment it is called."""
    appdir = tmp_path / "target/release/bundle/appimage/ThinkStack.AppDir"
    appdir.mkdir(parents=True)
    apprun = appdir / "AppRun"
    apprun.write_text("#!/bin/sh\n")
    apprun.chmod(0o770)                       # what Tauri writes
    (appdir / "ThinkStack.png").write_bytes(b"icon")

    tool = tmp_path / "appimagetool"
    tool.write_text('#!/bin/sh\nstat -c %a "$1/AppRun" > "$2"\n')
    tool.chmod(0o755)

    env = {k: v for k, v in os.environ.items() if k != "TAURI_SIGNING_PRIVATE_KEY"}
    env.update(CARGO_TARGET_DIR=str(tmp_path / "target"), APPIMAGETOOL=str(tool),
               TMPDIR=str(tmp_path))
    run = subprocess.run([shutil.which("bash"), "scripts/package-appimage.sh"],
                         cwd=ROOT, env=env, capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr

    mode = int(next(appdir.parent.glob("*.AppImage")).read_text(), 8)
    assert mode & 0o005 == 0o005, f"AppRun was packaged as {mode:o}"
