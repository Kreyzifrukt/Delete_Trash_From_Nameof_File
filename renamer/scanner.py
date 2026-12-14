"""Filesystem discovery and safe rename preview generation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .rules import transform_name, validate_rules


@dataclass(frozen=True)
class RenameItem:
    source: Path
    target: Path
    is_directory: bool
    status: str = "ready"
    message: str = ""


def scan_paths(root: Path, recursive: bool = True, include_files: bool = True,
               include_directories: bool = True) -> list[Path]:
    """Return selected descendants, deepest directories first for safe renames."""
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"Selected path is not a directory: {root}")

    paths = list(root.rglob("*") if recursive else root.iterdir())
    selected = [
        path for path in paths
        if (path.is_file() and include_files)
        or (path.is_dir() and include_directories)
    ]
    return sorted(selected, key=lambda item: (len(item.parts), str(item).casefold()), reverse=True)


def build_preview(root: Path, rules: list[dict], *, recursive: bool = True,
                  include_files: bool = True, include_directories: bool = True,
                  keep_extension: bool = True) -> list[RenameItem]:
    """Build rename proposals and mark collisions without touching disk."""
    validate_rules(rules)
    paths = scan_paths(root, recursive, include_files, include_directories)
    proposals: list[RenameItem] = []

    for source in paths:
        new_name = transform_name(
            source.name, rules, is_directory=source.is_dir(),
            keep_extension=keep_extension,
        )
        target = source.with_name(new_name)
        if target == source:
            continue
        proposals.append(RenameItem(source, target, source.is_dir()))

    source_set = {item.source for item in proposals}
    target_groups: dict[Path, list[RenameItem]] = {}
    for item in proposals:
        target_groups.setdefault(item.target, []).append(item)

    checked: list[RenameItem] = []
    for item in proposals:
        if len(target_groups[item.target]) > 1:
            checked.append(RenameItem(item.source, item.target, item.is_directory,
                                      "conflict", "Several items would get the same name"))
        elif item.target.exists() and item.target not in source_set:
            checked.append(RenameItem(item.source, item.target, item.is_directory,
                                      "conflict", "An item with this name already exists"))
        else:
            checked.append(item)
    return checked
