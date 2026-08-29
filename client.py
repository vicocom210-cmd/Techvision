import os
import sys
import json
from flask import Flask, request, render_template_string, session, redirect, url_for, send_file
import sqlite3
from functools import wraps
from datetime import datetime, timezone, timedelta
import pandas as pd
from io import BytesIO
import threading
import time
import logging

# Loglarni sozlash
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = 'sizning_maxfiy_kalitingiz_2026'

# ==================== SERVER MANZILI (qattiq kodlangan) ====================
SERVER_URL = "https://techvision-1.onrender.com"


# SERVER_URL = "http://127.0.0.1:5000"  # Local test uchun


# ==================== MA'LUMOTLAR BAZASI YO'LI ====================
def get_db_path():
    """Ma'lumotlar bazasi yo'lini aniqlash"""
    if getattr(sys, 'frozen', False):
        appdata = os.environ.get('APPDATA', '')
        db_dir = os.path.join(appdata, 'AntivirusKuzatuv')
        if not os.path.exists(db_dir):
            os.makedirs(db_dir, exist_ok=True)
        return os.path.join(db_dir, 'kuzatuv.db')
    else:
        return 'kuzatuv.db'


# ==================== KONFIGURATSIYANI YUKLASH ====================
def load_config():
    """config.json dan login va parolni o'qish"""
    config_path = 'config.json'

    # EXE dan ishga tushganda config.json ni EXE papkasidan o'qish
    if getattr(sys, 'frozen', False):
        config_path = os.path.join(os.path.dirname(sys.executable), 'config.json')

    try:
        if os.path.exists(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                username = config.get('username', 'admin')
                password = config.get('password', 'admin123')
                return username, password
        else:
            # config.json bo'lmasa default qiymatlar
            logger.warning(f"⚠️ config.json topilmadi: {config_path}")
            return 'admin', 'admin123'
    except Exception as e:
        logger.error(f"❌ config.json o'qishda xatolik: {e}")
        return 'admin', 'admin123'


# ==================== MA'LUMOTLAR BAZASI ====================
def init_db():
    try:
        db_path = get_db_path()
        conn = sqlite3.connect(db_path)
        c = conn.cursor()

        c.execute('''CREATE TABLE IF NOT EXISTS users
                     (
                         id
                         INTEGER
                         PRIMARY
                         KEY
                         AUTOINCREMENT,
                         username
                         TEXT
                         UNIQUE,
                         password
                         TEXT,
                         is_admin
                         INTEGER
                         DEFAULT
                         0,
                         created_at
                         TIMESTAMP
                         DEFAULT
                         CURRENT_TIMESTAMP
                     )''')

        c.execute('''CREATE TABLE IF NOT EXISTS activities
        (
            id
            INTEGER
            PRIMARY
            KEY
            AUTOINCREMENT,
            user_id
            INTEGER,
            app_name
            TEXT,
            window_title
            TEXT,
            url
            TEXT,
            start_time
            TIMESTAMP
            DEFAULT
            CURRENT_TIMESTAMP,
            FOREIGN
            KEY
                     (
            user_id
                     ) REFERENCES users
                     (
                         id
                     ))''')

        c.execute('''CREATE TABLE IF NOT EXISTS detailed_activities
        (
            id
            INTEGER
            PRIMARY
            KEY
            AUTOINCREMENT,
            user_id
            INTEGER,
            username
            TEXT,
            computer_name
            TEXT,
            computer_owner
            TEXT,
            app_name
            TEXT,
            window_title
            TEXT,
            url
            TEXT,
            duration
            INTEGER
            DEFAULT
            0,
            traffic_sent
            INTEGER
            DEFAULT
            0,
            traffic_recv
            INTEGER
            DEFAULT
            0,
            session_start
            TIMESTAMP,
            session_end
            TIMESTAMP,
            created_at
            TIMESTAMP
            DEFAULT
            CURRENT_TIMESTAMP,
            FOREIGN
            KEY
                     (
            user_id
                     ) REFERENCES users
                     (
                         id
                     ))''')

        c.execute("SELECT * FROM users WHERE username='admin'")
        if not c.fetchone():
            c.execute("INSERT INTO users (username, password, is_admin) VALUES (?, ?, ?)",
                      ('admin', 'admin123', 1))

        conn.commit()
        conn.close()
        logger.info(f"✅ Ma'lumotlar bazasi yaratildi: {db_path}")
    except Exception as e:
        logger.error(f"❌ Ma'lumotlar bazasi xatoligi: {e}")
        raise


init_db()


# ==================== VAQT ====================
def get_uzbek_time():
    return datetime.now(timezone.utc) + timedelta(hours=5)


# ==================== DEKORATORLAR ====================
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)

    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        db_path = get_db_path()
        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        c.execute("SELECT is_admin FROM users WHERE id=?", (session['user_id'],))
        result = c.fetchone()
        conn.close()
        if not result or result[0] != 1:
            return "❌ Admin huquqi kerak!", 403
        return f(*args, **kwargs)

    return decorated_function


