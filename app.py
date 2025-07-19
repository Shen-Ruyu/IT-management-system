from flask import Flask, render_template, request, redirect, url_for, flash
import pymysql
from pymysql import Error
from flask import session
from config import MYSQL_CONFIG

app = Flask(__name__)
app.secret_key = 'your_secret_key'

# 配置数据库连接
def get_db_connection():
    return pymysql.connect(**MYSQL_CONFIG, cursorclass=pymysql.cursors.DictCursor)

@app.route('/')
def index():
    return render_template('login.html')  # 登录页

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
        
        # 检查sid是否已存在
        cursor.execute("SELECT * FROM users WHERE user_id = %s", (user_id,))
        if cursor.fetchone():
            flash("SID already registered")
            return redirect(url_for('index'))

        # 检查邮箱是否已存在
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            flash("Email already registered")
            return redirect(url_for('index'))

        # 插入用户信息
        insert_query = """
        INSERT INTO users (user_id, user_name, email, password, status)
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
    return render_template('index.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

if __name__ == "__main__":
    app.run(port=5000, debug=False)
