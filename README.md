# Universal Renamer

A Windows-friendly desktop utility for safely renaming files and folders in bulk.

## Features

- Rename files and folders, including nested directories.
- Remove text, replace text, and apply regular-expression substitutions.
- Keep file extensions unchanged by default.
- Preview every proposed change before applying it.
- Detect duplicate targets and existing-name conflicts before changing anything.
- Undo the latest successful batch from its operation journal.
- Save and load rule presets as JSON.

## Requirements

- Python 3.10+
- PySide6

## Run

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

## Safety notes

The application changes names only; it does not modify file contents. Preview is required before applying a batch. Undo is available for the most recent batch while the renamed paths remain unchanged. Always keep backups of important data.

## Tests

```powershell
python -m unittest discover -s tests -v
```