# ==================== AVTOMATIK TOZALASH FUNKSIYASI ====================
def delete_old_data(days_to_keep=1):
    try:
        db_path = get_db_path()
        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        now = get_uzbek_time()
        cutoff = (now - timedelta(days=days_to_keep)).strftime('%Y-%m-%d %H:%M:%S')

        print(f"🔍 {days_to_keep} kundan eski ma'lumotlar o'chirilmoqda (cutoff: {cutoff})")

        c.execute("DELETE FROM activities WHERE start_time <= ?", (cutoff,))
        deleted_activities = c.rowcount

        c.execute("DELETE FROM detailed_activities WHERE created_at <= ?", (cutoff,))
        deleted_detailed = c.rowcount

        conn.commit()
        conn.close()

        print(f"✅ O'chirildi: {deleted_activities} ta activity, {deleted_detailed} ta detailed_activity")

        return {
            'deleted_activities': deleted_activities,
            'deleted_detailed': deleted_detailed,
            'cutoff_date': cutoff
        }
    except Exception as e:
        print(f"❌ Xatolik: {e}")
        return None


def auto_cleanup_scheduler():
    while True:
        try:
            now = datetime.now()
            next_run = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            sleep_seconds = (next_run - now).total_seconds()

            logger.info(
                f"⏰ Navbatdagi tozalash: {next_run.strftime('%Y-%m-%d %H:%M:%S')} ({sleep_seconds / 3600:.1f} soatdan keyin)")

            time.sleep(sleep_seconds)

            logger.info("🧹 Avtomatik tozalash boshlandi...")
            result = delete_old_data(days_to_keep=1)

            if result:
                logger.info(f"✅ Tozalash tugadi: {result}")

        except Exception as e:
            logger.error(f"❌ Scheduler xatoligi: {e}")
            time.sleep(3600)


# ==================== SAHIFALAR ====================
LOGIN_PAGE = '''
<!DOCTYPE html>
<html>
<head>
    <title>Kirish | Kuzatuv Tizimi</title>
    <style>
        body { font-family: 'Segoe UI', Arial, sans-serif; background: #0a0a0f; color: #f8fafc; display: flex; justify-content: center; align-items: center; min-height: 100vh; margin: 0; padding: 20px; }
        .container { background: rgba(20,24,36,0.92); padding: 40px; border-radius: 20px; border: 1px solid rgba(255,255,255,0.08); width: 100%; max-width: 400px; box-shadow: 0 20px 60px rgba(0,0,0,0.5); }
        h1 { text-align: center; margin-bottom: 30px; color: #38bdf8; font-size: 28px; letter-spacing: -0.5px; }
        .field { margin: 15px 0; }
        .field input { width: 100%; padding: 14px 16px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.08); background: rgba(255,255,255,0.04); color: #f8fafc; font-size: 15px; box-sizing: border-box; transition: all 0.3s; }
        .field input:focus { outline: none; border-color: #38bdf8; background: rgba(56,189,248,0.05); box-shadow: 0 0 0 3px rgba(56,189,248,0.1); }
        .field input::placeholder { color: #64748b; }
        .btn { width: 100%; padding: 15px; background: linear-gradient(135deg, #0ea5e9, #6366f1); border: none; border-radius: 12px; color: white; font-size: 16px; font-weight: 600; cursor: pointer; transition: all 0.3s; }
        .btn:hover { transform: translateY(-2px); filter: brightness(1.1); box-shadow: 0 10px 30px rgba(59,130,246,0.3); }
        .error { color: #fb7185; text-align: center; margin-bottom: 15px; padding: 12px; background: rgba(244,63,94,0.08); border-radius: 10px; border: 1px solid rgba(244,63,94,0.1); }
        .link { text-align: center; margin-top: 20px; color: #94a3b8; font-size: 14px; }
        .link a { color: #38bdf8; text-decoration: none; font-weight: 600; }
        .link a:hover { text-decoration: underline; }
        .brand { text-align: center; margin-bottom: 5px; font-size: 12px; color: #64748b; letter-spacing: 2px; }
    </style>
</head>
<body>
<div class="container">
    <div class="brand">✦ KUZATUV TIZIMI ✦</div>
    <h1>🔐 Kirish</h1>
    {% if error %}<div class="error">{{ error }}</div>{% endif %}
    <form method="POST" action="/login">
        <div class="field">
            <input type="text" name="username" placeholder="👤 Foydalanuvchi nomi" required>
        </div>
        <div class="field">
            <input type="password" name="password" placeholder="🔑 Parol" required>
        </div>
        <button type="submit" class="btn">Kirish</button>
    </form>
    <div class="link">Hisobingiz yo'qmi? <a href="/register">Ro'yxatdan o'tish</a></div>
</div>
</body>
</html>
'''

