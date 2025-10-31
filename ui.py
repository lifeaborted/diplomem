from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QPushButton, QTextEdit, QLabel,
                             QFileDialog, QMessageBox, QLineEdit, QComboBox,
                             QTableWidget, QTableWidgetItem, QHBoxLayout, QHeaderView, QGroupBox, QFormLayout)
from PyQt6.QtSql import QSqlDatabase, QSqlQuery
from PyQt6.QtCore import Qt, qDebug

# Сопоставление русского текста и машинных названий
MATCHER_TRANSLATIONS = {
    "Точное совпадение": "exact",
    "Числовое сравнение": "numbers"
}

# Обратное отображение
REVERSE_TRANSLATIONS = {v: k for k, v in MATCHER_TRANSLATIONS.items()}

# Поддерживаемые языки программирования
PROGRAMMING_LANGUAGES = [
    "C#",
    "Python"
]


class CodeCheckerApp(QWidget):
    def __init__(self):
        super().__init__()
        self.init_db()
        self.initUI()
        self.load_test_cases()
        self.current_edit_id = None

    def init_db(self):
        self.db = QSqlDatabase.addDatabase("QSQLITE")
        self.db.setDatabaseName("Labs.db")
        if not self.db.open():
            QMessageBox.critical(self, "Ошибка", "Не удалось открыть базу данных Labs.db")
            return False

        query = QSqlQuery()
        # Убираем поле language из таблицы labs
        query.exec(
            "CREATE TABLE IF NOT EXISTS labs (id INTEGER PRIMARY KEY AUTOINCREMENT, unique_id TEXT, name TEXT)")

        self.db.close()

        self.db.setDatabaseName("forTests.db")
        if not self.db.open():
            QMessageBox.critical(self, "Ошибка", "Не удалось открыть базу данных forTests.db")
            return False

        return True

    def load_file(self):
        dialog = QFileDialog(self)
        dialog.setDirectory(r'C:\others\Codes\diplomTeachers')
        dialog.setFileMode(QFileDialog.FileMode.ExistingFiles)
        dialog.setNameFilter("Text Files (*.txt)")
        dialog.setViewMode(QFileDialog.ViewMode.List)

        if dialog.exec():
            filenames = dialog.selectedFiles()
            if filenames:
                file_path = filenames[0]
                with open(file_path, "r", encoding="utf-8") as file:
                    lines = file.readlines()
                    for line in lines:
                        parts = line.strip().split('|')
                        print(parts)
                self.name_input.setText(parts[0])
                self.id_input.setText(parts[1])
                self.variant_selector.setText(parts[2])
                self.input_edit.setText(parts[3])
                self.output_edit.setText(parts[4])
                if len(parts) >= 5 and parts[5] in REVERSE_TRANSLATIONS:
                    self.comparison_selector.setCurrentText(REVERSE_TRANSLATIONS[parts[5]])
                self.language_selector.setCurrentText(parts[6])

    def initUI(self):
        self.setWindowTitle("Добавление и управление тест-кейсами")
        self.setMinimumSize(900, 600)

        main_layout = QVBoxLayout()

        # Верхняя часть с формой и управлением
        form_container = QHBoxLayout()

        # Левая колонка - основные поля ввода
        left_form = QVBoxLayout()

        # Группировка базовой информации
        basic_group = QGroupBox("Основная информация")
        basic_layout = QFormLayout()

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("lab1...")
        self.id_input = QLineEdit()
        self.id_input.setPlaceholderText("...")
        self.variant_selector = QLineEdit()
        self.variant_selector.setPlaceholderText("...")
        self.language_selector = QComboBox()
        self.language_selector.addItems(PROGRAMMING_LANGUAGES)
        self.load_button = QPushButton("Добавить")
        self.load_button.clicked.connect(self.load_file)

        basic_layout.addRow("Название тест-кейса:", self.name_input)
        basic_layout.addRow("Номер работы:", self.id_input)
        basic_layout.addRow("Вариант:", self.variant_selector)
        basic_layout.addRow("Язык программирования:", self.language_selector)
        file_label = QLabel("Добавить тест-кейс из файла:")
        basic_layout.addRow(file_label, self.load_button)

        # basic_layout_layout.addWidget(self.load_button)

        basic_group.setLayout(basic_layout)

        left_form.addWidget(basic_group)

        # Правая колонка - данные и сравнение
        right_form = QVBoxLayout()

        # Группа настроек сравнения
        compare_group = QGroupBox("Параметры сравнения")
        compare_layout = QFormLayout()

        self.comparison_selector = QComboBox()
        self.comparison_selector.addItems(list(MATCHER_TRANSLATIONS.keys()))

        compare_layout.addRow("Тип сравнения результата:", self.comparison_selector)
        compare_group.setLayout(compare_layout)

        right_form.addWidget(compare_group)

        # Группа данных тест-кейса
        data_group = QGroupBox("Данные тест-кейса")
        data_layout = QVBoxLayout()

        input_label = QLabel("Входные данные:")
        self.input_edit = QTextEdit()
        self.input_edit.setPlaceholderText("1 2 3...")

        expected_label = QLabel("Ожидаемый результат:")
        self.output_edit = QTextEdit()
        self.output_edit.setPlaceholderText("4 5 6...")

        data_layout.addWidget(input_label)
        data_layout.addWidget(self.input_edit)
        data_layout.addWidget(expected_label)
        data_layout.addWidget(self.output_edit)

        data_group.setLayout(data_layout)
        right_form.addWidget(data_group)

        # Добавляем колонки в контейнер формы
        form_container.addLayout(left_form, 1)
        form_container.addLayout(right_form, 2)

        # Кнопки управления
        buttons_layout = QHBoxLayout()

        self.add_button = QPushButton("Добавить тест-кейс")
        self.add_button.clicked.connect(self.add_test_case)
        self.update_button = QPushButton("Обновить тест-кейс")
        self.update_button.clicked.connect(self.update_test_case)
        self.update_button.setEnabled(False)
        self.cancel_button = QPushButton("Отмена")
        self.cancel_button.clicked.connect(self.cancel_edit)
        self.cancel_button.setEnabled(False)

        buttons_layout.addWidget(self.add_button)
        buttons_layout.addWidget(self.update_button)
        buttons_layout.addWidget(self.cancel_button)



        # Таблица с существующими тест-кейсами
        table_label = QLabel("Существующие тест-кейсы:")
        self.test_cases_table = QTableWidget()
        self.test_cases_table.setColumnCount(8)
        self.test_cases_table.setHorizontalHeaderLabels([
            "Название", "ID работы", "Язык", "Вариант", "Входные данные",
            "Ожидаемый результат", "Тип сравнения", "Действия"
        ])
        self.test_cases_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.test_cases_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.test_cases_table.cellDoubleClicked.connect(self.on_table_double_click)

        # Добавляем все в главный макет
        main_layout.addLayout(form_container)
        main_layout.addLayout(buttons_layout)

        main_layout.addWidget(table_label)
        main_layout.addWidget(self.test_cases_table)

        # Применяем макет к основному виджету вместо использования setCentralWidget
        self.setLayout(main_layout)

    def load_test_cases(self):
        def create_centered_item(text, font_size=14):
            font = QFont()
            font.setPointSize(font_size)
            item = QTableWidgetItem(text)
            item.setFont(font)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            return item

        if not self.db.isOpen():
            if not self.db.open():
                QMessageBox.critical(self, "Ошибка", "Не удалось открыть базу данных")
                return

        # Получаем список таблиц из forTests.db
        self.db.setDatabaseName("forTests.db")
        if not self.db.open():
            QMessageBox.critical(self, "Ошибка", "Не удалось открыть базу данных forTests.db")
            return

        query = QSqlQuery("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        tables = []
        while query.next():
            tables.append(query.value(0))

        # Переходим к Labs.db для получения идентификаторов
        self.db.close()
        self.db.setDatabaseName("Labs.db")
        if not self.db.open():
            QMessageBox.critical(self, "Ошибка", "Не удалось открыть базу данных Labs.db")
            return



        self.db.close()

        # Снова открываем forTests.db для получения тест-кейсов
        self.db.setDatabaseName("forTests.db")
        if not self.db.open():
            QMessageBox.critical(self, "Ошибка", "Не удалось открыть базу данных forTests.db")
            return

        self.test_cases_table.setRowCount(0)

        for table in tables:
            query = QSqlQuery(
                f'SELECT id, lab_id, variant, input_data, output_data, comparison_type, language FROM "{table}"')
            while query.next():
                row_position = self.test_cases_table.rowCount()
                self.test_cases_table.insertRow(row_position)

                # Название таблицы
                self.test_cases_table.setItem(row_position, 0, create_centered_item(table))

                # ID работы
                self.test_cases_table.setItem(row_position, 1, create_centered_item(str(query.value(1))))

                # Язык программирования
                language = query.value(6) if query.value(6) else "Не указан"
                self.test_cases_table.setItem(row_position, 2, create_centered_item(language))

                # Вариант
                self.test_cases_table.setItem(row_position, 3, create_centered_item(str(query.value(2))))

                # Входные данные
                input_data = query.value(3)
                self.test_cases_table.setItem(row_position, 4, create_centered_item(input_data))

                # Ожидаемый результат
                output_data = query.value(4)
                self.test_cases_table.setItem(row_position, 5, create_centered_item(output_data))

                # Тип сравнения
                comparison_type = REVERSE_TRANSLATIONS.get(query.value(5), query.value(5))
                self.test_cases_table.setItem(row_position, 6, create_centered_item(comparison_type))

                # Кнопки действий
                action_widget = QWidget()
                action_layout = QVBoxLayout(action_widget)
                action_layout.setContentsMargins(5, 2, 5, 2)
                action_layout.setSpacing(5)

                edit_btn = QPushButton("Редактировать")
                edit_btn.setStyleSheet("padding: 2px 5px;")
                edit_btn.clicked.connect(lambda _, r=row_position: self.edit_test_case(r))
                action_layout.addWidget(edit_btn)

                delete_btn = QPushButton("Удалить")
                delete_btn.setStyleSheet("padding: 2px 5px;")
                delete_btn.clicked.connect(lambda _, r=row_position: self.delete_test_case(r))
                action_layout.addWidget(delete_btn)

                self.test_cases_table.setCellWidget(row_position, 7, action_widget)
                self.test_cases_table.setRowHeight(row_position, 65)

    def add_test_case(self):
        variant = self.variant_selector.text().strip()
        name = self.name_input.text().strip()
        lab_id = self.id_input.text().strip()
        language = self.language_selector.currentText()
        input_data = self.input_edit.toPlainText().strip()
        output_data = self.output_edit.toPlainText().strip()
        comparison_type_display = self.comparison_selector.currentText()
        comparison_type = MATCHER_TRANSLATIONS.get(comparison_type_display, "Точное совпадение")

        if not name or not output_data:
            QMessageBox.warning(self, "Ошибка", "Все поля должны быть заполнены.")
            return

        # Работа с Labs.db - только unique_id и name
        self.db.setDatabaseName("Labs.db")
        if not self.db.open():
            QMessageBox.critical(self, "Ошибка", "Не удалось открыть базу данных Labs.db")
            return

        query = QSqlQuery()

        if not lab_id:
            query.prepare("SELECT unique_id FROM labs WHERE name=?")
            query.addBindValue(name)
            if query.exec() and query.next():
                lab_id = query.value(0)
            else:
                query.prepare("INSERT INTO labs (name) VALUES (?)")
                query.addBindValue(name)
                if not query.exec():
                    QMessageBox.critical(self, "Ошибка", f"Ошибка при добавлении в Labs.db: {query.lastError().text()}")
                    return
                lab_id = query.lastInsertId()
        else:
            query.prepare("INSERT OR IGNORE INTO labs (unique_id, name) VALUES (?, ?)")
            query.addBindValue(lab_id)
            query.addBindValue(name)
            if not query.exec():
                QMessageBox.critical(self, "Ошибка", f"Ошибка при добавлении в Labs.db: {query.lastError().text()}")
                return

        self.db.close()

        # Работа с forTests.db
        self.db.setDatabaseName("forTests.db")
        if not self.db.open():
            QMessageBox.critical(self, "Ошибка", "Не удалось открыть базу данных forTests.db")
            return

        table_name = name.replace('"', '""')
        query.exec(f'''
            CREATE TABLE IF NOT EXISTS "{table_name}" (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lab_id INTEGER,
                variant INTEGER NOT NULL,
                input_data TEXT NOT NULL,
                output_data TEXT NOT NULL,
                comparison_type TEXT DEFAULT 'exact',
                language TEXT
            )
        ''')

        query.prepare(f'''
            INSERT INTO "{table_name}" (lab_id, variant, input_data, output_data, comparison_type, language)
            VALUES (?, ?, ?, ?, ?, ?)
        ''')
        query.addBindValue(lab_id)
        query.addBindValue(int(variant))
        query.addBindValue(input_data)
        query.addBindValue(output_data)
        query.addBindValue(comparison_type)
        query.addBindValue(language)

        if not query.exec():
            QMessageBox.critical(self, "Ошибка", f"Ошибка при добавлении тест-кейса: {query.lastError().text()}")
        else:
            QMessageBox.information(self, "Успех", "Тест-кейс добавлен!")
            self.load_test_cases()
            self.clear_form()

    def delete_test_case(self, row):
        try:
            table_name = self.test_cases_table.item(row, 0).text()
            lab_id = self.test_cases_table.item(row, 1).text()
            language = self.test_cases_table.item(row, 2).text()
            variant = self.test_cases_table.item(row, 3).text()
            input_data = self.test_cases_table.item(row, 4).text()
            output_data = self.test_cases_table.item(row, 5).text()
            comparison = MATCHER_TRANSLATIONS.get(self.test_cases_table.item(row, 6).text(), "exact")
            print(comparison)

            reply = QMessageBox.question(
                self, 'Подтверждение',
                f'Вы уверены, что хотите удалить тест-кейс из таблицы {table_name}?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )

            if reply == QMessageBox.StandardButton.Yes:
                # Удаляем из forTests.db
                self.db.setDatabaseName("forTests.db")
                if not self.db.open():
                    QMessageBox.critical(self, "Ошибка", "Не удалось открыть базу данных forTests.db")
                    return

                query = QSqlQuery()
                if not query.exec(f'DELETE FROM "{table_name}" WHERE lab_id="{lab_id}" and variant="{variant}" and input_data="{input_data}" and output_data="{output_data}" and comparison_type="{comparison}" and language="{language}"'):
                    QMessageBox.critical(self, "Ошибка", f"Ошибка при удалении: {query.lastError().text()}")
                    return

                # Проверяем, остались ли еще записи в таблице
                query.exec(f'SELECT COUNT(*) FROM "{table_name}"')
                if query.next() and query.value(0) == 0:
                    # Если таблица пустая, удаляем ее
                    query.exec(f'DROP TABLE "{table_name}"')

                self.db.close()
                self.db.setDatabaseName("Labs.db")
                if not self.db.open():
                    QMessageBox.critical(self, "Ошибка", "Не удалось открыть базу данных Labs.db")
                    return

                query.exec(f'DELETE FROM labs WHERE unique_id="{lab_id}"')

                QMessageBox.information(self, "Успех", "Тест-кейс удален!")
                self.load_test_cases()
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Произошла ошибка при удалении: {str(e)}")

    def on_table_double_click(self, row, column):
        if column < 7:
            self.edit_test_case(row)

    def edit_test_case(self, row):

        try:
            table_name = self.test_cases_table.item(row, 0).text()
            lab_id = self.test_cases_table.item(row, 1).text()
            language = self.test_cases_table.item(row, 2).text()
            variant = self.test_cases_table.item(row, 3).text()
            input_data = self.test_cases_table.item(row, 4).text()
            output_data = self.test_cases_table.item(row, 5).text()
            comparison_type = self.test_cases_table.item(row, 6).text()
            old_comparison_type = MATCHER_TRANSLATIONS.get(comparison_type)
            print("proverka", old_comparison_type)

                # Сохраняем все значения для последующего обновления
            self.current_edit_record = {
                'table_name': table_name,
                'lab_id': lab_id,
                'language': language,
                'variant': variant,
                'input_data': input_data,
                'output_data': output_data,
                'comparison_type': old_comparison_type
            }

            self.name_input.setText(table_name)
            self.id_input.setText(lab_id)
            self.language_selector.setCurrentText(language)
            self.variant_selector.setText(variant)
            self.input_edit.setPlainText(input_data)
            self.output_edit.setPlainText(output_data)
            self.comparison_selector.setCurrentText(comparison_type)
            print("отображается", comparison_type)

            self.add_button.setEnabled(False)
            self.update_button.setEnabled(True)
            self.cancel_button.setEnabled(True)

        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Произошла ошибка при редактировании: {str(e)}")

    def update_test_case(self):
        if not hasattr(self, 'current_edit_record'):
            QMessageBox.warning(self, "Ошибка", "Нет записи для обновления")
            return

        old_record = self.current_edit_record
        table_name = old_record['table_name']
        lab_id = old_record['lab_id']
        old_variant = old_record['variant']

        # Новые значения
        new_name = self.name_input.text().strip()
        new_lab_id = self.id_input.text().strip()
        new_language = self.language_selector.currentText()
        new_variant = self.variant_selector.text().strip()
        new_input_data = self.input_edit.toPlainText().strip()
        new_output_data = self.output_edit.toPlainText().strip()
        comparison_type_display = self.comparison_selector.currentText()
        new_comparison_type = MATCHER_TRANSLATIONS.get(comparison_type_display, "exact")

        if not new_name or not new_output_data:
            QMessageBox.warning(self, "Ошибка", "Все поля должны быть заполнены.")
            return

        try:
            # Обновляем Labs.db - только unique_id и name
            self.db.setDatabaseName("Labs.db")
            if not self.db.open():
                QMessageBox.critical(self, "Ошибка", "Не удалось открыть базу данных Labs.db")
                return

            query = QSqlQuery()
            query.prepare("UPDATE labs SET name=?, unique_id=? WHERE unique_id=?")
            query.addBindValue(new_name)
            query.addBindValue(new_lab_id)
            query.addBindValue(lab_id)
            if not query.exec():
                QMessageBox.critical(self, "Ошибка", f"Ошибка при обновлении Labs.db: {query.lastError().text()}")
                return

            self.db.close()

            # Обновляем forTests.db
            self.db.setDatabaseName("forTests.db")
            if not self.db.open():
                QMessageBox.critical(self, "Ошибка", "Не удалось открыть базу данных forTests.db")
                return

            # Если изменилось имя таблицы, переносим данные в новую таблицу
            if new_name != table_name:
                # Создаем новую таблицу
                new_table_name = new_name.replace('"', '""')
                query.exec(f'''
                    CREATE TABLE IF NOT EXISTS "{new_table_name}" (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        lab_id INTEGER,
                        variant INTEGER NOT NULL,
                        input_data TEXT NOT NULL,
                        output_data TEXT NOT NULL,
                        comparison_type TEXT DEFAULT 'exact',
                        language TEXT
                    )
                ''')

                # Переносим данные
                query.prepare(f'''
                    INSERT INTO "{new_table_name}" (lab_id, variant, input_data, output_data, comparison_type, language)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''')
                query.addBindValue(new_lab_id)
                query.addBindValue(int(new_variant))
                query.addBindValue(new_input_data)
                query.addBindValue(new_output_data)
                query.addBindValue(new_comparison_type)
                query.addBindValue(new_language)

                if not query.exec():
                    QMessageBox.critical(self, "Ошибка", f"Ошибка при переносе данных: {query.lastError().text()}")
                    return

                # Удаляем старую запись (или всю таблицу, если это последняя запись)
                query = QSqlQuery()
                query.prepare(f'''
                    DELETE FROM "{table_name}" 
                    WHERE lab_id=? AND variant=? AND input_data=? AND output_data=? AND comparison_type=?
                ''')
                query.addBindValue(lab_id)
                query.addBindValue(int(old_variant))
                query.addBindValue(old_record['input_data'])
                query.addBindValue(old_record['output_data'])
                query.addBindValue(old_record['comparison_type'])

                if not query.exec():
                    QMessageBox.critical(self, "Ошибка",
                                         f"Ошибка при удалении старых данных: {query.lastError().text()}")
                    return

                # Проверяем, остались ли записи в старой таблице
                check_query = QSqlQuery(f'SELECT COUNT(*) FROM "{table_name}"')
                if check_query.next() and check_query.value(0) == 0:
                    # Если записей нет, удаляем таблицу
                    query.exec(f'DROP TABLE "{table_name}"')
            else:
                # Просто обновляем запись
                query.prepare(f'''
                    UPDATE "{table_name}" 
                    SET lab_id=?, variant=?, input_data=?, output_data=?, comparison_type=?, language=?
                    WHERE lab_id=? AND variant=? AND input_data=? AND output_data=? AND comparison_type=? and language=?
                ''')
                query.addBindValue(new_lab_id)
                query.addBindValue(int(new_variant))
                query.addBindValue(new_input_data)
                query.addBindValue(new_output_data)
                query.addBindValue(new_comparison_type)
                query.addBindValue(new_language)
                # Условия для поиска старой записи
                query.addBindValue(lab_id)
                query.addBindValue(int(old_variant))
                query.addBindValue(old_record['input_data'])
                query.addBindValue(old_record['output_data'])
                query.addBindValue(old_record['comparison_type'])
                query.addBindValue(old_record['language'])

                if not query.exec():
                    QMessageBox.critical(self, "Ошибка", f"Ошибка при обновлении: {query.lastError().text()}")
                    return

            QMessageBox.information(self, "Успех", "Тест-кейс обновлен!")
            self.cancel_edit()
            self.load_test_cases()
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Произошла ошибка при обновлении: {str(e)}")

    def cancel_edit(self):
        self.current_edit_id = None
        self.clear_form()
        self.add_button.setEnabled(True)
        self.update_button.setEnabled(False)
        self.cancel_button.setEnabled(False)

    def clear_form(self):
        self.name_input.clear()
        self.id_input.clear()
        self.language_selector.setCurrentIndex(0)
        self.variant_selector.clear()
        self.input_edit.clear()
        self.output_edit.clear()
        self.comparison_selector.setCurrentIndex(0)

    def closeEvent(self, event):
        if self.db.isOpen():
            self.db.close()
        event.accept()