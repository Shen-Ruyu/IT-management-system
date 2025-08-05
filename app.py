from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, send_file, Blueprint
import requests
import pymysql
import io
import os, zipfile, tempfile, shutil
import threading
import sys
import subprocess
import pandas as pd
from pymysql import Error
from sqlalchemy import create_engine
from openpyxl.utils import get_column_letter
from openpyxl.styles import Font, Border, Side
from flask import session
from config import MYSQL_CONFIG
from werkzeug.utils import secure_filename
from Vulnerability_Summary_Tool import summarize_excels
from flask import Flask, render_template
from flask_socketio import SocketIO, emit
import asyncio
from flask_sqlalchemy import SQLAlchemy
from flask_apscheduler import APScheduler
from apscheduler.schedulers.background import BackgroundScheduler
from export_task import daily_export_task

app = Flask(__name__)
app.secret_key = 'secret_key'

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
OUTPUT_FOLDER = os.path.join(BASE_DIR, "outputs")
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

OLLAMA_API_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "gemma:7b"

# connect MySQL
def get_db_connection():
    return pymysql.connect(**MYSQL_CONFIG, charset='utf8mb4', cursorclass=pymysql.cursors.DictCursor)

@app.route('/')
def index():
    return render_template('login.html')

@app.route('/login', methods=['POST'])
def login():
    email = request.form['email']
    password = request.form['password']
    try:
        conn = get_db_connection()
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        query = "SELECT * FROM users WHERE email = %s AND password = %s"
        cursor.execute(query, (email, password))
        user = cursor.fetchone()
        if user:
            session['user_name'] = user['user_name']
            session['user_email'] = email
            return redirect(url_for('home'))
        else:
            flash("Invalid email or password")
            return redirect(url_for('index'))

    except Error as e:
        flash(f"Database error: {e}")
        return redirect(url_for('index'))
    finally:
        cursor.close()
        conn.close()

@app.route('/register', methods=['POST'])
def register():
    user_id = request.form['user_id']
    user_name = request.form['user_name']
    email = request.form['email']
    password = request.form['password']
    confirm_password = request.form['confirm_password']

    if password != confirm_password:
        flash("Passwords do not match")
        return redirect(url_for('index'))

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        # Check if SID exists
        cursor.execute("SELECT * FROM users WHERE sid = %s", (user_id,))
        if cursor.fetchone():
            flash("SID already registered")
            return redirect(url_for('index'))
        # Check if the email already exists
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            flash("Email already registered")
            return redirect(url_for('index'))
        # Insert user information
        insert_query = """
        INSERT INTO users (sid, user_name, email, password, status)
        VALUES (%s, %s, %s, %s, %s)
        """
        cursor.execute(insert_query, (user_id, user_name, email, password, 'user'))
        conn.commit()
        flash("Registration successful! Please login.")
        return redirect(url_for('index'))
    except Exception as e:
        flash(f"Database error: {e}")
        return redirect(url_for('index'))
    finally:
        cursor.close()
        conn.close()
        
@app.route('/home')
def home():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) AS count FROM sha_pc")
        sha_count = cursor.fetchone()['count']
        cursor.execute("SELECT COUNT(*) AS count FROM bej_pc")
        bej_count = cursor.fetchone()['count']
        total_count = sha_count + bej_count
        cursor.execute("SELECT COUNT(*) AS count FROM deskphone")
        deskphone_count = cursor.fetchone()['count']
        cursor.execute("SELECT COUNT(*) AS count FROM users")
        users_count = cursor.fetchone()['count']

        cursor.execute("SELECT computer_name FROM sha_pc LIMIT 3")
        rows = cursor.fetchall()
        sha_computer_names = [row['computer_name'] for row in rows]
        cursor.execute("SELECT user FROM sha_pc LIMIT 3")
        rows = cursor.fetchall()
        sha_computer_user = [row['user'] for row in rows]
        cursor.execute("SELECT model FROM sha_pc LIMIT 3")
        rows = cursor.fetchall()
        sha_computer_model = [row['model'] for row in rows]

        cursor.execute("SELECT computer_name FROM bej_pc LIMIT 3")
        rows = cursor.fetchall()
        bej_computer_names = [row['computer_name'] for row in rows]
        cursor.execute("SELECT user FROM bej_pc LIMIT 3")
        rows = cursor.fetchall()
        bej_computer_user = [row['user'] for row in rows]
        cursor.execute("SELECT model FROM bej_pc LIMIT 3")
        rows = cursor.fetchall()
        bej_computer_model = [row['model'] for row in rows]

        return render_template('index.html', active_page = 'home', total_count = total_count, users_count = users_count, deskphone_count = deskphone_count,
                               sha_computer_names = sha_computer_names, sha_computer_user = sha_computer_user, sha_computer_model = sha_computer_model, 
                               bej_computer_names = bej_computer_names, bej_computer_user = bej_computer_user, bej_computer_model = bej_computer_model)
    finally:
        cursor.close()
        conn.close()

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/computertables')
def computertables():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT computer_name, user, type, model, express_service_tag, serial_number, purchase_date, warranty_date, status, assests_number FROM sha_pc")
        sha_data = cursor.fetchall()
        cursor.execute("SELECT computer_name, user, type, model, express_service_tag, serial_number, purchase_date, warranty_date, status, assests_number FROM bej_pc")
        bej_data = cursor.fetchall()
        location = request.args.get("location", "sha_pc")
        if location == "bej_pc":
            display_data = bej_data
        else: 
            display_data = sha_data
        return render_template('computer_table.html', active_page = 'assets', active_page_sub = 'computer', display_data = display_data, location = location)
    finally:
        cursor.close()
        conn.close()

