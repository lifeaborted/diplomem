import re
import subprocess
import os
import ast
from traceback import print_tb
import tempfile
import time
import signal
from functools import partial
from pathlib import Path
from PyQt6.QtCore import Qt, QStringListModel, pyqtSignal, QThread, QTimer
from PyQt6.QtSql import QSqlDatabase, QSqlQuery, QSqlError
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QPushButton, QTextEdit, QLabel,
    QFileDialog, QComboBox, QMessageBox, QHBoxLayout,
    QProgressBar, QGroupBox, QSplitter, QMainWindow,
    QApplication, QGridLayout, QLineEdit)
import shutil
import uuid
import logging

from ui import logger

DEFAULT_TIMEOUT = 5  # секунд
DB_PATH = {
    "labs": r"C:\\others\\Codes\\diplomTeachers\\Labs.db",
    "tests": r"C:\\others\\Codes\\diplomTeachers\\forTests.db"
}

class TestRunner(QThread):
    test_progress = pyqtSignal(int, int)  # Прогресс (текущий, всего)
    test_result = pyqtSignal(int, str, str, str, bool)  # (тест №, ввод, ожидаемый вывод, полученный вывод, результат)
    finished_all = pyqtSignal(bool)  # True если все тесты пройдены
    error_occurred = pyqtSignal(str)  # Сообщение об ошибке

    def __init__(self, code, language, lab_name, variant, timeout=DEFAULT_TIMEOUT):
        super().__init__()
        self.code = code
        self.language = language
        self.lab_name = lab_name
        self.variant = variant
        self.timeout = timeout
        self.is_running = False

    def run(self):
        self.is_running = True
        try:
            # Подключение к БД тестов
            testsdb = QSqlDatabase.addDatabase("QSQLITE", "test_thread_connection")
            testsdb.setDatabaseName(DB_PATH["tests"])
            if not testsdb.open():
                self.error_occurred.emit(f"Не удалось подключиться к БД тестов: {testsdb.lastError().text()}")
                return

            # Получение тестов
            table_name = self.lab_name.replace('"', '""')
            query = QSqlQuery(testsdb)

            query.prepare(f'SELECT input_data, output_data, comparison_type FROM "{table_name}" WHERE variant = ?')
            query.addBindValue(int(self.variant))

            if not query.exec():
                self.error_occurred.emit(f"Ошибка выполнения запроса: {query.lastError().text()}")
                testsdb.close()
                return

            # Подсчет общего количества тестов
            total_tests = 0
            tests = []
            while query.next():
                input_data = "\n".join(query.value(0).strip().split())
                print(input_data)
                expected_output = query.value(1).strip()
                comparison_type = query.value(2) or "exact"
                print(comparison_type)
                tests.append((input_data, expected_output, comparison_type))
                total_tests += 1

            if total_tests == 0:
                self.error_occurred.emit("Тесты не найдены для выбранного варианта")
                testsdb.close()
                return

            # Выполнение тестов
            all_passed = True
            for i, (input_data, expected_output, comparison_type) in enumerate(tests, 1):
                if not self.is_running:
                    break

                self.test_progress.emit(i, total_tests)

                try:
                    if self.language == "Python":
                        success, output = self.run_python_test(self.code, input_data, expected_output, comparison_type)
                    elif self.language == "C#":
                        success, output = self.run_csharp_test(self.code, input_data, expected_output, comparison_type)
                    else:
                        self.error_occurred.emit(f"Язык {self.language} не поддерживается")
                        all_passed = False
                        break

                    self.test_result.emit(i, input_data, expected_output, output, success)
                    all_passed = all_passed and success

                except Exception as e:
                    logger.error(f"Ошибка при выполнении теста {i}: {str(e)}")
                    self.test_result.emit(i, input_data, expected_output, f"Ошибка: {str(e)}", False)
                    all_passed = False

            testsdb.close()
            self.finished_all.emit(all_passed)

        except Exception as e:
            logger.error(f"Неожиданная ошибка в потоке тестирования: {str(e)}")
            self.error_occurred.emit(f"Неожиданная ошибка: {str(e)}")
        finally:
            self.is_running = False

    def stop(self):
        self.is_running = False

    def check_syntax(self, code: str):
        try:
            ast.parse(code)
            return True, "Синтаксис корректен"
        except SyntaxError as e:
            line_no = e.lineno
            offset = e.offset
            return False, f"Ошибка синтаксиса в строке {line_no}, позиция {offset}: {e}"

    def smart_compare(self, expected: str, actual: str, method: str = "exact") -> bool:
        expected = expected.strip()
        actual = actual.strip()

        def numbers_match():
            return re.sub(r"[()\\s]+", "", actual) == re.sub(r"[()\\s]+", "", expected)

        def normalized_match():
            return expected.split() == actual.split()

        matchers = {
            "numbers": numbers_match,
            "exact": lambda: expected == actual
        }

        return matchers.get(method, normalized_match)()

    def run_python_test(self, code: str, input_data: str, expected_output: str, compare_type: str) -> bool:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".py", mode="w", encoding="utf-8") as temp_file:
            temp_file.write(code)
            temp_filename = temp_file.name

        try:
            # Добавляем ограничения ресурсов для безопасности
            result = subprocess.run(
                ["python", temp_filename],
                input=input_data,
                text=True,
                capture_output=True,
                timeout=self.timeout,
                encoding="utf-8"
            )

            output = result.stdout.strip()
            if result.stderr:
                output += f"\n[STDERR]: {result.stderr.strip()}"

            success = (result.returncode == 0 and
                       self.smart_compare(expected_output, output, compare_type))

            return success, output
        except subprocess.TimeoutExpired:
            return False, f"Превышено время выполнения ({self.timeout} сек)"
        finally:
            try:
                os.remove(temp_filename)
            except:
                pass

    def run_csharp_test(self, code: str, input_data: str, expected_output: str, compare_type: str) -> tuple:
        project_name = f"TestApp_{uuid.uuid4().hex[:8]}"
        temp_dir = tempfile.mkdtemp()
        project_path = os.path.join(temp_dir, project_name)

        try:
            # Создаем новый проект
            create_result = subprocess.run(
                ["dotnet", "new", "console", "-n", project_name],
                cwd=temp_dir,
                capture_output=True,
                timeout=30
            )

            if create_result.returncode != 0:
                return False, f"Ошибка создания проекта C#: {create_result.stderr.decode('utf-8')}"

            # Записываем код в файл
            program_path = os.path.join(project_path, "Program.cs")
            with open(program_path, "w", encoding="utf-8") as f:
                f.write(code)

            # Компилируем
            build_result = subprocess.run(
                ["dotnet", "build", "-c", "Release"],
                cwd=project_path,
                capture_output=True,
                text=True,
                timeout=30
            )

            if build_result.returncode != 0:
                return False, f"Ошибка компиляции C#:\n{build_result.stderr}"

            # Запускаем
            run_result = subprocess.run(
                ["dotnet", "run", "--no-build", "-c", "Release"],
                cwd=project_path,
                input=input_data,
                capture_output=True,
                text=True,
                timeout=self.timeout
            )

            output = run_result.stdout.strip()
            if run_result.stderr:
                output += f"\n[STDERR]: {run_result.stderr.strip()}"

            success = (run_result.returncode == 0 and
                       self.smart_compare(expected_output, output, compare_type))

            return success, output

        except subprocess.TimeoutExpired:
            return False, f"Превышено время выполнения ({self.timeout} сек)"
        except Exception as e:
            return False, f"Ошибка при выполнении C# кода: {str(e)}"
        finally:
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except:
                pass