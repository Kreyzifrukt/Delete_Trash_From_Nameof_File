"""Name transformation rules used by the preview and rename engine."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


def transform_name(
    name: str,
    rules: list[dict[str, Any]],
    *,
    is_directory: bool = False,
    keep_extension: bool = True,
) -> str:
    """Apply ordered remove/replace/regex rules to a file or folder name.

    For files, the extension is kept outside the transformation pipeline by
    default. Directories are always treated as complete names.
    """
    if not isinstance(name, str) or not name:
        return name

    suffix = ""
    stem = name
    if not is_directory and keep_extension:
        path = Path(name)
        suffix = path.suffix
        if suffix:
            stem = name[:-len(suffix)]

    result = stem
    for index, rule in enumerate(rules):
        action = rule.get("action", "remove")
        find = str(rule.get("find", ""))
        replacement = str(rule.get("replace", ""))
        case_sensitive = bool(rule.get("case_sensitive", False))
        use_regex = bool(rule.get("regex", False))

        if not find:
            continue
        flags = 0 if case_sensitive else re.IGNORECASE

        try:
            if action == "remove":
                pattern = find if use_regex else re.escape(find)
                result = re.sub(pattern, "", result, flags=flags)
            elif action == "replace":
                pattern = find if use_regex else re.escape(find)
                if use_regex:
                    result = re.sub(pattern, replacement, result, flags=flags)
                else:
                    result = re.sub(pattern, lambda _match: replacement, result, flags=flags)
            else:
                raise ValueError(f"Unknown rule action at position {index + 1}: {action}")
        except re.error as exc:
            raise ValueError(f"Invalid regular expression in rule {index + 1}: {exc}") from exc

    # Avoid Windows-invalid trailing spaces/dots while preserving intentional
    # internal spacing and punctuation.
    result = result.strip().rstrip(" .")
    if not result:
        raise ValueError(f"Rules would produce an empty name from: {name}")
    if result in {".", ".."}:
        raise ValueError(f"Rules would produce an invalid name from: {name}")

    return result + suffix


def validate_rules(rules: list[dict[str, Any]]) -> None:
    """Validate a rule preset before it is used or saved."""
    if not isinstance(rules, list):
        raise ValueError("Rules must be a list")
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise ValueError(f"Rule {index + 1} must be an object")
        if rule.get("action", "remove") not in {"remove", "replace"}:
            raise ValueError(f"Rule {index + 1} has an unsupported action")
        if not str(rule.get("find", "")):
            raise ValueError(f"Rule {index + 1}: search text cannot be empty")
        if rule.get("regex", False):
            try:
                re.compile(str(rule["find"]), 0 if rule.get("case_sensitive") else re.IGNORECASE)
            except re.error as exc:
                raise ValueError(f"Rule {index + 1}: invalid regular expression: {exc}") from exc