@app.route('/add_computer', methods=["POST"])
def add_computer():
    location = request.form.get('location')
    computer_name = request.form.get('computer_name')
    user = request.form.get('user')
    pc_type = request.form.get('type')
    model = request.form.get('model')
    tag = request.form.get('tag')
    serial_number = request.form.get('serial_number')
    warranty_date = request.form.get('warranty_date')
    purchase_date = request.form .get('purchase_date')
    status = request.form.get('status')
    assests_number = request.form.get('assets_number')

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(f"SELECT COUNT(*) FROM {location} WHERE computer_name = %s", (computer_name))
    result = cursor.fetchone()
    count = result['COUNT(*)'] if result else 0
    if count > 0:
        conn.close()
        return jsonify({'status':'exists','message':'This computer has existed!'})
    sql = f"INSERT INTO {location} (computer_name, user, type, model, express_service_tag, serial_number, warranty_date, purchase_date, status, assests_number) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
    cursor.execute(sql, (computer_name, user, pc_type, model, tag, serial_number, warranty_date, purchase_date, status, assests_number))
    conn.commit()
    cursor.close()
    conn.close()
    return jsonify({'status':'success','message':'Add successfully!'})

@app.route("/update_pc", methods=['POST']) 
def update_pc():
    print(request.form)
    data = request.form
    location = request.form.get('location')
    computer_name = data.get('computer_name')
    user = data.get('user')
    pc_type = data.get('type')
    model = data.get('model')
    tag = data.get('tag')
    serial_number = data.get('serial_number')
    warranty_date = data.get('warranty_date')
    purchase_date = data .get('purchase_date')
    status = data.get('status')
    assests_number = data.get('assets_number')

    conn = get_db_connection()
    cursor = conn.cursor()
    sql = f"UPDATE {location} SET user=%s, type=%s, model=%s, express_service_tag=%s, serial_number=%s, warranty_date=%s, purchase_date=%s, status=%s, assests_number=%s WHERE computer_name=%s"
    cursor.execute(sql, (user, pc_type, model, tag, serial_number, warranty_date, purchase_date, status, assests_number, computer_name))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(url_for('computertables', location=location))

@app.route('/delete_computer', methods=['POST'])
def delete_computer():
    data = request.get_json()
    computer_name = data.get('computer_name')
    location = data.get('location')
    conn = get_db_connection()
    cursor = conn.cursor()
    sql = f"DELETE FROM {location} WHERE computer_name = %s"
    cursor.execute(sql, (computer_name))
    conn.commit()
    cursor.close()
    conn.close()
    return jsonify({"success": True})

@app.route('/export', methods=['GET'])
def export_excel():
    engine = create_engine("mysql+pymysql://root:123456@localhost/it")
    df_sha = pd.read_sql("SELECT * FROM sha_pc", engine)
    df_bej = pd.read_sql("SELECT * FROM bej_pc", engine)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine = 'openpyxl') as writer:
        df_sha.to_excel(writer, sheet_name = 'SHA_PC', index = False)
        df_bej.to_excel(writer, sheet_name = 'BEJ_PC', index = False)
        workbook = writer.book
        def style_and_autofit(worksheet, dataframe):
            header_font = Font(name='Calibri', bold=True, size=12)
            body_font = Font(name='Calibri', size=11)
            thin_border = Border()
            for col_idx, column_name in enumerate(dataframe.columns, start=1):
                clean_name = column_name.replace('_', ' ').title()
                cell = worksheet.cell(row=1, column=col_idx, value=clean_name)
                cell.font = header_font
                cell.border = thin_border
            for row_idx, row in enumerate(dataframe.itertuples(index=False), start=2):
                for col_idx, value in enumerate(row, start=1):
                    cell = worksheet.cell(row=row_idx, column=col_idx)
                    cell.value="" if value=="None" else value
                    cell.font = body_font
            for col_idx, col in enumerate(dataframe.columns, start=1):
                max_length = max(
                    len(str(col)),
                    max(df_sha[col].astype(str).map(len), default=0)
                )
                adjusted_width = max_length + 2
                col_letter = get_column_letter(col_idx)
                worksheet.column_dimensions[col_letter].width = adjusted_width
        style_and_autofit(writer.sheets['SHA_PC'], df_sha)
        style_and_autofit(writer.sheets['BEJ_PC'], df_bej)
    output.seek(0)
    return send_file(output,
                        mimetype = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                        as_attachment = True,
                        download_name = 'IT Inventory List-BEJ&SHA.xlsx')