REGISTER_PAGE = '''
<!DOCTYPE html>
<html>
<head>
    <title>Ro'yxatdan o'tish | Kuzatuv Tizimi</title>
    <style>
        body { font-family: 'Segoe UI', Arial, sans-serif; background: #0a0a0f; color: #f8fafc; display: flex; justify-content: center; align-items: center; min-height: 100vh; margin: 0; padding: 20px; }
        .container { background: rgba(20,24,36,0.92); padding: 40px; border-radius: 20px; border: 1px solid rgba(255,255,255,0.08); width: 100%; max-width: 400px; box-shadow: 0 20px 60px rgba(0,0,0,0.5); }
        h1 { text-align: center; margin-bottom: 30px; color: #38bdf8; font-size: 28px; letter-spacing: -0.5px; }
        .field { margin: 15px 0; }
        .field input { width: 100%; padding: 14px 16px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.08); background: rgba(255,255,255,0.04); color: #f8fafc; font-size: 15px; box-sizing: border-box; transition: all 0.3s; }
        .field input:focus { outline: none; border-color: #38bdf8; background: rgba(56,189,248,0.05); box-shadow: 0 0 0 3px rgba(56,189,248,0.1); }
        .field input::placeholder { color: #64748b; }
        .btn { width: 100%; padding: 15px; background: linear-gradient(135deg, #0ea5e9, #6366f1); border: none; border-radius: 12px; color: white; font-size: 16px; font-weight: 600; cursor: pointer; transition: all 0.3s; }
        .btn:hover { transform: translateY(-2px); filter: brightness(1.1); box-shadow: 0 10px 30px rgba(59,130,246,0.3); }
        .error { color: #fb7185; text-align: center; margin-bottom: 15px; padding: 12px; background: rgba(244,63,94,0.08); border-radius: 10px; border: 1px solid rgba(244,63,94,0.1); }
        .success { color: #86efac; text-align: center; margin-bottom: 15px; padding: 12px; background: rgba(34,197,94,0.08); border-radius: 10px; border: 1px solid rgba(34,197,94,0.1); }
        .link { text-align: center; margin-top: 20px; color: #94a3b8; font-size: 14px; }
        .link a { color: #38bdf8; text-decoration: none; font-weight: 600; }
        .link a:hover { text-decoration: underline; }
        .brand { text-align: center; margin-bottom: 5px; font-size: 12px; color: #64748b; letter-spacing: 2px; }
    </style>
</head>
<body>
<div class="container">
    <div class="brand">✦ KUZATUV TIZIMI ✦</div>
    <h1>📝 Ro'yxatdan o'tish</h1>
    {% if error %}<div class="error">{{ error }}</div>{% endif %}
    {% if success %}<div class="success">{{ success }}</div>{% endif %}
    <form method="POST" action="/register">
        <div class="field">
            <input type="text" name="username" placeholder="👤 Foydalanuvchi nomi" required>
        </div>
        <div class="field">
            <input type="password" name="password" placeholder="🔑 Parol" required>
        </div>
        <div class="field">
            <input type="password" name="confirm_password" placeholder="✅ Parolni tasdiqlang" required>
        </div>
        <button type="submit" class="btn">Ro'yxatdan o'tish</button>
    </form>
    <div class="link">Hisobingiz bormi? <a href="/login">Kirish</a></div>
</div>
</body>
</html>
'''

