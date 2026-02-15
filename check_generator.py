import os
import json
import pandas as pd
import pdfkit
import platform
import subprocess
from typing import List, Dict, Any, Optional

# Константы директорий
DATA_DIR = 'data'
TEMPLATES_DIR = 'templates'
OUTPUT_DIR = 'output'
FONTS_DIR = 'fonts'


def ensure_dir(path: str) -> None:
    """Создает директорию, если она не существует."""
    if not os.path.exists(path):
        os.makedirs(path)


def get_files(directory: str, extension: str) -> List[str]:
    """Возвращает список файлов с указанным расширением в директории."""
    if not os.path.exists(directory):
        return []
    return [f for f in os.listdir(directory) if f.lower().endswith(extension.lower())]


def load_data(filename: str) -> List[Dict[str, Any]]:
    """
    Загружает данные из CSV или JSON файла.
    Возвращает список словарей.
    """
    filepath = os.path.join(DATA_DIR, filename)
    _, ext = os.path.splitext(filename)

    try:
        if ext == '.csv':
            # Чтение CSV через pandas
            df = pd.read_csv(filepath)
            return df.to_dict('records')
        elif ext == '.json':
            # Чтение JSON стандартной библиотекой
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
                elif isinstance(data, dict):
                    # Если JSON это объект, пытаемся найти список внутри
                    for value in data.values():
                        if isinstance(value, list):
                            return value
            return []
    except Exception as e:
        print(f"Ошибка при чтении файла {filename}: {e}")
        return []


def load_template(filename: str) -> str:
    """Считывает HTML-шаблон в строку."""
    with open(os.path.join(TEMPLATES_DIR, filename), 'r', encoding='utf-8') as f:
        return f.read()


def get_wkhtmltopdf_config():
    """Возвращает конфигурацию для pdfkit, найдя wkhtmltopdf.exe."""
    wkhtmltopdf_path = 'wkhtmltopdf.exe'
    
    # Проверяем текущую папку
    if not os.path.exists(wkhtmltopdf_path):
        # Проверяем Program Files
        program_files = os.environ.get('ProgramFiles', 'C:\\Program Files')
        default_path = os.path.join(program_files, 'wkhtmltopdf', 'bin', 'wkhtmltopdf.exe')
        if os.path.exists(default_path):
            wkhtmltopdf_path = default_path
        else:
            # Если не найден, вернем None (попробует найти в PATH или выдаст ошибку)
            return None
            
    return pdfkit.configuration(wkhtmltopdf=wkhtmltopdf_path)


def generate_pdf(record: Dict[str, Any], template_content: str, output_filename: str) -> str:
    """
    Генерирует PDF на основе данных и шаблона с помощью pdfkit.
    """
    ensure_dir(OUTPUT_DIR)
    output_path = os.path.join(OUTPUT_DIR, output_filename)

    # 1. Подстановка данных в HTML
    html_content = template_content
    for key, value in record.items():
        placeholder = '{{' + str(key) + '}}'
        html_content = html_content.replace(placeholder, str(value) if value is not None else '')

    # 2. Формирование CSS для встраивания
    # Проверяем наличие локальных шрифтов
    local_fonts = ['DejaVuSans.ttf', 'Roboto-Regular.ttf']
    font_url = None
    for font_name in local_fonts:
        f_path = os.path.join(FONTS_DIR, font_name)
        if os.path.exists(f_path):
            font_url = f_path
            break

    css_string = """
    @page {
        size: A4;
        margin: 15mm;
    }
    body {
        font-family: 'DejaVu Sans', 'Roboto', 'Arial', sans-serif;
        font-size: 12pt;
        color: #333;
    }
    table {
        width: 100%;
        border-collapse: collapse;
        margin-bottom: 20px;
    }
    th, td {
        border: 1px solid #ddd;
        padding: 8px;
        text-align: left;
    }
    th {
        background-color: #f2f2f2;
    }
    """

    if font_url:
        # В pdfkit можно использовать относительные пути или file://, но проще всего file://
        # или просто путь, если exe лежит рядом. Для надежности используем file://
        font_abs_path = os.path.abspath(font_url)
        css_string += f"""
        @font-face {{
            font-family: 'CustomFont';
            src: url('file:///{font_abs_path.replace(os.sep, "/")}');
        }}
        body {{
            font-family: 'CustomFont', sans-serif;
        }}
        """

    # 3. Встраивание CSS в HTML
    if '<head>' in html_content:
        html_content = html_content.replace('<head>', f'<head><style>{css_string}</style>')
    elif '<html>' in html_content:
        html_content = html_content.replace('<html>', f'<html><head><style>{css_string}</style></head>')
    else:
        html_content = f'<html><head><style>{css_string}</style></head><body>{html_content}</body></html>'

    # 4. Генерация PDF
    config = get_wkhtmltopdf_config()
    try:
        if config:
            pdfkit.from_string(html_content, output_path, configuration=config)
        else:
            pdfkit.from_string(html_content, output_path)
    except OSError as e:
        raise OSError(f"Ошибка wkhtmltopdf: {e}. Убедитесь, что wkhtmltopdf установлен.")

    return output_path