@app.route('/deskphonetables')
def deskphonetables():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT user, department, mac, type, location, number FROM deskphone")
        deskphone_data=cursor.fetchall()
        return render_template('deskphone_table.html', active_page = 'assets', active_page_sub = 'deskphone', deskphone_data = deskphone_data)
    finally:
        cursor.close()
        conn.close()

@app.route('/meetingrooms')
def meetingrooms():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT host_name, email, ip_address, area FROM meetingroom")
        meetingroom_data=cursor.fetchall()
        return render_template('meetingroom_table.html', active_page = 'assets', active_page_sub = 'meetingroom', meetingroom_data = meetingroom_data)
    finally:
        cursor.close()
        conn.close()

@app.route('/chat')
def chat():
    return render_template('chat.html', active_page = 'chat')

@app.route("/chatai", methods=["POST"])
def chatai():
    user_input = request.json.get("message","")
    payload = {
        "model": "gemma:7b",
        "prompt": f"你是一个由RGA美国再保险公司的IT部门开发的友好的智能IT管理聊天助手，回答用户输入：{user_input}\n请以自然语言回应。",
        "stream": False
    }
    response = requests.post(OLLAMA_API_URL, json=payload)
    response.raise_for_status()
    data = response.json()
    return jsonify({"response": data.get("response", "No response")})

# @app.route('/run-script', methods=['POST'])
# def run_script():
#     try:
#         subprocess.run(['python', '/Users/s0054051/IT_System/assistant/main.py'], check=True)
#         return jsonify({'status':'success','message':'run'})
#     except Exception as e:
#         return jsonify({"status":'error', 'message':str(e)})

# @app.route("/start-assistant", method=["POST"])
# def start_assistant():
#     try:
#         assistant_path = os.path.join(os.getcwd(), "assistant", "main.py")
#         subprocess.Popen([sys.executable, assistant_path, "--skip-activation"])
#         return jsonify(success=True, message="Running")
#     except Exception as e:
#         return jsonify(success=False, message=str(e))

# assistant_bp = Blueprint("assistant", __name__)
# @assistant_bp.route("/start-assistant", method=["POST"])
# def start_assistant():
#     thread = threading.Thread(target=run_voice_assistant)
#     thread.daemon = True
#     thread.start()
#     return jsonify({"sucess": True, "message": "Running..."})

@app.route('/vulnerability')
def vulnerability():
    return render_template('vulnerability.html', active_page = 'tools', active_page_sub = 'vulnerability')

@app.route('/summarize', methods = ['POST'])
def summarize():
    global progress
    year = request.form.get("year")
    month = request.form.get("month")
    zipfile_obj = request.files.get("zipfile")
    if not (year and month and zipfile_obj):
        return jsonify(success=False, message="Required parameter missing!")
    filename = secure_filename(zipfile_obj.filename)
    temp_dir = tempfile.mkdtemp()
    try:
        zip_path = os.path.join(temp_dir, filename)
        zipfile_obj.save(zip_path)
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(temp_dir)
        prefix = year[-2:] + month.zfill(2)
        processed_files, output_path = summarize_excels(temp_dir, prefix)
        if output_path:
            saved_output = os.path.join(OUTPUT_FOLDER, os.path.basename(output_path))
            shutil.move(output_path, saved_output)
            return jsonify(success=True, file_count=len(processed_files),
                           download_url="/download/" + os.path.basename(saved_output))
        else:
            return jsonify(success=False, message="No Excel files that meet the criteria")
    finally:
        shutil.rmtree(temp_dir)

@app.route("/download/<filename>")
def download(filename):
    filepath = os.path.join(OUTPUT_FOLDER, os.path.basename(filename))
    return send_file(filepath, as_attachment=True)
    
@app.route('/about')
def about():
    return render_template('about.html', active_page = 'about')

@app.errorhandler(404)
def pag_not_found(e):
    return render_template('error_404.html'),404

@app.errorhandler(500)
def pag_not_found(e):
    return render_template('error_500.html'),500

scheduler = BackgroundScheduler()
scheduler.add_job(daily_export_task, trigger='cron', hour=8, minute=0)
scheduler.start()

if __name__ == "__main__":
    # daily_export_task()
    app.run(host="0.0.0.0", port=5000, debug=False)