ADMIN_PAGE = '''
<!DOCTYPE html>
<html>
<head>
    <title>Admin Panel | Kuzatuv Tizimi</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Segoe UI', Arial, sans-serif; background: #0a0a0f; color: #f8fafc; }
        .header { background: rgba(7,9,14,0.95); padding: 16px 30px; border-bottom: 1px solid rgba(255,255,255,0.06); display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 15px; }
        .header h1 { color: #38bdf8; font-size: 22px; letter-spacing: -0.5px; }
        .header .user-info { display: flex; align-items: center; gap: 15px; flex-wrap: wrap; }
        .header .user-info span { color: #94a3b8; font-size: 14px; }
        .time-badge { color: #7dd3fc; background: rgba(56,189,248,0.08); padding: 6px 14px; border-radius: 8px; border: 1px solid rgba(56,189,248,0.08); font-size: 13px; }
        .logout-btn { color: #fb7185; text-decoration: none; padding: 8px 18px; border: 1px solid rgba(244,63,94,0.15); border-radius: 8px; font-size: 14px; font-weight: 600; transition: all 0.3s; }
        .logout-btn:hover { background: rgba(244,63,94,0.08); border-color: rgba(244,63,94,0.3); }
        .container { padding: 30px; max-width: 1400px; margin: 0 auto; }
        h2 { margin-bottom: 25px; font-size: 24px; letter-spacing: -0.5px; }
        .excel-buttons { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 30px; }
        .btn-excel { padding: 12px 24px; border: none; border-radius: 10px; color: white; font-weight: 600; text-decoration: none; cursor: pointer; font-size: 14px; transition: all 0.3s; }
        .btn-excel:hover { transform: translateY(-2px); filter: brightness(1.1); }
        .green { background: linear-gradient(135deg, #22c55e, #16a34a); }
        .purple { background: linear-gradient(135deg, #8b5cf6, #7c3aed); }
        .blue { background: linear-gradient(135deg, #0ea5e9, #3b82f6); }
        .red { background: linear-gradient(135deg, #ef4444, #dc2626); }
        .orange { background: linear-gradient(135deg, #f59e0b, #d97706); }
        .user-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; margin-bottom: 30px; }
        .user-card { background: rgba(18,22,33,0.85); padding: 22px; border-radius: 16px; border: 1px solid rgba(255,255,255,0.04); cursor: pointer; transition: all 0.3s; }
        .user-card:hover { transform: translateY(-4px); border-color: rgba(56,189,248,0.2); box-shadow: 0 10px 40px rgba(0,0,0,0.3); }
        .user-card h3 { margin: 0 0 12px 0; color: #f8fafc; font-size: 18px; }
        .user-card .meta { display: flex; gap: 15px; color: #94a3b8; font-size: 13px; flex-wrap: wrap; }
        .user-card .meta span { display: flex; align-items: center; gap: 4px; }
        .activities-section { background: rgba(12,15,23,0.85); padding: 24px; border-radius: 18px; border: 1px solid rgba(255,255,255,0.04); margin-top: 20px; }
        .activity-item { display: flex; justify-content: space-between; padding: 12px 16px; border-bottom: 1px solid rgba(255,255,255,0.04); align-items: center; flex-wrap: wrap; gap: 10px; }
        .activity-item:last-child { border-bottom: none; }
        .activity-item .info { color: #94a3b8; font-size: 14px; }
        .activity-item .info strong { color: #7dd3fc; }
        .activity-item .time { color: #64748b; font-size: 12px; }
        .back-btn { color: #7dd3fc; text-decoration: none; display: inline-block; margin-bottom: 15px; font-size: 14px; font-weight: 600; transition: all 0.3s; }
        .back-btn:hover { color: #38bdf8; }
    </style>
</head>
<body>
<div class="header">
    <h1>📊 Admin Panel</h1>
    <div class="user-info">
        <span>👤 {{ username }}</span>
        <span class="time-badge">🕐 {{ current_time }}</span>
        <a href="/logout" class="logout-btn">🚪 Chiqish</a>
    </div>
</div>
<div class="container">
    <h2>👥 Foydalanuvchilar</h2>
    <div class="excel-buttons">
        <a href="/export_excel" class="btn-excel green">📥 Excel (24 soat)</a>
        <a href="/export_excel_all" class="btn-excel purple">📥 Barcha ma'lumotlar</a>
        <a href="/export_excel_detailed" class="btn-excel blue">📥 Batafsil faoliyat</a>
        <a href="/cleanup" class="btn-excel red">🗑️ Tozalash</a>
        <a href="/cleanup_status" class="btn-excel orange">📊 Holat</a>
    </div>
    <div class="user-grid">
        {% for user in users %}
        <div class="user-card" onclick="location.href='/admin?user={{ user.id }}'">
            <h3>👤 {{ user.username }}</h3>
            <div class="meta">
                <span>📊 {{ user.activity_count }} aktivlik</span>
                <span>📅 {{ user.created_at[:10] if user.created_at else '' }}</span>
            </div>
        </div>
        {% endfor %}
    </div>
    {% if selected_user %}
    <div class="activities-section">
        <a href="/admin" class="back-btn">⬅ Orqaga</a>
        <h3 style="margin-bottom:15px;">📋 {{ selected_user.username }} - Aktivliklar</h3>
        {% for act in activities %}
        <div class="activity-item">
            <div class="info">
                <strong>🖥 {{ act.app_name }}</strong>
                {% if act.window_title %} - {{ act.window_title }}{% endif %}
                {% if act.url %}<br>🌐 {{ act.url }}{% endif %}
            </div>
            <div class="time">⏰ {{ act.start_time }}</div>
        </div>
        {% endfor %}
    </div>
    {% endif %}
</div>
</body>
</html>
'''

USER_PAGE = '''
<!DOCTYPE html>
<html>
<head>
    <title>Mening Profilim | Kuzatuv Tizimi</title>
    <style>
        body { font-family: 'Segoe UI', Arial, sans-serif; background: #0a0a0f; color: #f8fafc; display: flex; justify-content: center; align-items: center; min-height: 100vh; margin: 0; padding: 20px; }
        .container { background: rgba(20,24,36,0.92); padding: 40px; border-radius: 20px; border: 1px solid rgba(255,255,255,0.08); width: 100%; max-width: 400px; text-align: center; box-shadow: 0 20px 60px rgba(0,0,0,0.5); }
        .avatar { font-size: 72px; margin-bottom: 15px; }
        h1 { margin-bottom: 5px; color: #f8fafc; font-size: 26px; }
        .status { color: #22c55e; margin-bottom: 20px; font-weight: 500; }
        .created { color: rgba(255,255,255,0.15); font-size: 13px; margin-bottom: 10px; }
        .stats { display: grid; grid-template-columns: 1fr 1fr; gap: 15px; margin: 25px 0; }
        .stat { background: rgba(255,255,255,0.03); padding: 20px; border-radius: 14px; border: 1px solid rgba(255,255,255,0.04); }
        .stat .number { font-size: 34px; font-weight: 700; color: #38bdf8; }
        .stat .label { color: #94a3b8; font-size: 13px; margin-top: 5px; }
        .btn { display: block; width: 100%; padding: 15px; background: linear-gradient(135deg, #0ea5e9, #6366f1); border: none; border-radius: 12px; color: white; font-size: 16px; font-weight: 600; text-decoration: none; cursor: pointer; margin-top: 20px; transition: all 0.3s; }
        .btn:hover { transform: translateY(-2px); filter: brightness(1.1); box-shadow: 0 10px 30px rgba(59,130,246,0.3); }
        .brand { font-size: 12px; color: #64748b; letter-spacing: 2px; margin-bottom: 5px; }
    </style>
</head>
<body>
<div class="container">
    <div class="brand">✦ KUZATUV TIZIMI ✦</div>
    <div class="avatar">👤</div>
    <h1>Salom, {{ username }}!</h1>
    <div class="status">🟢 Tizimda</div>
    <div class="created">📅 Qo'shilgan: {{ created_at[:10] if created_at else '' }}</div>
    <div class="stats">
        <div class="stat">
            <div class="number">{{ total_activities }}</div>
            <div class="label">Jami aktivliklar</div>
        </div>
        <div class="stat">
            <div class="number">{{ today_activities }}</div>
            <div class="label">Bugungi</div>
        </div>
    </div>
    <a href="/logout" class="btn">🚪 Chiqish</a>
</div>
</body>
</html>
'''


