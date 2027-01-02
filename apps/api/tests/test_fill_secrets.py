"""The passwords and keys of a new server, and the guide that uses them."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import fill_secrets

EXAMPLE = (ROOT / ".env.example").read_text("utf-8")


def values(text):
    return dict(re.findall(r"^(\w+)=(.*)$", text, re.MULTILINE))


def test_each_secret_gets_its_own_value_and_nothing_else_changes():
    text, done = fill_secrets.filled(EXAMPLE)
    before, after = values(EXAMPLE), values(text)
    assert set(done) == set(fill_secrets.NAMES) and "CHANGE_ME" not in text
    made = [after[name] for name in done]
    assert len(set(made)) == len(made) and all(re.fullmatch("[0-9a-f]{64}", v) for v in made)
    assert {k: v for k, v in after.items() if k not in done} == {
        k: v for k, v in before.items() if k not in done}
    assert fill_secrets.filled(text) == (text, [])


def test_a_value_that_is_there_stays():
    text, done = fill_secrets.filled("LAB_PSEUDONYM_KEY=the one from before\nADMIN_API_KEY=\n")
    assert done == ["ADMIN_API_KEY"] and text.startswith("LAB_PSEUDONYM_KEY=the one from before\n")


def test_it_writes_the_file_for_its_owner_only(tmp_path, capsys):
    env = tmp_path / ".env"
    env.write_text("ADMIN_API_KEY=\nA=1\n")
    fill_secrets.main(env)
    assert env.stat().st_mode & 0o777 == 0o600 and [f.name for f in tmp_path.iterdir()] == [".env"]
    made = values(env.read_text())["ADMIN_API_KEY"]
    said = capsys.readouterr().out
    assert made and made not in said and "ADMIN_API_KEY" in said


def test_the_guide_names_only_settings_and_commands_that_exist():
    guide = (ROOT / "docs/server-day.md").read_text("utf-8")
    known = set(values(EXAMPLE)) | {"DATABASE_URL", "PSEUDONYM_KEY", "SOURCE_DATABASE_URL", "LAB_SOURCE",
                                    "ON_ERROR_STOP", "DIFFERENT"}
    for name in re.findall(r"`([A-Z][A-Z0-9]*_[A-Z0-9_]+)`", guide):
        assert name in known or any(k.startswith(name) for k in known), name
    for name in re.findall(r"^([A-Z][A-Z_0-9]+)=", guide, re.MULTILINE):
        assert name in known, name
    targets = re.findall(r"^([\w-]+):", (ROOT / "Makefile").read_text(), re.MULTILINE)
    for name in re.findall(r"(?:^|&& |\n)make ([a-z-]+)", "\n".join(re.findall(r"```sh\n(.*?)```", guide, re.DOTALL))):
        assert name in targets, name
    for path in re.findall(r"tools/\w+\.py", guide):
        assert (ROOT / path).exists(), path
