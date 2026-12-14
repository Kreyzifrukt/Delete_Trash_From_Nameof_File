"""Application entry point."""
import sys
from PySide6.QtWidgets import QApplication
from renamer.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Universal Renamer")
    app.setOrganizationName("Kreyzifrukt")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