# ==================== ROUTES ====================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        db_path = get_db_path()
        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        c.execute("SELECT id, username, password, is_admin FROM users WHERE username=?", (username,))
        user = c.fetchone()
        conn.close()
        if user and user[2] == password:
            session['user_id'] = user[0]
            session['username'] = user[1]
            session['is_admin'] = user[3]
            return redirect('/admin' if user[3] == 1 else '/profile')
        return render_template_string(LOGIN_PAGE, error="❌ Noto'g'ri username yoki parol!")
    return render_template_string(LOGIN_PAGE, error=None)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        confirm = request.form['confirm_password']
        if password != confirm:
            return render_template_string(REGISTER_PAGE, error="❌ Parollar mos emas!", success=None)
        if len(password) < 4:
            return render_template_string(REGISTER_PAGE, error="❌ Parol kamida 4 ta belgi!", success=None)
        db_path = get_db_path()
        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        try:
            c.execute("INSERT INTO users (username, password, is_admin) VALUES (?, ?, ?)", (username, password, 0))
            conn.commit()
            conn.close()
            return render_template_string(REGISTER_PAGE, error=None, success="✅ Muvaffaqiyatli ro'yxatdan o'tdingiz!")
        except sqlite3.IntegrityError:
            conn.close()
            return render_template_string(REGISTER_PAGE, error="❌ Bu username band!", success=None)
    return render_template_string(REGISTER_PAGE, error=None, success=None)


@app.route('/')
def index():
    if 'user_id' in session:
        return redirect('/admin' if session.get('is_admin', 0) == 1 else '/profile')
    return redirect('/login')


@app.route('/admin')
@login_required
@admin_required
def admin_panel():
    db_path = get_db_path()
    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    c.execute('''SELECT id,
                        username,
                        datetime(created_at, '+5 hours')                           as created_at_uzb,
                        (SELECT COUNT(*) FROM activities WHERE user_id = users.id) as activity_count
                 FROM users
                 ORDER BY id''')
    users = [{'id': r[0], 'username': r[1], 'created_at': r[2] or r[1], 'activity_count': r[3]} for r in c.fetchall()]

    selected_user_id = request.args.get('user', type=int)
    selected_user = None
    activities = []
    if selected_user_id:
        c.execute("SELECT id, username FROM users WHERE id=?", (selected_user_id,))
        user_data = c.fetchone()
        if user_data:
            selected_user = {'id': user_data[0], 'username': user_data[1]}
            c.execute('''SELECT app_name, window_title, url, datetime(start_time, '+5 hours') as start_time_uzb
                         FROM activities
                         WHERE user_id = ?
                         ORDER BY start_time DESC LIMIT 100''', (selected_user_id,))
            for a in c.fetchall():
                activities.append({
                    'app_name': a[0] if a[0] else 'Nomaʼlum',
                    'window_title': a[1] if a[1] else '',
                    'url': a[2] if a[2] else '',
                    'start_time': a[3] if a[3] else ''
                })
    conn.close()
    return render_template_string(ADMIN_PAGE, username=session['username'], users=users,
                                  selected_user=selected_user, activities=activities,
                                  current_time=get_uzbek_time().strftime('%H:%M:%S'))


@app.route('/profile')
@login_required
def user_profile():
    db_path = get_db_path()
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    user_id = session['user_id']
    c.execute("SELECT username, datetime(created_at, '+5 hours') as created_at_uzb FROM users WHERE id=?", (user_id,))
    user = c.fetchone()
    c.execute("SELECT COUNT(*) FROM activities WHERE user_id=?", (user_id,))
    total = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM activities WHERE user_id=? AND DATE(start_time) = DATE('now', '+5 hours')",
              (user_id,))
    today = c.fetchone()[0]
    conn.close()
    return render_template_string(USER_PAGE, username=user[0], created_at=user[1],
                                  total_activities=total, today_activities=today)


@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')


# ==================== API - MA'LUMOT YUBORISH ====================
def send_activity_to_server(username, password, app_name, window_title, url=""):
    """Serverga oddiy faoliyat ma'lumotlarini yuborish"""
    import requests

    data = {
        "username": username,
        "password": password,
        "app_name": app_name or "Nomaʼlum",
        "window_title": window_title or "",
        "url": url or ""
    }

    try:
        response = requests.post(
            f"{SERVER_URL}/api/log_activity",
            json=data,
            timeout=10,
            headers={"User-Agent": "AntivirusClient/2.0"},
            verify=False  # <--- SHU QATOR QO'SHILADI!
        )
        if response.status_code == 200:
            result = response.json()
            if result.get("status") == "success":
                return True, "Muvaffaqiyatli"
            else:
                return False, f"Server javobi: {result}"
        elif response.status_code == 401:
            return False, "Noto'g'ri login yoki parol!"
        else:
            return False, f"HTTP {response.status_code}"
    except requests.exceptions.ConnectionError:
        return False, "Ulanish xatosi (Internet yo'q)"
    except requests.exceptions.Timeout:
        return False, "Vaqt tugadi"
    except Exception as e:
        return False, str(e)


