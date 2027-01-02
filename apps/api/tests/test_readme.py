"""The tree in the README shows the folders that are there, and leaves none of them out."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[3]


def drawn():
    """{path: True for a folder} from the tree."""
    tree = re.search(r"```text\ncnr/\n(.*?)```", (ROOT / "README.md").read_text("utf-8"), re.DOTALL)[1]
    above, found = {}, {}
    for line in tree.splitlines():
        parts = re.match(r"((?:│   |    )*)[├└]── (\S+)", line)
        if parts:
            depth, name = len(parts[1]) // 4, parts[2]
            above[depth] = name.rstrip("/")
            found["/".join(above[d] for d in range(depth + 1))] = name.endswith("/")
    return found


def test_everything_in_the_tree_exists():
    found = drawn()
    assert len(found) > 50
    for path, folder in found.items():
        assert (ROOT / path).is_dir() if folder else (ROOT / path).is_file(), path


def test_no_folder_is_left_out():
    found = drawn()
    listed = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True)
    folders = {str(parent) for file in listed.stdout.splitlines() for parent in Path(file).parents}
    for inside in ("apps", "clients", "infra", "apps/api/src/cnr_api", "apps/web/src", "apps/ml-lab"):
        there = {f for f in folders if str(Path(f).parent) == inside}
        assert there and not there - set(found), f"Add to the tree in README.md: {there - set(found)}"
    top = {f for f in folders if "/" not in f} - {".", ".github"}
    assert not top - set(found)
