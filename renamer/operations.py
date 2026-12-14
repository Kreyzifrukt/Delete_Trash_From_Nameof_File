"""Apply and undo rename batches with a JSON operation journal."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .scanner import RenameItem


class RenameError(RuntimeError):
    """Raised when a rename batch cannot be completed safely."""


def apply_batch(items: list[RenameItem], journal_path: Path) -> list[tuple[str, str]]:
    """Apply a fully validated preview and append successful changes to journal."""
    conflicts = [item for item in items if item.status != "ready"]
    if conflicts:
        raise RenameError("Resolve all preview conflicts before applying changes")

    changes = [(item.source, item.target) for item in items]
    for source, target in changes:
        if not source.exists():
            raise RenameError(f"Source no longer exists: {source}")
        if target.exists() and target not in {old for old, _ in changes}:
            raise RenameError(f"Target already exists: {target}")

    completed: list[tuple[Path, Path]] = []
    try:
        # Two-phase temporary names support swaps and case-only renames.
        staged: list[tuple[Path, Path, Path]] = []
        for index, (source, target) in enumerate(changes):
            temporary = source.with_name(f".__universal_renamer_tmp_{index}_{source.name}")
            if temporary.exists():
                raise RenameError(f"Temporary path already exists: {temporary}")
            source.rename(temporary)
            staged.append((source, temporary, target))
        for source, temporary, target in staged:
            temporary.rename(target)
            completed.append((source, target))
    except Exception as exc:
        # Restore completed targets and any still-staged temporary paths.
        for source, target in reversed(completed):
            if target.exists() and not source.exists():
                target.rename(source)
        for source, temporary, _ in reversed(locals().get("staged", [])):
            if temporary.exists() and not source.exists():
                temporary.rename(source)
        if isinstance(exc, RenameError):
            raise
        raise RenameError(f"Rename batch failed and rollback was attempted: {exc}") from exc

    if completed:
        journal_path.parent.mkdir(parents=True, exist_ok=True)
        journal = _read_journal(journal_path)
        journal.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "changes": [[str(old), str(new)] for old, new in completed],
        })
        journal_path.write_text(json.dumps(journal, ensure_ascii=False, indent=2), encoding="utf-8")
    return [(str(old), str(new)) for old, new in completed]


def undo_last_batch(journal_path: Path) -> int:
    """Undo the latest journal batch only if every current path still matches."""
    journal = _read_journal(journal_path)
    if not journal:
        raise RenameError("There is no operation to undo")
    batch = journal[-1]
    changes = [(Path(new), Path(old)) for old, new in batch["changes"]]

    for current, original in changes:
        if not current.exists():
            raise RenameError(f"Cannot undo: renamed path is missing: {current}")
        if original.exists() and original not in {old for old, _ in changes}:
            raise RenameError(f"Cannot undo: original name is now occupied: {original}")

    staged: list[tuple[Path, Path, Path]] = []
    completed: list[tuple[Path, Path]] = []
    try:
        for index, (current, original) in enumerate(changes):
            temporary = current.with_name(f".__universal_renamer_undo_{index}_{current.name}")
            if temporary.exists():
                raise RenameError(f"Temporary path already exists: {temporary}")
            current.rename(temporary)
            staged.append((current, temporary, original))
        for current, temporary, original in staged:
            temporary.rename(original)
            completed.append((current, original))
    except Exception as exc:
        for current, original in reversed(completed):
            if original.exists() and not current.exists():
                original.rename(current)
        for current, temporary, _ in reversed(staged):
            if temporary.exists() and not current.exists():
                temporary.rename(current)
        raise RenameError(f"Undo failed and rollback was attempted: {exc}") from exc

    journal.pop()
    journal_path.write_text(json.dumps(journal, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(completed)


def _read_journal(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RenameError(f"Cannot read operation journal: {exc}") from exc
    if not isinstance(data, list):
        raise RenameError("Operation journal has an invalid format")
    return data