def send_detailed_activity(username, password, app_name, window_title, computer_name, computer_owner):
    """Serverga batafsil faoliyat ma'lumotlarini yuborish"""
    import requests

    data = {
        "username": username,
        "password": password,
        "computer_name": computer_name,
        "computer_owner": computer_owner,
        "app_name": app_name or "Nomaʼlum",
        "window_title": window_title or "",
        "url": "",
        "duration": 0,
        "traffic_sent": 0,
        "traffic_recv": 0,
        "session_start": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        "session_end": datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }

    try:
        response = requests.post(
            f"{SERVER_URL}/api/log_activity_detailed",
            json=data,
            timeout=10,
            headers={"User-Agent": "AntivirusClient/2.0"}
        )
        if response.status_code == 200:
            result = response.json()
            if result.get("status") == "success":
                return True, "Muvaffaqiyatli"
            else:
                return False, f"Server javobi: {result}"
        elif response.status_code == 401:
            return False, "Noto'g'ri login yoki parol!"
        else:
            return False, f"HTTP {response.status_code}"
    except requests.exceptions.ConnectionError:
        return False, "Ulanish xatosi (Internet yo'q)"
    except requests.exceptions.Timeout:
        return False, "Vaqt tugadi"
    except Exception as e:
        return False, str(e)


# ==================== KUZATUVCHI FUNKSIYASI ====================
def start_monitoring():
    """Faol oynani kuzatish va serverga yuborish"""
    try:
        import psutil
        import win32gui
        import win32process
    except ImportError:
        logger.warning("⚠️ psutil yoki win32gui o'rnatilmagan!")
        return

    # Config dan login va parolni o'qish
    username, password = load_config()
    computer_name = os.environ.get('COMPUTERNAME', 'Nomaʼlum')
    computer_owner = os.environ.get('USERNAME', 'Nomaʼlum')

    logger.info(f"👤 Foydalanuvchi: {username}")
    logger.info(f"💻 Kompyuter: {computer_name}")
    logger.info(f"📡 Server: {SERVER_URL}")

    last_activity = None
    last_detailed_time = 0

    while True:
        try:
            # Faol oynani olish
            window = win32gui.GetForegroundWindow()
            window_title = win32gui.GetWindowText(window)
            _, pid = win32process.GetWindowThreadProcessId(window)

            try:
                process = psutil.Process(pid)
                app_name = process.name()
            except:
                app_name = "Nomaʼlum"

            # O'zgarish bo'lmasa o'tkazib yuborish
            if last_activity:
                if last_activity.get("app_name") == app_name and last_activity.get("window_title") == window_title:
                    time.sleep(3)
                    continue

            # Ma'lumot yuborish
            success, message = send_activity_to_server(username, password, app_name, window_title)

            if success:
                logger.info(f"✅ Yuborildi: {app_name} - {window_title[:30]}")

                # Har 60 soniyada batafsil yuborish
                current_time = time.time()
                if current_time - last_detailed_time >= 60:
                    detailed_success, detailed_msg = send_detailed_activity(
                        username, password, app_name, window_title, computer_name, computer_owner
                    )
                    if detailed_success:
                        logger.info(f"📋 Batafsil yuborildi")
                        last_detailed_time = current_time
                    else:
                        logger.warning(f"⚠️ Batafsil: {detailed_msg}")
            else:
                logger.warning(f"⚠️ Yuborishda xatolik: {message}")

            last_activity = {"app_name": app_name, "window_title": window_title}

        except Exception as e:
            logger.error(f"❌ Kuzatuv xatoligi: {e}")

        time.sleep(3)


