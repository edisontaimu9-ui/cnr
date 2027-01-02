"""Give each secret in .env that is still empty a long random value. What is there already stays.

    cp .env.example .env
    python3 tools/fill_secrets.py

Prints the names it filled and never the values. Safe to run again.
"""

import os
import re
import secrets
import sys
from pathlib import Path

NAMES = ("POSTGRES_PASSWORD", "BACKUP_PASSPHRASE", "LAB_DB_PASSWORD", "LAB_ADMIN_KEY",
         "LAB_PSEUDONYM_KEY", "ADMIN_API_KEY", "ML_LAB_WEBHOOK_SECRET", "INGEST_WEBHOOK_SECRET")


def filled(text):
    """(the new text, the names that got a value)"""
    done = []
    for name in NAMES:
        line = re.compile(rf"^{name}=[ \t]*(?:CHANGE_ME)?[ \t]*$", re.MULTILINE)
        if line.search(text):
            text = line.sub(f"{name}={secrets.token_hex(32)}", text, count=1)
            done.append(name)
    return text, done


def main(path):
    if not path.exists():
        sys.exit("There is no .env here. First: cp .env.example .env")
    text, done = filled(path.read_text("utf-8"))
    path.chmod(0o600)
    if done:
        part = path.with_name(".env.part")
        part.touch(0o600)
        part.write_text(text, "utf-8")
        os.replace(part, path)
    print("Filled: " + ", ".join(done) if done else "Nothing to fill")


if __name__ == "__main__":
    main(Path(__file__).resolve().parent.parent / ".env")
