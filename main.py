import sys
from PyQt6.QtWidgets import QApplication
from ui import CodeCheckerApp

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = CodeCheckerApp()
    window.show()
    sys.exit(app.exec())