# ==================== TOZALASH ROUTELARI ====================
@app.route('/cleanup', methods=['GET', 'POST'])
@login_required
@admin_required
def manual_cleanup():
    if request.method == 'POST':
        days = int(request.form.get('days', 1))
        result = delete_old_data(days_to_keep=days)

        if result:
            return f"""
            <html>
            <head><title>Tozalash natijasi</title>
            <style>
                body {{ font-family: Arial; background: #0a0a0f; color: #f8fafc; display: flex; justify-content: center; align-items: center; min-height: 100vh; margin: 0; }}
                .card {{ background: rgba(20,24,36,.86); padding: 40px; border-radius: 20px; border: 1px solid rgba(255,255,255,.08); max-width: 500px; text-align: center; }}
                .success {{ color: #86efac; font-size: 48px; }}
                .info {{ color: #94a3b8; margin: 10px 0; }}
                .btn {{ display: inline-block; padding: 12px 30px; background: linear-gradient(135deg, #0ea5e9, #6366f1); border-radius: 12px; color: white; text-decoration: none; margin-top: 20px; }}
            </style>
            </head>
            <body>
                <div class="card">
                    <div class="success">✅</div>
                    <h2>Tozalandi!</h2>
                    <p class="info">🗑️ {result['deleted_activities']} ta activity o'chirildi</p>
                    <p class="info">🗑️ {result['deleted_detailed']} ta detailed_activity o'chirildi</p>
                    <p class="info">📅 {days} kundan eski ma'lumotlar o'chirildi</p>
                    <a href="/admin" class="btn">⬅ Orqaga</a>
                </div>
            </body>
            </html>
            """
        else:
            return "❌ Xatolik yuz berdi!", 500

    return """
    <html>
    <head><title>Tozalash</title>
    <style>
        body { font-family: Arial; background: #0a0a0f; color: #f8fafc; display: flex; justify-content: center; align-items: center; min-height: 100vh; margin: 0; }
        .card { background: rgba(20,24,36,.86); padding: 40px; border-radius: 20px; border: 1px solid rgba(255,255,255,.08); max-width: 450px; text-align: center; }
        input, button { width: 100%; padding: 12px; margin: 10px 0; border-radius: 12px; border: 1px solid rgba(255,255,255,.1); background: rgba(255,255,255,.05); color: white; font-size: 16px; box-sizing: border-box; }
        button { background: linear-gradient(135deg, #0ea5e9, #6366f1); border: none; cursor: pointer; font-weight: bold; }
        button:hover { filter: brightness(1.1); }
        .btn-back { display: inline-block; padding: 10px 20px; background: rgba(255,255,255,.1); border-radius: 10px; color: white; text-decoration: none; margin-top: 15px; }
    </style>
    </head>
    <body>
        <div class="card">
            <h1>🧹 Ma'lumotlarni tozalash</h1>
            <p style="color:#94a3b8;">Necha kundan eski ma'lumotlar o'chirilsin?</p>
            <form method="POST">
                <input type="number" name="days" value="1" min="1" max="365" required>
                <button type="submit">🗑️ Tozalash</button>
            </form>
            <a href="/admin" class="btn-back">⬅ Orqaga</a>
        </div>
    </body>
    </html>
    """


@app.route('/cleanup_status')
@login_required
@admin_required
def cleanup_status():
    db_path = get_db_path()
    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    c.execute("SELECT COUNT(*) FROM activities")
    total_activities = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM detailed_activities")
    total_detailed = c.fetchone()[0]

    c.execute("SELECT MIN(datetime(start_time, '+5 hours')), MAX(datetime(start_time, '+5 hours')) FROM activities")
    min_act, max_act = c.fetchone()

    c.execute(
        "SELECT MIN(datetime(created_at, '+5 hours')), MAX(datetime(created_at, '+5 hours')) FROM detailed_activities")
    min_det, max_det = c.fetchone()

    conn.close()

    min_act_str = min_act if min_act else "Yoq"
    max_act_str = max_act if max_act else "Yoq"
    min_det_str = min_det if min_det else "Yoq"
    max_det_str = max_det if max_det else "Yoq"

    return f"""
    <html>
    <head><title>Tozalash holati</title>
    <style>
        body {{ font-family: Arial; background: #0a0a0f; color: #f8fafc; display: flex; justify-content: center; align-items: center; min-height: 100vh; margin: 0; }}
        .card {{ background: rgba(20,24,36,.86); padding: 40px; border-radius: 20px; border: 1px solid rgba(255,255,255,.08); max-width: 500px; }}
        .stat {{ display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid rgba(255,255,255,.05); }}
        .stat:last-child {{ border-bottom: none; }}
        .label {{ color: #94a3b8; }}
        .value {{ color: #7dd3fc; font-weight: bold; }}
        .btn-back {{ display: inline-block; padding: 10px 20px; background: rgba(255,255,255,.1); border-radius: 10px; color: white; text-decoration: none; margin-top: 20px; }}
    </style>
    </head>
    <body>
        <div class="card">
            <h1>📊 Ma'lumotlar holati</h1>
            <div class="stat"><span class="label">📋 Jami activities</span><span class="value">{total_activities}</span></div>
            <div class="stat"><span class="label">📋 Jami detailed_activities</span><span class="value">{total_detailed}</span></div>
            <div class="stat"><span class="label">🕐 Eng eski activity</span><span class="value">{min_act_str}</span></div>
            <div class="stat"><span class="label">🕐 Eng yangi activity</span><span class="value">{max_act_str}</span></div>
            <div class="stat"><span class="label">🕐 Eng eski detailed</span><span class="value">{min_det_str}</span></div>
            <div class="stat"><span class="label">🕐 Eng yangi detailed</span><span class="value">{max_det_str}</span></div>
            <a href="/admin" class="btn-back">⬅ Orqaga</a>
            <a href="/cleanup" class="btn-back" style="margin-left:10px;">🧹 Tozalash</a>
        </div>
    </body>
    </html>
    """


@app.route('/admin_cleanup_button')
@login_required
@admin_required
def admin_cleanup_button():
    return redirect('/cleanup')


