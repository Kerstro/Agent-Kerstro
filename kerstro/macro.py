"""Workspace-safe helpers available to subprocess batch macros."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable


def workspace_path(*parts: str | os.PathLike[str]) -> Path:
    root_value = os.environ.get("KERSTRO_WORKSPACE")
    if not root_value:
        raise RuntimeError("KERSTRO_WORKSPACE is not configured.")
    root = Path(root_value).expanduser().resolve()
    candidate = Path(*parts)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("Macro paths must stay inside the Kerstro workspace.") from exc
    return resolved


def files(pattern: str = "**/*") -> list[Path]:
    root = workspace_path()
    return sorted(
        path
        for path in root.glob(pattern)
        if path.is_file() and not path.is_symlink()
    )


def read_text(path: str | os.PathLike[str], *, encoding: str = "utf-8") -> str:
    return workspace_path(path).read_text(encoding=encoding)


def write_text(
    path: str | os.PathLike[str],
    content: str,
    *,
    encoding: str = "utf-8",
) -> None:
    destination = workspace_path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding=encoding)


def rename_file(
    source: str | os.PathLike[str], destination: str | os.PathLike[str]
) -> Path:
    source_path = workspace_path(source)
    destination_path = workspace_path(destination)
    if not source_path.is_file():
        raise FileNotFoundError(source_path)
    if destination_path.exists():
        raise FileExistsError(destination_path)
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    return source_path.rename(destination_path)


__all__: Iterable[str] = (
    "files",
    "read_text",
    "rename_file",
    "workspace_path",
    "write_text",
)
