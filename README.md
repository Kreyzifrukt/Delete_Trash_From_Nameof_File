# Universal Renamer

A Windows-friendly desktop application for safely renaming files and folders in bulk.

## What it can do

- Rename files and directories, including nested directories.
- Remove text, replace text, and use regular expressions.
- Apply multiple rules in order.
- Preserve file extensions by default, with an option to include them in processing.
- Preview every proposed name before applying changes.
- Detect duplicate destination names and existing-name conflicts.
- Undo the most recent successful batch using an operation journal.
- Save and load rule presets as JSON.
- Work with any file type because the application changes names only, not file contents.

## Requirements

- Windows 10/11 (the core engine is cross-platform)
- Python 3.10+
- PySide6

## Run from source

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

## Build a Windows executable

Run `build_windows.bat`. PyInstaller creates a folder-based build in `dist/UniversalRenamer/`.

## How to use

1. Select the folder whose contents should be processed.
2. Choose whether to include nested folders, files, and directory names.
3. Add one or more rules. Rules are applied from top to bottom.
4. Build the preview and inspect all proposed names and conflicts.
5. Apply the changes after confirming the summary.
6. Use the undo button to reverse the latest batch, provided the renamed paths have not since been moved or changed.

A rule can remove or replace text. Enable Regex to interpret the search field as a Python regular expression. Matching is case-insensitive by default; enable the case option to make it case-sensitive.

## Tests

```powershell
python -m compileall -q main.py renamer tests
python -m unittest discover -s tests -v
```

GitHub Actions runs the test suite on Windows and Linux.
