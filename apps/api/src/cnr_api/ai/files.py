"""Uploaded documents, kept in one folder that the API and the worker share."""

import os
import shutil
from pathlib import Path

from cnr_api.core.config import settings


def locate(name):
    """The file's full path, or None if the name leads outside the folder."""
    root = Path(settings.rag_files_dir).resolve()
    try:
        path = (root / name).resolve()
    except (OSError, ValueError):
        return None
    return path if path != root and path.is_relative_to(root) else None


def exists(name):
    path = locate(name)
    return bool(path and path.is_file())


def save(name, source):
    """Write under a temporary name first, so nothing ever reads half a file."""
    path = locate(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.part")
    try:
        with partial.open("wb") as target:
            shutil.copyfileobj(source, target)
        os.replace(partial, path)
    except OSError:
        partial.unlink(missing_ok=True)
        raise


def read(name):
    path = locate(name)
    if not path or not path.is_file():
        raise FileNotFoundError(f'"{name}" is not in the upload folder')
    return path.read_bytes()


def delete(name):
    path = locate(name)
    if path:
        path.unlink(missing_ok=True)
