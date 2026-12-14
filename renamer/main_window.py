"""Main Ukrainian-language desktop interface."""
from __future__ import annotations
import json
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)
from .operations import RenameError, apply_batch, undo_last_batch
from .scanner import RenameItem, build_preview


class MainWindow(QMainWindow):
    """Window for creating rules, previewing and applying changes."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Universal Renamer")
        self.resize(1050, 700)
        self.root: Path | None = None
        self.preview: list[RenameItem] = []
        self.journal_path = Path.home() / ".universal_renamer" / "history.json"
        self._build_ui()

    def _build_ui(self) -> None:
        central = QWidget()
        layout = QVBoxLayout(central)
        title = QLabel("Universal Renamer")
        title.setStyleSheet("font-size: 22px; font-weight: 600;")
        layout.addWidget(title)
        layout.addWidget(QLabel("Масове перейменування файлів і папок без зміни їхнього вмісту."))

        folder_row = QHBoxLayout()
        self.folder_label = QLabel("Папку не вибрано")
        self.folder_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        choose = QPushButton("Вибрати папку")
        choose.clicked.connect(self._choose_folder)
        folder_row.addWidget(self.folder_label, 1)
        folder_row.addWidget(choose)
        layout.addLayout(folder_row)

        options = QHBoxLayout()
        self.recursive = QCheckBox("Включно з вкладеними папками")
        self.recursive.setChecked(True)
        self.include_files = QCheckBox("Файли")
        self.include_files.setChecked(True)
        self.include_dirs = QCheckBox("Папки")
        self.include_dirs.setChecked(True)
        self.keep_extension = QCheckBox("Не змінювати розширення файлів")
        self.keep_extension.setChecked(True)
        for widget in (self.recursive, self.include_files, self.include_dirs, self.keep_extension):
            options.addWidget(widget)
        options.addStretch(1)
        layout.addLayout(options)

        layout.addWidget(QLabel("Правила обробки назв (згори вниз)"))
        self.rules_table = QTableWidget(0, 5)
        self.rules_table.setHorizontalHeaderLabels(["Дія", "Знайти", "Замінити на", "Regex", "Регістр"])
        self.rules_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.rules_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.rules_table.setMaximumHeight(190)
        layout.addWidget(self.rules_table)

        rule_buttons = QHBoxLayout()
        for label, callback in (
            ("Додати правило", self._add_rule),
            ("Видалити вибране", self._remove_rule),
            ("Зберегти правила", self._save_rules),
            ("Завантажити правила", self._load_rules),
        ):
            button = QPushButton(label)
            button.clicked.connect(callback)
            rule_buttons.addWidget(button)
        rule_buttons.addStretch(1)
        layout.addLayout(rule_buttons)

        actions = QHBoxLayout()
        preview_button = QPushButton("Побудувати попередній перегляд")
        preview_button.clicked.connect(self._build_preview)
        self.apply_button = QPushButton("Застосувати перейменування")
        self.apply_button.setEnabled(False)
        self.apply_button.clicked.connect(self._apply_changes)
        undo_button = QPushButton("Скасувати останню операцію")
        undo_button.clicked.connect(self._undo)
        actions.addWidget(preview_button)
        actions.addWidget(self.apply_button)
        actions.addWidget(undo_button)
        layout.addLayout(actions)

        self.status_label = QLabel("Спочатку виберіть папку та додайте правила.")
        layout.addWidget(self.status_label)
        self.preview_table = QTableWidget(0, 4)
        self.preview_table.setHorizontalHeaderLabels(["Поточна назва", "Нова назва", "Тип", "Стан"])
        self.preview_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.preview_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.preview_table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.preview_table, 1)
        self.setCentralWidget(central)
        self._add_rule()
        self.rules_table.cellChanged.connect(self._invalidate_preview)
        for option in (self.recursive, self.include_files, self.include_dirs, self.keep_extension):
            option.toggled.connect(self._invalidate_preview)

    def _choose_folder(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Виберіть папку")
        if selected:
            self.root = Path(selected)
            self.folder_label.setText(str(self.root))
            self._clear_preview()

    def _add_rule(self) -> None:
        row = self.rules_table.rowCount()
        self.rules_table.insertRow(row)
        action = QComboBox()
        action.addItem("Видалити", "remove")
        action.addItem("Замінити", "replace")
        self.rules_table.setCellWidget(row, 0, action)
        self.rules_table.setItem(row, 1, QTableWidgetItem(""))
        self.rules_table.setItem(row, 2, QTableWidgetItem(""))
        regex = QCheckBox()
        case = QCheckBox()
        regex.setToolTip("Застосовувати як регулярний вираз")
        case.setToolTip("Враховувати великі та малі літери")
        self.rules_table.setCellWidget(row, 3, regex)
        self.rules_table.setCellWidget(row, 4, case)
        action.currentIndexChanged.connect(self._invalidate_preview)
        regex.toggled.connect(self._invalidate_preview)
        case.toggled.connect(self._invalidate_preview)
        self._invalidate_preview()

    def _remove_rule(self) -> None:
        row = self.rules_table.currentRow()
        if row >= 0:
            self.rules_table.removeRow(row)
            self._invalidate_preview()

    def _read_rules(self) -> list[dict]:
        rules = []
        for row in range(self.rules_table.rowCount()):
            action = self.rules_table.cellWidget(row, 0)
            regex = self.rules_table.cellWidget(row, 3)
            case = self.rules_table.cellWidget(row, 4)
            find_item = self.rules_table.item(row, 1)
            replace_item = self.rules_table.item(row, 2)
            find = find_item.text() if find_item else ""
            if find:
                rules.append({
                    "action": action.currentData(),
                    "find": find,
                    "replace": replace_item.text() if replace_item else "",
                    "regex": regex.isChecked(),
                    "case_sensitive": case.isChecked(),
                })
        if not rules:
            raise ValueError("Додайте хоча б одне непорожнє правило.")
        return rules

    def _save_rules(self) -> None:
        try:
            rules = self._read_rules()
            path, _ = QFileDialog.getSaveFileName(self, "Зберегти правила", "rules.json", "JSON (*.json)")
            if path:
                Path(path).write_text(json.dumps(rules, ensure_ascii=False, indent=2), encoding="utf-8")
                self.status_label.setText("Правила збережено.")
        except (ValueError, OSError) as exc:
            self._show_error(str(exc))

    def _load_rules(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Завантажити правила", "", "JSON (*.json)")
        if not path:
            return
        try:
            rules = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(rules, list):
                raise ValueError("Файл правил має містити список.")
            self.rules_table.setRowCount(0)
            for rule in rules:
                if not isinstance(rule, dict) or not rule.get("find"):
                    raise ValueError("Файл містить некоректне правило.")
                self._add_rule()
                row = self.rules_table.rowCount() - 1
                action = self.rules_table.cellWidget(row, 0)
                action.setCurrentIndex(max(0, action.findData(rule.get("action", "remove"))))
                self.rules_table.item(row, 1).setText(str(rule.get("find", "")))
                self.rules_table.item(row, 2).setText(str(rule.get("replace", "")))
                self.rules_table.cellWidget(row, 3).setChecked(bool(rule.get("regex", False)))
                self.rules_table.cellWidget(row, 4).setChecked(bool(rule.get("case_sensitive", False)))
            self.status_label.setText("Правила завантажено.")
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            self._show_error(str(exc))

    def _build_preview(self) -> None:
        if self.root is None:
            self._show_error("Спочатку виберіть робочу папку.")
            return
        try:
            self.preview = build_preview(
                self.root, self._read_rules(), recursive=self.recursive.isChecked(),
                include_files=self.include_files.isChecked(),
                include_directories=self.include_dirs.isChecked(),
                keep_extension=self.keep_extension.isChecked(),
            )
            self._render_preview()
        except (OSError, ValueError) as exc:
            self._show_error(str(exc))

    def _render_preview(self) -> None:
        self.preview_table.setRowCount(len(self.preview))
        conflicts = 0
        for row, item in enumerate(self.preview):
            self.preview_table.setItem(row, 0, QTableWidgetItem(str(item.source)))
            self.preview_table.setItem(row, 1, QTableWidgetItem(str(item.target)))
            self.preview_table.setItem(row, 2, QTableWidgetItem("Папка" if item.is_directory else "Файл"))
            self.preview_table.setItem(row, 3, QTableWidgetItem(item.message if item.status != "ready" else "Готово"))
            if item.status != "ready":
                conflicts += 1
        ready = len(self.preview) - conflicts
        self.status_label.setText(f"Змін: {len(self.preview)} | Готово: {ready} | Конфліктів: {conflicts}")
        self.apply_button.setEnabled(bool(self.preview) and conflicts == 0)

    def _apply_changes(self) -> None:
        if not self.preview:
            return
        answer = QMessageBox.question(
            self, "Підтвердження",
            f"Перейменувати {len(self.preview)} елементів? Вміст файлів не змінюватиметься.",
        )
        if answer != QMessageBox.Yes:
            return
        try:
            changed = apply_batch(self.preview, self.journal_path)
            self.status_label.setText(f"Успішно перейменовано: {len(changed)}. Операцію можна скасувати.")
            self._clear_preview()
        except (RenameError, OSError) as exc:
            self._show_error(str(exc))

    def _undo(self) -> None:
        try:
            count = undo_last_batch(self.journal_path)
            self.status_label.setText(f"Скасовано перейменувань: {count}.")
            self._clear_preview()
        except (RenameError, OSError) as exc:
            self._show_error(str(exc))

    def _clear_preview(self) -> None:
        self.preview.clear()
        self.preview_table.setRowCount(0)
        self.apply_button.setEnabled(False)

    def _invalidate_preview(self, *_args) -> None:
        """Discard an outdated preview whenever its inputs change."""
        if self.preview:
            self._clear_preview()
            self.status_label.setText("Налаштування змінено. Побудуйте перегляд ще раз.")

    def _show_error(self, message: str) -> None:
        QMessageBox.critical(self, "Помилка", message)