def open_pdf(filepath: str) -> None:
    """Открывает PDF в системном просмотрщике."""
    try:
        if platform.system() == 'Windows':
            os.startfile(filepath)
        elif platform.system() == 'Darwin':
            subprocess.run(['open', filepath])
        else:
            subprocess.run(['xdg-open', filepath])
    except Exception as e:
        print(f'Не удалось автоматически открыть PDF: {e}')


def main() -> None:
    print("=" * 30)
    print("   ГЕНЕРАТОР ЧЕКОВ (PDF)")
    print("=" * 30)

    # 1. Сбор файлов
    csv_files = get_files(DATA_DIR, '.csv')
    json_files = get_files(DATA_DIR, '.json')
    template_files = get_files(TEMPLATES_DIR, '.html')

    data_files = csv_files + json_files

    if not data_files:
        print(f"\nОшибка: В папке '{DATA_DIR}' не найдено CSV или JSON файлов.")
        return
    if not template_files:
        print(f"\nОшибка: В папке '{TEMPLATES_DIR}' не найдено HTML шаблонов.")
        return

    # 2. Меню выбора файла данных
    print("\n--- Доступные файлы с данными ---")
    for idx, fname in enumerate(data_files, 1):
        print(f"{idx}. {fname}")

    try:
        data_idx = int(input("\nВыберите номер файла данных: ")) - 1
        if not 0 <= data_idx < len(data_files):
            print("Неверный выбор.")
            return
    except ValueError:
        print("Пожалуйста, введите число.")
        return

    selected_data_file = data_files[data_idx]

    # 3. Меню выбора шаблона
    print("\n--- Доступные HTML шаблоны ---")
    for idx, fname in enumerate(template_files, 1):
        print(f"{idx}. {fname}")

    try:
        tpl_idx = int(input("\nВыберите номер шаблона: ")) - 1
        if not 0 <= tpl_idx < len(template_files):
            print("Неверный выбор.")
            return
    except ValueError:
        print("Пожалуйста, введите число.")
        return

    selected_template_file = template_files[tpl_idx]

    # 4. Загрузка и выбор записи
    records = load_data(selected_data_file)
    if not records:
        print("Выбранный файл данных пуст или имеет некорректную структуру.")
        return

    # Поиск поля ID
    id_field = None
    possible_id_keys = ['id', 'invoice_id', 'invoice', 'Id', 'ID', 'номер', 'Номер', 'number']
    for key in possible_id_keys:
        if key in records[0]:
            id_field = key
            break

    print(f"\n--- Найдено записей: {len(records)} ---")
    
    if id_field:
        print(f"(Используется поле ID: '{id_field}')")
        for idx, rec in enumerate(records, 1):
            val = rec.get(id_field, 'N/A')
            print(f"{idx}. ID: {val}")
    else:
        print("(Поле ID не найдено, используем порядковый номер)")
        for idx, rec in enumerate(records, 1):
            print(f"{idx}. Запись #{idx}")

    try:
        rec_idx = int(input("\nВыберите номер записи для генерации: ")) - 1
        if not 0 <= rec_idx < len(records):
            print("Неверный выбор.")
            return
    except ValueError:
        print("Пожалуйста, введите число.")
        return

    selected_record = records[rec_idx]

    # 5. Генерация
    template_html = load_template(selected_template_file)
    
    # Формируем имя файла
    record_id_val = selected_record.get(id_field, rec_idx + 1) if id_field else (rec_idx + 1)
    safe_id = str(record_id_val).replace('/', '-').replace('\\', '-')
    output_filename = f"check_{safe_id}.pdf"

    print(f"\nГенерация PDF: {output_filename} ...")
    
    try:
        pdf_path = generate_pdf(selected_record, template_html, output_filename)
        print(f"Успешно! Файл сохранен: {pdf_path}")
        open_pdf(pdf_path)
    except Exception as e:
        print(f"\nОШИБКА при генерации PDF: {e}")


if __name__ == '__main__':
    main()