# ==================== EXCEL EXPORT ROUTELARI ====================
@app.route('/export_excel')
@login_required
@admin_required
def export_excel():
    try:
        db_path = get_db_path()
        conn = sqlite3.connect(db_path)
        yesterday = (get_uzbek_time() - timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S')

        query = '''
                SELECT username, \
                       computer_name, \
                       computer_owner, \
                       app_name, \
                       window_title, \
                       url,
                       duration, \
                       traffic_sent, \
                       traffic_recv,
                       datetime(session_start, '+5 hours') as session_start_uzb,
                       datetime(session_end, '+5 hours')   as session_end_uzb
                FROM detailed_activities
                WHERE created_at >= ?
                ORDER BY session_start DESC
                '''

        df = pd.read_sql_query(query, conn, params=(yesterday,))
        conn.close()

        if df.empty:
            return "⚠️ Oxirgi 24 soat ichida ma'lumotlar yo'q", 404

        df.columns = [
            'Foydalanuvchi', 'Kompyuter nomi', 'Kompyuter egasi',
            'Dastur nomi', 'Oyna sarlavhasi', 'URL/Manzil',
            'Davomiylik (soniya)', 'Yuborilgan trafik (KB)',
            'Qabul qilingan trafik (KB)', 'Sessiya boshlanishi',
            'Sessiya tugashi'
        ]

        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='24 soatlik faoliyat', index=False)

        output.seek(0)
        return send_file(
            output,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=f'faoliyat_24h_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
        )
    except Exception as e:
        return f"❌ Xatolik: {str(e)}", 500


@app.route('/export_excel_all')
@login_required
@admin_required
def export_excel_all():
    try:
        db_path = get_db_path()
        conn = sqlite3.connect(db_path)
        query = '''
                SELECT username, \
                       computer_name, \
                       computer_owner, \
                       app_name, \
                       window_title, \
                       url,
                       duration, \
                       traffic_sent, \
                       traffic_recv,
                       datetime(session_start, '+5 hours') as session_start_uzb,
                       datetime(session_end, '+5 hours')   as session_end_uzb,
                       datetime(created_at, '+5 hours')    as created_at_uzb
                FROM detailed_activities
                ORDER BY session_start DESC
                '''

        df = pd.read_sql_query(query, conn)
        conn.close()

        if df.empty:
            return "⚠️ Ma'lumotlar yo'q", 404

        df.columns = [
            'Foydalanuvchi', 'Kompyuter nomi', 'Kompyuter egasi',
            'Dastur nomi', 'Oyna sarlavhasi', 'URL/Manzil',
            'Davomiylik (soniya)', 'Yuborilgan trafik (KB)',
            'Qabul qilingan trafik (KB)', 'Sessiya boshlanishi',
            'Sessiya tugashi', 'Qayd etilgan vaqt'
        ]

        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Barcha faoliyatlar', index=False)

        output.seek(0)
        return send_file(
            output,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=f'barcha_faoliyatlar_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
        )
    except Exception as e:
        return f"❌ Xatolik: {str(e)}", 500


@app.route('/export_excel_detailed')
@login_required
@admin_required
def export_excel_detailed():
    try:
        db_path = get_db_path()
        conn = sqlite3.connect(db_path)
        query = '''
                SELECT u.username, \
                       da.computer_name, \
                       da.computer_owner, \
                       da.app_name,
                       da.window_title, \
                       da.url, \
                       da.duration, \
                       da.traffic_sent, \
                       da.traffic_recv,
                       datetime(da.session_start, '+5 hours') as session_start_uzb,
                       datetime(da.session_end, '+5 hours')   as session_end_uzb,
                       datetime(da.created_at, '+5 hours')    as created_at_uzb
                FROM detailed_activities da
                         JOIN users u ON u.id = da.user_id
                ORDER BY da.created_at DESC LIMIT 1000
                '''

        df = pd.read_sql_query(query, conn)
        conn.close()

        if df.empty:
            return "⚠️ Ma'lumotlar yo'q", 404

        df.columns = [
            'Foydalanuvchi', 'Kompyuter nomi', 'Kompyuter egasi',
            'Dastur nomi', 'Oyna sarlavhasi', 'URL/Manzil',
            'Davomiylik (soniya)', 'Yuborilgan trafik (KB)',
            'Qabul qilingan trafik (KB)', 'Sessiya boshlanishi',
            'Sessiya tugashi', 'Qayd etilgan vaqt'
        ]

        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Batafsil faoliyat', index=False)

        output.seek(0)
        return send_file(
            output,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=f'batafsil_faoliyat_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
        )
    except Exception as e:
        return f"❌ Xatolik: {str(e)}", 500


# ==================== MAIN ====================
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))

    # Kuzatuvchini alohida threadda ishga tushirish
    monitor_thread = threading.Thread(target=start_monitoring, daemon=True)
    monitor_thread.start()
    logger.info("🔄 Kuzatuvchi ishga tushdi")

    # Avtomatik tozalash thread'ini ishga tushirish
    cleanup_thread = threading.Thread(target=auto_cleanup_scheduler, daemon=True)
    cleanup_thread.start()
    logger.info("🔄 Avtomatik tozalash scheduler ishga tushdi")

    logger.info("🧹 Dastlabki tozalash boshlandi...")
    delete_old_data(days_to_keep=1)

    username, password = load_config()

    print("=" * 60)
    print("🚀 KUZATUV TIZIMI ISHGA TUSHDI")
    print("=" * 60)
    print(f"📌 Admin login: admin")
    print(f"📌 Admin parol: admin123")
    print(f"📌 Foydalanuvchi: {username}")
    print(f"📡 Server: {SERVER_URL}")
    print(f"📌 Vaqt zonasi: O'zbekiston (+5 soat)")
    print(f"📌 Avtomatik tozalash: har kuni 00:00 da")
    print(f"📌 Ma'lumotlar bazasi: {get_db_path()}")
    print("=" * 60)

    app.run(host='0.0.0.0', port=port, debug=False)