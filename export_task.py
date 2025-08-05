import os
import re
import shutil
from datetime import datetime, timedelta
import pandas as pd
import pymysql
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import create_engine
from config import MYSQL_CONFIG

EXPORT_BASE_DIR = os.path.join(os.getcwd(), "Daily_data_backup")

def get_db_connection():
    return pymysql.connect(**MYSQL_CONFIG, charset='utf8mb4', cursorclass=pymysql.cursors.DictCursor)

def clean_sheet_name(name):
    name = re.sub(r'[\\[\]:*?/]', '_', name)
    return name[:31] 

def export_tables_to_excel():
    today_str = datetime.now().strftime("%Y-%m-%d")
    export_dir = os.path.join(EXPORT_BASE_DIR, today_str)
    os.makedirs(export_dir, exist_ok=True)

    output_path = os.path.join(export_dir, f"{today_str} Export.xlsx")
    if os.path.exists(output_path):
        print(f"[Skip] Already exists: {output_path}")
        return
    conn = get_db_connection()
    sheet_written = 0
    try:
        with conn.cursor() as cursor:
            cursor.execute("SHOW TABLES")
            tables = [row[list(row.keys())[0]] for row in cursor.fetchall()]
            with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
                for table in tables:
                    try:
                        engine = create_engine(f"mysql+pymysql://{MYSQL_CONFIG['user']}:{MYSQL_CONFIG['password']}@{MYSQL_CONFIG['host']}/{MYSQL_CONFIG['database']}")
                        df = pd.read_sql(f"SELECT * FROM {table}", engine)
                        print(df.head())
                        if not df.empty:
                            sheet_name = clean_sheet_name(table)
                            df.to_excel(writer, sheet_name=sheet_name, index=False)
                            sheet_written += 1
                            print(f"Exported table: {table}")
                        else:
                            print(f"Skipped empty table: {table}")
                    except Exception as e:
                        print(f"Error exporting table {table}: {e}")

        wb = load_workbook(output_path)
        for ws in wb.worksheets:
            header_font = Font(name="Calibri", size=11, bold=True)
            content_font = Font(name="Calibri", size=11)
            header_fill = PatternFill(start_color="DCE6F1", end_color="DCE6F1", fill_type="solid")
            thin_border = Border(
                left=Side(style="thin"), right=Side(style="thin"),
                top=Side(style="thin"), bottom=Side(style="thin")
            )
            col_widths = {}
            for cell in ws[1]:
                cell.font = header_font
                cell.fill = header_fill
            for row in ws.iter_rows(min_row=2):
                for cell in row:
                    cell.font = content_font
                    cell.border = thin_border
                    if cell.value:
                        col_letter = get_column_letter(cell.column)
                        width = len(str(cell.value)) * 1.2
                        col_widths[col_letter] = max(col_widths.get(col_letter, 10), min(width, 70))
            for col_letter, width in col_widths.items():
                ws.column_dimensions[col_letter].width = width
        wb.save(output_path)
        print(f"[Export successful] {output_path}")
    except Exception as e:
        conn.close()
        print(f"[Export failed] {e}")
    finally:
        conn.close()

def cleanup_old_exports(days=5):
    if not os.path.exists(EXPORT_BASE_DIR):
        return
    cutoff = datetime.now() - timedelta(days=days)
    for folder in os.listdir(EXPORT_BASE_DIR):
        folder_path = os.path.join(EXPORT_BASE_DIR, folder)
        try:
            folder_date = datetime.strptime(folder, "%Y-%m-%d")
            if folder_date < cutoff:
                shutil.rmtree(folder_path)
                print(f"[Cleaning] Delete old folder: {folder_path}")
        except:
            continue

def daily_export_task():
    export_tables_to_excel()
    cleanup_old_exports()