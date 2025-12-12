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

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    filename='code_checker.log'
)
logger = logging.getLogger('CodeChecker')

# Константы
DEFAULT_TIMEOUT = 100  # секунд
DB_PATH = {
    "labs": r"C:\\others\\Codes\\diplomTeachers\\Labs.db",
    "tests": r"C:\\others\\Codes\\diplomTeachers\\forTests.db"
}


# Класс для запуска тестов в отдельном потоке/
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

            print("получилось", output, "\n")
            print("ожидалось", expected_output, "\n")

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


# Главное окно приложения
class CodeCheckerApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.selected_lab = None
        self.test_runner = None
        self.config = self.load_config()
        self.initUI()
        self.load_lab_list()

    def load_config(self):
        """Загрузить настройки приложения"""
        # В будущем можно сделать загрузку из файла конфигурации
        return {
            "timeout": DEFAULT_TIMEOUT,
            "db_paths": DB_PATH,
            "recent_files": []
        }

    def save_config(self):
        """Сохранить настройки приложения"""
        # В будущем можно сделать сохранение в файл конфигурации
        pass

    def load_lab_list(self):
        """Загрузить список лабораторных работ из БД"""
        try:
            # Используем уникальное имя соединения
            labsdb = QSqlDatabase.addDatabase("QSQLITE", "labs_connection")
            labsdb.setDatabaseName(self.config["db_paths"]["labs"])

            if not labsdb.open():
                QMessageBox.critical(self, "Ошибка",
                                     f"Не удалось подключиться к БД лабораторных работ: {labsdb.lastError().text()}")
                return

            queryl = QSqlQuery(labsdb)
            if not queryl.exec("SELECT name FROM labs ORDER BY name"):
                QMessageBox.critical(self, "Ошибка", f"Ошибка запроса к БД: {queryl.lastError().text()}")
                labsdb.close()
                return

            self.lab_selector.clear()
            while queryl.next():
                self.lab_selector.addItem(queryl.value(0))

            labsdb.close()
            QSqlDatabase.removeDatabase("labs_connection")

            # Если есть лабораторные работы, выбираем первую по умолчанию
            if self.lab_selector.count() > 0:
                self.lab_selector.setCurrentIndex(0)
        except Exception as e:
            logger.error(f"Ошибка при загрузке списка лабораторных работ: {str(e)}")
            QMessageBox.critical(self, "Ошибка", f"Произошла ошибка при загрузке списка лабораторных работ: {str(e)}")

    def initUI(self):
        """Инициализация пользовательского интерфейса"""
        self.setWindowTitle("Система проверки лабораторных работ")
        self.setGeometry(100, 100, 1200, 800)

        # Создаем центральный виджет
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Главный компоновщик
        main_layout = QHBoxLayout(central_widget)

        # === ЛЕВАЯ ПАНЕЛЬ ===
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)

        # Группа выбора задания
        task_group = QGroupBox("Параметры задания")
        task_layout = QVBoxLayout()

        # Выбор лабораторной работы
        lab_layout = QVBoxLayout()
        lab_layout.addWidget(QLabel("Лабораторная работа:"))
        self.lab_selector = QComboBox()
        self.lab_selector.setPlaceholderText("Выберите лабораторную работу")
        self.lab_selector.currentTextChanged.connect(self.set_selected_lab)
        lab_layout.addWidget(self.lab_selector)
        task_layout.addLayout(lab_layout)

        # Выбор варианта
        variant_layout = QVBoxLayout()
        variant_layout.addWidget(QLabel("Вариант:"))
        self.variant_selector = QComboBox()
        self.variant_selector.setEnabled(False)
        variant_layout.addWidget(self.variant_selector)
        task_layout.addLayout(variant_layout)

        # Информация о языке программирования
        lang_layout = QVBoxLayout()
        lang_layout.addWidget(QLabel("Язык программирования:"))
        self.language_label = QLabel("Не определен")
        lang_layout.addWidget(self.language_label)
        task_layout.addLayout(lang_layout)

        task_group.setLayout(task_layout)
        left_layout.addWidget(task_group)

        # Группа работы с файлами
        file_group = QGroupBox("Файл решения")
        file_layout = QVBoxLayout()

        # Путь к файлу
        self.file_path_edit = QLineEdit()
        self.file_path_edit.setReadOnly(True)
        self.file_path_edit.setPlaceholderText("Путь к файлу...")
        file_layout.addWidget(self.file_path_edit)

        # Кнопки для работы с файлами
        file_buttons_layout = QHBoxLayout()
        self.load_button = QPushButton("Открыть файл")
        self.load_button.clicked.connect(self.load_file)
        file_buttons_layout.addWidget(self.load_button)
        file_layout.addLayout(file_buttons_layout)

        file_group.setLayout(file_layout)
        left_layout.addWidget(file_group)

        # Группа управления тестированием
        test_control_group = QGroupBox("Тестирование")
        test_control_layout = QVBoxLayout()

        # Кнопки управления тестированием
        run_buttons_layout = QHBoxLayout()
        self.run_button = QPushButton("Запустить тесты")
        self.run_button.clicked.connect(self.run_tests)
        run_buttons_layout.addWidget(self.run_button)

        self.stop_button = QPushButton("Остановить")
        self.stop_button.clicked.connect(self.stop_tests)
        self.stop_button.setEnabled(False)
        run_buttons_layout.addWidget(self.stop_button)
        test_control_layout.addLayout(run_buttons_layout)

        # Индикатор прогресса


        # Статус выполнения
        self.status_label = QLabel()
        test_control_layout.addWidget(self.status_label)

        test_control_group.setLayout(test_control_layout)
        left_layout.addWidget(test_control_group)

        # Добавляем растягивающийся элемент внизу левой панели
        left_layout.addStretch()

        # === ПРАВАЯ ПАНЕЛЬ ===
        right_panel = QSplitter(Qt.Orientation.Vertical)

        # Редактор кода
        code_group = QGroupBox("Код студента")
        code_layout = QVBoxLayout()
        self.code_display = QTextEdit()
        self.code_display.setPlaceholderText("Введите или загрузите код студента...")
        self.code_display.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        font = self.code_display.font()
        font.setFamily("Consolas")
        font.setPointSize(10)
        self.code_display.setFont(font)
        code_layout.addWidget(self.code_display)
        code_group.setLayout(code_layout)

        # Вывод результатов
        result_group = QGroupBox("Результаты тестирования")
        result_layout = QVBoxLayout()
        self.result_display = QTextEdit()
        self.result_display.setReadOnly(True)
        result_layout.addWidget(self.result_display)
        result_group.setLayout(result_layout)

        # Добавляем виджеты в сплиттер
        right_panel.addWidget(code_group)
        right_panel.addWidget(result_group)
        right_panel.setStretchFactor(0, 3)  # Редактор кода занимает больше места
        right_panel.setStretchFactor(1, 2)  # Вывод результатов занимает меньше места

        # Добавляем панели в главный компоновщик
        main_layout.addWidget(left_panel, 1)
        main_layout.addWidget(right_panel, 3)  # Правая панель в 3 раза шире

        # Настройка statusbar для дополнительной информации
        self.statusBar().showMessage("Готово")

    def set_selected_lab(self, lab_name):
        """Выбор лабораторной работы"""
        self.selected_lab = lab_name
        self.statusBar().showMessage(f"Выбрана лабораторная: {lab_name}")
        self.load_variants_for_lab()
        self.load_language_for_lab(lab_name)

    def load_language_for_lab(self, lab_name):
        """Загрузить язык программирования для выбранной лабораторной работы"""
        if not lab_name:
            self.language_label.setText("Не определен")
            return

        # Подключаемся к БД тестов
        testsdb = QSqlDatabase.addDatabase("QSQLITE", "language_connection")
        testsdb.setDatabaseName(self.config["db_paths"]["tests"])

        if not testsdb.open():
            QMessageBox.critical(self, "Ошибка", f"Не удалось подключиться к БД тестов: {testsdb.lastError().text()}")
            return

        query = QSqlQuery(testsdb)
        table_name = lab_name.replace('"', '""')

        # Запрашиваем язык программирования из столбца language
        if query.exec(f'PRAGMA table_info("{table_name}")'):
            # Проверяем наличие столбца language
            has_language_column = False
            while query.next():
                if query.value(1).lower() == "language":
                    has_language_column = True
                    break

            if has_language_column:
                # Если столбец существует, получаем значение
                language_query = QSqlQuery(testsdb)
                if language_query.exec(f'SELECT DISTINCT language FROM "{table_name}" LIMIT 1'):
                    if language_query.next():
                        language = language_query.value(0)
                        if language:
                            self.language_label.setText(language)
                        else:
                            self.language_label.setText("Python (по умолчанию)")
                    else:
                        self.language_label.setText("Python (по умолчанию)")
            else:
                self.language_label.setText("Python (по умолчанию)")
        else:
            QMessageBox.warning(self, "Предупреждение",
                                f"Не удалось получить информацию о языке программирования: {query.lastError().text()}")
            self.language_label.setText("Python (по умолчанию)")

        testsdb.close()
        QSqlDatabase.removeDatabase("language_connection")

    def load_variants_for_lab(self):
        """Загрузить варианты для выбранной лабораторной работы"""
        self.variant_selector.clear()
        self.variant_selector.setEnabled(False)

        if not self.selected_lab:
            return

        # Используем уникальное имя соединения
        testsdb = QSqlDatabase.addDatabase("QSQLITE", "variants_connection")
        testsdb.setDatabaseName(self.config["db_paths"]["tests"])

        if not testsdb.open():
            QMessageBox.critical(self, "Ошибка", f"Не удалось подключиться к БД тестов: {testsdb.lastError().text()}")
            return

        query = QSqlQuery(testsdb)
        table_name = self.selected_lab.replace('"', '""')

        if query.exec(f'SELECT DISTINCT variant FROM "{table_name}" ORDER BY variant'):
            variants_loaded = False
            while query.next():
                self.variant_selector.addItem(str(query.value(0)))
                variants_loaded = True

            if variants_loaded:
                self.variant_selector.setEnabled(True)
                # Выбираем первый вариант по умолчанию
                self.variant_selector.setCurrentIndex(0)
            else:
                QMessageBox.information(self, "Нет вариантов", "Для этой лабораторной нет вариантов.")
        else:
            QMessageBox.critical(self, "Ошибка", f"Ошибка при загрузке вариантов: {query.lastError().text()}")

        testsdb.close()
        QSqlDatabase.removeDatabase("variants_connection")

    def load_file(self):
        """Загрузить файл с кодом студента"""
        dialog = QFileDialog(self)
        dialog.setDirectory(str("C:\others\Codes"))  # Начинаем с папки Documents
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)

        # Определяем текущий язык программирования
        current_language = self.language_label.text().split()[0]  # Берем первое слово (Python или C#)

        # Фильтр файлов в зависимости от языка
        filters = {
            "Python": "Python Files (*.py);;All Files (*.*)",
            "C#": "C# Files (*.cs);;All Files (*.*)"
        }
        dialog.setNameFilter(filters.get(current_language, "All Files (*.*)"))

        dialog.setViewMode(QFileDialog.ViewMode.List)

        if dialog.exec():
            filenames = dialog.selectedFiles()
            if filenames:
                file_path = filenames[0]
                try:
                    with open(file_path, "r", encoding="utf-8") as file:
                        code = file.read()
                        self.code_display.setPlainText(code)

                    self.file_path_edit.setText(file_path)
                    self.statusBar().showMessage(f"Файл загружен: {file_path}")

                except Exception as e:
                    logger.error(f"Ошибка при открытии файла: {str(e)}")
                    QMessageBox.critical(self, "Ошибка", f"Не удалось открыть файл: {str(e)}")

    def run_tests(self):
        """Запустить тестирование кода"""
        if not self.selected_lab:
            self.show_status("⚠️ Не выбрана лабораторная работа", True)
            return

        code = self.code_display.toPlainText()
        variant = self.variant_selector.currentText()
        if not variant:
            self.show_status("⚠️ Не выбран вариант задания", True)
            return

        if not code.strip():
            self.result_display.setPlainText("Ошибка: код отсутствует")
            return

        # Получаем язык программирования из метки
        language_text = self.language_label.text()
        if "Python" in language_text:
            language = "Python"
        elif "C#" in language_text:
            language = "C#"
        else:
            language = "Python"  # По умолчанию Python

        # Проверяем синтаксис Python-кода
        if language == "Python":
            test_runner = TestRunner(None, None, None, None)  # Временный экземпляр для проверки синтаксиса
            syntax_check, syntax_message = test_runner.check_syntax(code)
            if not syntax_check:
                self.show_status("Ошибка синтаксиса", True)
                self.result_display.setPlainText(syntax_message)
                return

        # Очищаем окно результатов
        self.result_display.clear()


        # Создаем экземпляр класса TestRunner
        timeout = self.config["timeout"]  # Используем фиксированное значение таймаута
        self.test_runner = TestRunner(code, language, self.selected_lab, variant, timeout)

        # Подключаем сигналы

        self.test_runner.test_result.connect(self.display_test_result)
        self.test_runner.finished_all.connect(self.testing_finished)
        self.test_runner.error_occurred.connect(self.show_error)

        # Запускаем тестирование
        self.run_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.show_status("Запуск тестирования...", False)
        self.test_runner.start()

    def stop_tests(self):
        """Остановить тестирование"""
        if self.test_runner and self.test_runner.is_running:
            self.test_runner.stop()
            self.show_status("Тестирование остановлено пользователем", True)

    def display_test_result(self, test_num, input_data, expected, actual, success):
        """Отобразить результат теста"""
        result_text = f"{'✅' if success else '❌'} Тест {test_num}:\n"


        result_text += f"Входные данные:\n\n{input_data}\n\n"
        result_text += f"Полученный результат:\n\n{actual}\n"


        # Добавляем разделительную линию
        result_text += "-" * 50 + "\n"

        # Добавляем результат в окно вывода
        self.result_display.append(result_text)

    def testing_finished(self, all_passed):
        """Обработка завершения тестирования"""
        self.run_button.setEnabled(True)
        self.stop_button.setEnabled(False)

        if all_passed:
            self.show_status("Все тесты успешно пройдены!", False)
            self.result_display.append("✅ Все тесты успешно пройдены!")
        else:
            self.show_status("Не все тесты пройдены", True)
            self.result_display.append("⚠️ Не все тесты пройдены. Пожалуйста, проверьте результаты.")

    def show_error(self, error_message):
        """Отображение сообщения об ошибке"""
        self.result_display.append(f"\n❌ Ошибка: {error_message}")
        self.show_status(f"Ошибка: {error_message}", True)
        self.run_button.setEnabled(True)
        self.stop_button.setEnabled(False)

    def show_status(self, message, is_error=False):
        """Обновить статус в интерфейсе"""
        self.status_label.setText(message)
        if is_error:
            self.status_label.setStyleSheet("color: red")
        else:
            self.status_label.setStyleSheet("color: green")
        self.statusBar().showMessage(message)

    def closeEvent(self, event):
        """Обработка закрытия приложения"""
        # Останавливаем тестирование, если оно запущено
        if self.test_runner and self.test_runner.is_running:
            self.test_runner.stop()
            self.test_runner.wait(1000)  # Ждем завершения потока

        # Закрываем все соединения с БД
        for connection_name in QSqlDatabase.connectionNames():
            QSqlDatabase.removeDatabase(connection_name)

        # Сохраняем конфигурацию
        self.save_config()

        # Завершаем приложение
        event.accept()


