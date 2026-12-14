"""Apply and undo rename batches with a JSON operation journal."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
from .scanner import RenameItem

class RenameError(RuntimeError):
    """Raised when a rename batch cannot be completed safely."""

def _run_two_phase(changes: list[tuple[Path, Path]], label: str) -> list[tuple[Path, Path]]:
    """Rename sibling paths through temporary names to support swaps safely."""
    staged = []
    completed = []
    try:
        for index, (source, target) in enumerate(changes):
            temporary = source.with_name(f".__universal_renamer_{label}_{index}_{source.name}")
            if temporary.exists():
                raise RenameError(f"Temporary path already exists: {temporary}")
            source.rename(temporary)
            staged.append((source, temporary, target))
        for source, temporary, target in staged:
            temporary.rename(target)
            completed.append((source, target))
    except Exception as exc:
        for source, target in reversed(completed):
            if target.exists() and not source.exists():
                target.rename(source)
        for source, temporary, _ in reversed(staged):
            if temporary.exists() and not source.exists():
                temporary.rename(source)
        if isinstance(exc, RenameError):
            raise
        raise RenameError(f"{label.title()} failed; rollback was attempted: {exc}") from exc
    return completed

def _group_by_parent(
    changes: list[tuple[Path, Path]], *, deepest_first: bool = True
) -> list[list[tuple[Path, Path]]]:
    """Group siblings; choose order based on whether parent paths are moving."""
    groups: dict[Path, list[tuple[Path, Path]]] = {}
    for source, target in changes:
        groups.setdefault(source.parent, []).append((source, target))
    return [
        groups[parent]
        for parent in sorted(
            groups, key=lambda path: len(path.parts), reverse=deepest_first
        )
    ]

def _final_target_path(target: Path, directory_moves: list[tuple[Path, Path]]) -> Path:
    """Translate a target through every renamed ancestor directory."""
    result = target
    for old_directory, new_directory in sorted(
        directory_moves, key=lambda move: len(move[0].parts), reverse=True
    ):
        if old_directory in result.parents:
            result = new_directory / result.relative_to(old_directory)
    return result


def apply_batch(items: list[RenameItem], journal_path: Path) -> list[tuple[str, str]]:
    """Apply a validated preview and append successful changes to the journal."""
    if any(item.status != "ready" for item in items):
        raise RenameError("Resolve all preview conflicts before applying changes")
    changes = [(item.source, item.target) for item in items]
    source_set = {source for source, _ in changes}
    for source, target in changes:
        if not source.exists():
            raise RenameError(f"Source no longer exists: {source}")
        if target.exists() and target not in source_set:
            raise RenameError(f"Target already exists: {target}")
    completed = []
    try:
        for group in _group_by_parent(changes):
            completed.extend(_run_two_phase(group, "tmp"))
    except Exception as exc:
        # Child groups are completed first, so reverse order restores parents last.
        for old, new in reversed(completed):
            if new.exists() and not old.exists():
                new.rename(old)
        if isinstance(exc, RenameError):
            raise
        raise RenameError(f"Rename batch failed: {exc}") from exc
    if completed:
        directory_moves = [
            (item.source, item.target) for item in items if item.is_directory
        ]
        journal_changes = [
            [str(source), str(_final_target_path(target, directory_moves))]
            for source, target in completed
        ]
        journal_path.parent.mkdir(parents=True, exist_ok=True)
        journal = _read_journal(journal_path)
        journal.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "changes": journal_changes,
        })
        journal_path.write_text(
            json.dumps(journal, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return [
        (str(source), str(_final_target_path(target, directory_moves)))
        for source, target in completed
    ]

def undo_last_batch(journal_path: Path) -> int:
    """Undo the latest batch only if every renamed path still matches the journal."""
    journal = _read_journal(journal_path)
    if not journal:
        raise RenameError("There is no operation to undo")
    changes = [(Path(new), Path(old)) for old, new in journal[-1]["changes"]]
    current_paths = {current for current, _ in changes}
    # Validate against the paths as they exist before any parent directory moves.
    for current, original in changes:
        if not current.exists():
            raise RenameError(f"Cannot undo: renamed path is missing: {current}")
        if original.exists() and original not in current_paths:
            raise RenameError(f"Cannot undo: original name is now occupied: {original}")

    directory_moves = [
        (current, original) for current, original in changes if current.is_dir()
    ]
    # Parent directories are restored first; descendants then live at these remapped paths.
    changes = [
        (_final_target_path(current, directory_moves), original)
        for current, original in changes
    ]
    completed = []
    try:
        # Restore containing directories first, then move their children back inside.
        for group in _group_by_parent(changes, deepest_first=False):
            completed.extend(_run_two_phase(group, "undo"))
    except Exception as exc:
        for current, original in reversed(completed):
            if original.exists() and not current.exists():
                original.rename(current)
        raise RenameError(f"Undo failed: {exc}") from exc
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
