from flask import Flask, request, render_template_string, session, redirect, url_for, send_file
from flask_socketio import SocketIO
import sqlite3
from functools import wraps
from datetime import datetime, timezone, timedelta
import os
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
socketio = SocketIO(app, cors_allowed_origins="*")


# ==================== VAQT ====================
def get_uzbek_time():
    return datetime.now(timezone.utc) + timedelta(hours=5)


# ==================== MA'LUMOTLAR BAZASI ====================
def init_db():
    conn = sqlite3.connect('kuzatuv.db')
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
                 )
        )''')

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
                 )
        )''')

    c.execute("SELECT * FROM users WHERE username='admin'")
    if not c.fetchone():
        c.execute("INSERT INTO users (username, password, is_admin) VALUES (?, ?, ?)",
                  ('admin', 'admin123', 1))

    conn.commit()
    conn.close()


init_db()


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
        conn = sqlite3.connect('kuzatuv.db')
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
    """
    1 kundan eski ma'lumotlarni o'chiradi
    """
    try:
        conn = sqlite3.connect('kuzatuv.db')
        c = conn.cursor()

        # O'zbekiston vaqtida hisoblash
        now = get_uzbek_time()
        cutoff = (now - timedelta(days=days_to_keep)).strftime('%Y-%m-%d %H:%M:%S')

        print(f"🔍 {days_to_keep} kundan eski ma'lumotlar o'chirilmoqda (cutoff: {cutoff})")

        # O'chirish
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
    """
    Har 24 soatda avtomatik tozalashni ishga tushiradi
    """
    while True:
        try:
            # Har kuni soat 00:00 da tozalash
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


# ==================== CSS ====================
CSS_STYLES = '''
/* =========================================================
   KUZATUV TIZIMI — PREMIUM UI
   ========================================================= */

@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

:root {
    --bg: #06070b;
    --panel: rgba(15, 18, 28, .78);
    --panel-2: rgba(20, 24, 36, .82);
    --line: rgba(255,255,255,.08);
    --line-hover: rgba(125, 211, 252, .25);
    --text: #f8fafc;
    --muted: #94a3b8;
    --muted-2: #64748b;
    --blue: #38bdf8;
    --violet: #8b5cf6;
    --green: #22c55e;
    --red: #fb7185;
    --shadow: 0 30px 90px rgba(0,0,0,.55);
    --card-bg: linear-gradient(145deg, rgba(20,24,36,.86), rgba(8,10,16,.84));
}

* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}

html { scroll-behavior: smooth; }

body {
    min-height: 100vh;
    color: var(--text);
    background:
        radial-gradient(circle at 10% 10%, rgba(56,189,248,.10), transparent 30%),
        radial-gradient(circle at 90% 15%, rgba(139,92,246,.11), transparent 32%),
        radial-gradient(circle at 50% 100%, rgba(34,197,94,.055), transparent 35%),
        var(--bg);
    overflow-x: hidden;
    position: relative;
}

body::before {
    content: "";
    position: fixed;
    inset: 0;
    pointer-events: none;
    z-index: 0;
    opacity: .28;
    background-image:
        linear-gradient(rgba(255,255,255,.025) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255,255,255,.025) 1px, transparent 1px);
    background-size: 48px 48px;
    mask-image: linear-gradient(to bottom, black, transparent 90%);
}

body::after {
    content: "";
    position: fixed;
    width: 420px;
    height: 420px;
    right: -180px;
    top: -180px;
    border-radius: 50%;
    background: rgba(56,189,248,.12);
    filter: blur(100px);
    pointer-events: none;
    z-index: 0;
    animation: ambient 9s ease-in-out infinite;
}

@keyframes ambient {
    0%,100% { transform: translate3d(0,0,0) scale(1); opacity:.55; }
    50% { transform: translate3d(-30px,35px,0) scale(1.12); opacity:.8; }
}

.glow-orb {
    position: fixed;
    border-radius: 50%;
    filter: blur(100px);
    pointer-events: none;
    z-index: 0;
    opacity: .45;
}

.glow-orb-1 {
    width: 360px;
    height: 360px;
    top: 45%;
    left: -220px;
    background: rgba(139,92,246,.16);
    animation: orbMove 12s ease-in-out infinite;
}

.glow-orb-2 {
    width: 300px;
    height: 300px;
    right: -180px;
    bottom: 5%;
    background: rgba(56,189,248,.12);
    animation: orbMove 15s ease-in-out infinite reverse;
}

@keyframes orbMove {
    0%,100% { transform: translate(0,0); }
    50% { transform: translate(45px,-35px); }
}

.wrapper {
    position: relative;
    z-index: 2;
    width: min(440px, calc(100% - 32px));
    padding: 42px;
    margin: 40px auto;
    border: 1px solid var(--line);
    border-radius: 28px;
    background: var(--card-bg);
    backdrop-filter: blur(28px);
    -webkit-backdrop-filter: blur(28px);
    box-shadow: var(--shadow), inset 0 1px 0 rgba(255,255,255,.06);
    animation: cardIn .7s cubic-bezier(.16,1,.3,1);
}

@keyframes cardIn {
    from { opacity: 0; transform: translateY(22px) scale(.97); }
    to { opacity: 1; transform: translateY(0) scale(1); }
}

.wrapper::before {
    content: "";
    position: absolute;
    inset: 0;
    border-radius: inherit;
    pointer-events: none;
    background: linear-gradient(135deg, rgba(56,189,248,.055), transparent 38%, rgba(139,92,246,.045));
}

.wrapper .logo {
    display: flex;
    justify-content: center;
    margin-bottom: 22px;
}

.wrapper .logo-icon {
    width: 76px;
    height: 76px;
    display: grid;
    place-items: center;
    border-radius: 23px;
    font-size: 34px;
    background: linear-gradient(135deg, #0ea5e9, #7c3aed);
    box-shadow: 0 16px 45px rgba(56,189,248,.18), inset 0 1px 0 rgba(255,255,255,.24);
    animation: logoFloat 4s ease-in-out infinite;
}

@keyframes logoFloat {
    0%,100% { transform: translateY(0) rotate(0); }
    50% { transform: translateY(-6px) rotate(1.5deg); }
}

.wrapper h1 {
    margin-bottom: 9px;
    text-align: center;
    font-size: 30px;
    line-height: 1.15;
    font-weight: 800;
    letter-spacing: -.8px;
    background: linear-gradient(100deg, #e0f2fe, #7dd3fc 45%, #c4b5fd);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
}

.wrapper .subtitle {
    margin-bottom: 30px;
    text-align: center;
    color: var(--muted-2);
    font-size: 13px;
}

.input-box {
    position: relative;
    margin: 14px 0;
    animation: inputIn .55s ease both;
}

.input-box:nth-child(1) { animation-delay: .05s; }
.input-box:nth-child(2) { animation-delay: .1s; }
.input-box:nth-child(3) { animation-delay: .15s; }

@keyframes inputIn {
    from { opacity: 0; transform: translateY(8px); }
    to { opacity: 1; transform: translateY(0); }
}

.input-box input {
    width: 100%;
    height: 56px;
    padding: 0 18px 0 50px;
    color: var(--text);
    background: rgba(255,255,255,.035);
    border: 1px solid rgba(255,255,255,.075);
    border-radius: 15px;
    outline: none;
    font-size: 14px;
    transition: .25s ease;
    box-shadow: inset 0 1px 0 rgba(255,255,255,.025);
}

.input-box input::placeholder { color: #64748b; }

.input-box input:hover {
    border-color: rgba(255,255,255,.14);
    background: rgba(255,255,255,.05);
}

.input-box input:focus {
    border-color: rgba(56,189,248,.58);
    background: rgba(56,189,248,.045);
    box-shadow: 0 0 0 4px rgba(56,189,248,.075), 0 10px 30px rgba(0,0,0,.15);
}

.input-box i {
    position: absolute;
    left: 18px;
    top: 50%;
    transform: translateY(-50%);
    color: #64748b;
    font-size: 19px;
    pointer-events: none;
    transition: .25s ease;
}

.input-box input:focus ~ i { color: var(--blue); }

.btn {
    width: 100%;
    min-height: 56px;
    margin-top: 10px;
    padding: 0 20px;
    position: relative;
    overflow: hidden;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 9px;
    border: 0;
    border-radius: 15px;
    color: #fff;
    background: linear-gradient(110deg, #0ea5e9, #6366f1 55%, #8b5cf6);
    box-shadow: 0 14px 35px rgba(59,130,246,.20), inset 0 1px 0 rgba(255,255,255,.22);
    font-size: 14px;
    font-weight: 700;
    letter-spacing: .1px;
    text-decoration: none;
    cursor: pointer;
    transition: transform .25s ease, box-shadow .25s ease, filter .25s ease;
}

.btn::before {
    content: "";
    position: absolute;
    inset: 0;
    background: linear-gradient(100deg, transparent 25%, rgba(255,255,255,.18), transparent 75%);
    transform: translateX(-120%);
    transition: transform .65s ease;
}

.btn:hover {
    transform: translateY(-2px);
    filter: brightness(1.06);
    box-shadow: 0 18px 42px rgba(59,130,246,.27), inset 0 1px 0 rgba(255,255,255,.25);
}

.btn:hover::before { transform: translateX(120%); }
.btn:active { transform: translateY(0) scale(.985); }

.register-link {
    margin-top: 22px;
    text-align: center;
    color: #64748b;
    font-size: 13px;
}

.register-link a {
    color: #7dd3fc;
    font-weight: 700;
    text-decoration: none;
    transition: .2s ease;
}

.register-link a:hover {
    color: #c4b5fd;
}

.error, .success {
    padding: 12px 14px;
    margin-bottom: 16px;
    border-radius: 13px;
    text-align: center;
    font-size: 13px;
    font-weight: 600;
    animation: alertIn .35s ease;
}

.error {
    color: #fda4af;
    background: rgba(244,63,94,.075);
    border: 1px solid rgba(244,63,94,.15);
}

.success {
    color: #86efac;
    background: rgba(34,197,94,.075);
    border: 1px solid rgba(34,197,94,.15);
}

@keyframes alertIn {
    from { opacity: 0; transform: translateY(-6px); }
    to { opacity: 1; transform: translateY(0); }
}

.admin-header {
    position: sticky;
    top: 0;
    z-index: 100;
    min-height: 76px;
    padding: 14px clamp(18px, 4vw, 48px);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 20px;
    background: rgba(7,9,14,.82);
    border-bottom: 1px solid var(--line);
    backdrop-filter: blur(24px);
    -webkit-backdrop-filter: blur(24px);
    box-shadow: 0 10px 35px rgba(0,0,0,.18);
    animation: headerIn .5s ease;
}

@keyframes headerIn {
    from { opacity: 0; transform: translateY(-12px); }
    to { opacity: 1; transform: translateY(0); }
}

.admin-header h1 {
    font-size: 20px;
    font-weight: 800;
    letter-spacing: -.4px;
    background: linear-gradient(100deg, #f8fafc, #7dd3fc 50%, #c4b5fd);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
}

.admin-header .user-info {
    display: flex;
    align-items: center;
    gap: 12px;
    color: var(--muted);
    font-size: 13px;
}

.admin-header .user-info > span:first-child {
    padding: 9px 13px;
    border: 1px solid var(--line);
    border-radius: 12px;
    background: rgba(255,255,255,.025);
}

.admin-header .user-info i { color: var(--blue); }

.time-badge {
    padding: 9px 13px;
    border: 1px solid rgba(56,189,248,.13);
    border-radius: 12px;
    background: rgba(56,189,248,.045);
    color: #7dd3fc !important;
    font-variant-numeric: tabular-nums;
}

.logout-wrapper {
    display: flex;
    align-items: center;
}

.admin-header .logout-btn {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 10px 15px;
    border-radius: 12px;
    color: #fda4af;
    background: rgba(244,63,94,.065);
    border: 1px solid rgba(244,63,94,.12);
    text-decoration: none;
    font-size: 13px;
    font-weight: 700;
    transition: .25s ease;
}

.admin-header .logout-btn:hover {
    color: #fff;
    background: rgba(244,63,94,.16);
    border-color: rgba(244,63,94,.25);
    transform: translateY(-1px);
}

.admin-container {
    position: relative;
    z-index: 1;
    width: min(1400px, calc(100% - 36px));
    margin: 0 auto;
    padding: 36px 0 60px;
    animation: contentIn .65s ease;
}

@keyframes contentIn {
    from { opacity: 0; transform: translateY(12px); }
    to { opacity: 1; transform: translateY(0); }
}

.admin-container h2 {
    margin-bottom: 20px;
    font-size: 25px;
    font-weight: 800;
    letter-spacing: -.5px;
}

.excel-buttons {
    display: flex;
    gap: 12px;
    margin-bottom: 28px;
    flex-wrap: wrap;
}

.btn-excel {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 12px 24px;
    border: none;
    border-radius: 14px;
    font-size: 14px;
    font-weight: 700;
    text-decoration: none;
    cursor: pointer;
    transition: all .25s ease;
    color: #fff;
}

.btn-excel:hover {
    transform: translateY(-2px);
    filter: brightness(1.05);
}

.btn-excel.green {
    background: linear-gradient(110deg, #22c55e, #16a34a);
    box-shadow: 0 8px 25px rgba(34,197,94,.25);
}

.btn-excel.purple {
    background: linear-gradient(110deg, #8b5cf6, #7c3aed);
    box-shadow: 0 8px 25px rgba(139,92,246,.25);
}

.btn-excel.blue {
    background: linear-gradient(110deg, #0ea5e9, #3b82f6);
    box-shadow: 0 8px 25px rgba(59,130,246,.25);
}

.btn-excel.red {
    background: linear-gradient(110deg, #ef4444, #dc2626);
    box-shadow: 0 8px 25px rgba(239,68,68,.25);
}

.btn-excel.orange {
    background: linear-gradient(110deg, #f59e0b, #d97706);
    box-shadow: 0 8px 25px rgba(245,158,11,.25);
}

.user-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
    gap: 16px;
    margin-bottom: 28px;
}

.user-card {
    position: relative;
    overflow: hidden;
    padding: 23px;
    min-height: 170px;
    border: 1px solid var(--line);
    border-radius: 20px;
    background: linear-gradient(145deg, rgba(18,22,33,.86), rgba(10,13,20,.82));
    cursor: pointer;
    box-shadow: 0 15px 45px rgba(0,0,0,.17);
    transition: .28s cubic-bezier(.16,1,.3,1);
}

.user-card::after {
    content: "";
    position: absolute;
    width: 170px;
    height: 170px;
    right: -90px;
    bottom: -110px;
    border-radius: 50%;
    background: rgba(56,189,248,.10);
    filter: blur(35px);
    transition: .3s ease;
}

.user-card:hover {
    transform: translateY(-5px);
    border-color: var(--line-hover);
    box-shadow: 0 22px 60px rgba(0,0,0,.3);
}

.user-card:hover::after {
    transform: scale(1.5);
}

.user-card .user-icon {
    width: 48px;
    height: 48px;
    display: grid;
    place-items: center;
    margin-bottom: 16px;
    border-radius: 14px;
    font-size: 24px;
    background: linear-gradient(135deg, rgba(56,189,248,.13), rgba(139,92,246,.13));
    border: 1px solid rgba(255,255,255,.07);
    animation: none;
}

.user-card h3 {
    position: relative;
    z-index: 1;
    color: #f8fafc;
    font-size: 17px;
    font-weight: 700;
    word-break: break-word;
}

.user-card .user-meta {
    position: relative;
    z-index: 1;
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 13px;
    color: var(--muted-2);
    font-size: 11px;
}

.user-card .user-meta span {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 6px 8px;
    border-radius: 8px;
    background: rgba(255,255,255,.03);
}

.activities-section {
    margin-top: 20px;
    padding: 24px;
    border: 1px solid var(--line);
    border-radius: 22px;
    background: rgba(12,15,23,.78);
    backdrop-filter: blur(20px);
    box-shadow: 0 25px 70px rgba(0,0,0,.25);
    animation: cardIn .5s ease;
}

.activities-section .back-btn {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    margin-bottom: 18px;
    padding: 8px 12px;
    border-radius: 10px;
    color: #7dd3fc;
    background: rgba(56,189,248,.055);
    border: 1px solid rgba(56,189,248,.10);
    text-decoration: none;
    font-size: 12px;
    font-weight: 700;
    transition: .2s ease;
}

.activities-section .back-btn:hover {
    background: rgba(56,189,248,.10);
    transform: translateX(-3px);
}

.activities-section h3 {
    margin-bottom: 16px;
    color: #f8fafc;
    font-size: 19px;
    font-weight: 800;
}

.activity-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 18px;
    margin: 7px 0;
    padding: 14px 16px;
    border: 1px solid rgba(255,255,255,.045);
    border-left: 3px solid #38bdf8;
    border-radius: 13px;
    background: rgba(255,255,255,.025);
    transition: .22s ease;
    animation: activityIn .45s ease both;
}

@keyframes activityIn {
    from { opacity: 0; transform: translateX(-8px); }
    to { opacity: 1; transform: translateX(0); }
}

.activity-item:hover {
    background: rgba(56,189,248,.045);
    border-color: rgba(56,189,248,.13);
    transform: translateX(3px);
}

.activity-item .activity-info {
    min-width: 0;
    color: var(--muted);
    font-size: 13px;
    line-height: 1.65;
    overflow-wrap: anywhere;
}

.activity-item .activity-info strong {
    color: #7dd3fc;
    font-weight: 700;
}

.activity-item .activity-time {
    flex: 0 0 auto;
    padding: 6px 9px;
    border-radius: 8px;
    color: var(--muted-2);
    background: rgba(255,255,255,.025);
    font-size: 10px;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
}

.wrapper.profile {
    width: min(480px, calc(100% - 32px));
}

.profile-avatar {
    width: 96px;
    height: 96px;
    display: grid;
    place-items: center;
    margin: 0 auto 20px;
    border-radius: 28px;
    font-size: 43px;
    background: linear-gradient(135deg, #0ea5e9, #7c3aed);
    box-shadow: 0 20px 55px rgba(56,189,248,.18), inset 0 1px 0 rgba(255,255,255,.2);
    animation: logoFloat 4s ease-in-out infinite;
}

.profile-stats {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 13px;
    margin: 25px 0;
}

.profile-stat {
    padding: 21px 15px;
    text-align: center;
    border: 1px solid rgba(255,255,255,.065);
    border-radius: 17px;
    background: rgba(255,255,255,.025);
    transition: .25s ease;
}

.profile-stat:hover {
    transform: translateY(-3px);
    border-color: rgba(56,189,248,.18);
    background: rgba(56,189,248,.04);
}

.profile-stat .number {
    font-size: 29px;
    line-height: 1;
    font-weight: 800;
    background: linear-gradient(110deg, #7dd3fc, #c4b5fd);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
}

.profile-stat .label {
    margin-top: 8px;
    color: var(--muted-2);
    font-size: 11px;
    font-weight: 500;
}

::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-track { background: #080a10; }
::-webkit-scrollbar-thumb { background: #1e293b; border-radius: 99px; }
::-webkit-scrollbar-thumb:hover { background: #334155; }

::selection {
    color: #fff;
    background: rgba(56,189,248,.28);
}

@media (max-width: 800px) {
    .admin-header {
        align-items: flex-start;
        flex-direction: column;
        padding: 16px 20px;
    }
    .admin-header .user-info {
        width: 100%;
        flex-wrap: wrap;
    }
    .admin-container {
        width: min(100% - 24px, 700px);
        padding-top: 24px;
    }
    .user-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .excel-buttons {
        flex-direction: column;
    }
    .btn-excel {
        justify-content: center;
    }
}

@media (max-width: 560px) {
    .wrapper, .wrapper.profile {
        width: calc(100% - 24px);
        padding: 30px 22px;
        margin: 20px auto;
        border-radius: 23px;
    }
    .wrapper h1 { font-size: 26px; }
    .wrapper .logo-icon {
        width: 68px;
        height: 68px;
        border-radius: 20px;
    }
    .admin-header h1 { font-size: 18px; }
    .admin-header .user-info > span:first-child,
    .time-badge, .admin-header .logout-btn {
        font-size: 11px;
    }
    .user-grid {
        grid-template-columns: 1fr;
    }
    .user-card { min-height: auto; }
    .activities-section {
        padding: 18px;
        border-radius: 18px;
    }
    .activity-item {
        align-items: flex-start;
        flex-direction: column;
        gap: 9px;
    }
    .activity-item .activity-time {
        white-space: normal;
    }
    .profile-stats {
        grid-template-columns: 1fr 1fr;
    }
}

@media (max-width: 380px) {
    .wrapper, .wrapper.profile {
        padding: 26px 17px;
    }
    .profile-stats {
        grid-template-columns: 1fr;
    }
}

@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
        animation-duration: .01ms !important;
        animation-iteration-count: 1 !important;
        transition-duration: .01ms !important;
        scroll-behavior: auto !important;
    }
}

/* ==================== AUTH SAHIFALARI UCHUN CSS ==================== */

.auth-page {
    min-height: 100vh;
    display: grid;
    place-items: center;
    padding: 28px;
    background: #0a0a0f;
    color: #f8fafc;
    transition: background .35s ease, color .35s ease;
}

.auth-page.auth-dark {
    background: #0a0a0f;
    color: #f8fafc;
}

.auth-theme-btn {
    position: fixed;
    top: 22px;
    right: 22px;
    z-index: 50;
    width: 46px;
    height: 46px;
    border: 1px solid rgba(255,255,255,.12);
    border-radius: 14px;
    background: rgba(255,255,255,.05);
    color: #f8fafc;
    display: grid;
    place-items: center;
    cursor: pointer;
    font-size: 20px;
    box-shadow: 0 10px 30px rgba(0,0,0,.3);
    backdrop-filter: blur(12px);
    transition: .25s ease;
}

.auth-theme-btn:hover {
    transform: translateY(-2px) rotate(4deg);
    border-color: rgba(255,255,255,.25);
}

.auth-shell {
    position: relative;
    z-index: 2;
    width: min(920px,100%);
    min-height: 570px;
    display: grid;
    grid-template-columns: 1fr 1fr;
    overflow: hidden;
    border: 1px solid rgba(255,255,255,.08);
    border-radius: 30px;
    background: linear-gradient(145deg, rgba(20,24,36,.86), rgba(8,10,16,.84));
    box-shadow: 0 30px 80px rgba(0,0,0,.5);
    animation: authIn .65s cubic-bezier(.16,1,.3,1);
}

@keyframes authIn {
    from { opacity: 0; transform: translateY(22px) scale(.975); }
    to { opacity: 1; transform: translateY(0) scale(1); }
}

.auth-form-side {
    padding: 58px;
    display: flex;
    flex-direction: column;
    justify-content: center;
}

.auth-brand {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 28px;
    color: #f8fafc;
    font-size: 13px;
    font-weight: 800;
    letter-spacing: .08em;
}

.auth-brand-mark {
    width: 34px;
    height: 34px;
    display: grid;
    place-items: center;
    border-radius: 10px;
    background: linear-gradient(135deg, #0ea5e9, #7c3aed);
    color: #fff;
    font-size: 16px;
}

.auth-title {
    margin: 0 0 8px;
    color: #f8fafc;
    font-size: clamp(30px,4vw,40px);
    line-height: 1.08;
    font-weight: 850;
    letter-spacing: -1.4px;
}

.auth-subtitle {
    margin: 0 0 28px;
    color: #94a3b8;
    font-size: 13px;
}

.auth-field {
    position: relative;
    margin: 12px 0;
}

.auth-field input {
    width: 100%;
    height: 54px;
    padding: 0 16px 0 46px;
    border: 1px solid rgba(255,255,255,.08);
    border-radius: 13px;
    outline: none;
    background: rgba(255,255,255,.035);
    color: #f8fafc;
    font-size: 14px;
    transition: .25s ease;
}

.auth-field input::placeholder {
    color: #64748b;
}

.auth-field input:focus {
    border-color: rgba(56,189,248,.58);
    background: rgba(56,189,248,.045);
    box-shadow: 0 0 0 3px rgba(56,189,248,.075);
}

.auth-field i {
    position: absolute;
    left: 16px;
    top: 50%;
    transform: translateY(-50%);
    color: #64748b;
    font-size: 18px;
    pointer-events: none;
    transition: .25s ease;
}

.auth-field input:focus ~ i {
    color: #38bdf8;
}

.auth-submit {
    width: 100%;
    height: 54px;
    margin-top: 10px;
    border: none;
    border-radius: 13px;
    background: linear-gradient(110deg, #0ea5e9, #6366f1 55%, #8b5cf6);
    color: #fff;
    font-size: 14px;
    font-weight: 800;
    cursor: pointer;
    transition: .25s ease;
    box-shadow: 0 14px 35px rgba(59,130,246,.2);
}

.auth-submit:hover {
    transform: translateY(-2px);
    box-shadow: 0 18px 42px rgba(59,130,246,.3);
}

.auth-switch {
    margin-top: 22px;
    text-align: center;
    color: #64748b;
    font-size: 13px;
}

.auth-switch a {
    color: #38bdf8;
    font-weight: 800;
    text-decoration: none;
}

.auth-switch a:hover {
    text-decoration: underline;
}

.auth-side {
    position: relative;
    overflow: hidden;
    min-height: 570px;
    padding: 54px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    background: linear-gradient(135deg, #0ea5e9, #7c3aed);
    color: #fff;
}

.auth-side::before, .auth-side::after {
    content: "";
    position: absolute;
    border-radius: 50%;
    border: 1px solid rgba(255,255,255,.12);
    pointer-events: none;
}

.auth-side::before {
    width: 440px;
    height: 440px;
    right: -210px;
    top: -150px;
}

.auth-side::after {
    width: 310px;
    height: 310px;
    left: -190px;
    bottom: -160px;
}

.auth-side-content {
    position: relative;
    z-index: 2;
    max-width: 320px;
}

.auth-side-icon {
    width: 76px;
    height: 76px;
    margin: 0 auto 24px;
    display: grid;
    place-items: center;
    border: 1px solid rgba(255,255,255,.25);
    border-radius: 23px;
    background: #fff;
    color: #111;
    font-size: 32px;
    box-shadow: 0 18px 45px rgba(0,0,0,.28);
    animation: authFloat 4s ease-in-out infinite;
}

@keyframes authFloat {
    0%,100% { transform: translateY(0); }
    50% { transform: translateY(-7px); }
}

.auth-side h2 {
    margin: 0 0 10px;
    color: #fff;
    font-size: 32px;
    font-weight: 850;
    letter-spacing: -1px;
}

.auth-side p {
    margin: 0 auto 25px;
    color: rgba(255,255,255,.8);
    font-size: 13px;
    line-height: 1.7;
}

.auth-side-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    min-width: 145px;
    height: 48px;
    padding: 0 20px;
    border: 1px solid rgba(255,255,255,.72);
    border-radius: 12px;
    color: #fff;
    background: transparent;
    text-decoration: none;
    font-size: 13px;
    font-weight: 800;
    transition: .25s ease;
}

.auth-side-btn:hover {
    background: #fff;
    color: #111;
    transform: translateY(-2px);
}

.auth-alert {
    padding: 11px 13px;
    margin-bottom: 14px;
    border-radius: 11px;
    text-align: center;
    font-size: 12px;
    font-weight: 700;
}

.auth-alert.error {
    color: #fda4af;
    background: rgba(244,63,94,.15);
    border: 1px solid rgba(244,63,94,.2);
}

.auth-alert.success {
    color: #86efac;
    background: rgba(34,197,94,.15);
    border: 1px solid rgba(34,197,94,.2);
}

@media (max-width: 760px) {
    .auth-page { padding: 18px; }
    .auth-shell {
        grid-template-columns: 1fr;
        min-height: auto;
        border-radius: 24px;
    }
    .auth-side {
        order: -1;
        min-height: 300px;
        padding: 38px 28px;
    }
    .auth-side h2 { font-size: 27px; }
    .auth-side-icon {
        width: 62px;
        height: 62px;
        margin-bottom: 17px;
        font-size: 26px;
        border-radius: 19px;
    }
    .auth-form-side { padding: 38px 28px 34px; }
}

@media (max-width: 420px) {
    .auth-form-side { padding: 32px 20px 28px; }
}
'''

# ==================== SAHIFALAR ====================

LOGIN_PAGE = '''
<!DOCTYPE html>
<html>
<head>
    <title>Kirish | Kuzatuv Tizimi</title>
    <link href='https://unpkg.com/boxicons@2.1.4/css/boxicons.min.css' rel='stylesheet'>
    <style>''' + CSS_STYLES + '''</style>
</head>
<body>
<div class="auth-page" id="authPage">
    <button class="auth-theme-btn" id="themeBtn" type="button" aria-label="Oq/qora rejim">◐</button>
    <div class="auth-shell">
        <section class="auth-form-side">
            <div class="auth-brand"><span class="auth-brand-mark">◈</span>KUZATUV TIZIMI</div>
            <h1 class="auth-title">Xush kelibsiz</h1>
            <p class="auth-subtitle">Hisobingizga kirish uchun ma'lumotlarni kiriting.</p>
            {% if error %}<div class="auth-alert error">{{ error }}</div>{% endif %}
            <form class="auth-form" method="POST" action="/login">
                <div class="auth-field">
                    <input type="text" name="username" placeholder="Foydalanuvchi nomi" required>
                    <i class='bx bxs-user'></i>
                </div>
                <div class="auth-field">
                    <input type="password" name="password" placeholder="Parol" required>
                    <i class='bx bxs-lock-alt'></i>
                </div>
                <button type="submit" class="auth-submit">Kirish <i class='bx bx-right-arrow-alt'></i></button>
            </form>
            <div class="auth-switch">Hisobingiz yo'qmi? <a href="/register">Ro'yxatdan o'tish</a></div>
        </section>
        <section class="auth-side">
            <div class="auth-side-content">
                <div class="auth-side-icon">✓</div>
                <h2>Welcome Back!</h2>
                <p>Kuzatuv tizimining barcha imkoniyatlaridan foydalanish uchun profilingizga kiring.</p>
                <a class="auth-side-btn" href="/register">Ro'yxatdan o'tish <i class='bx bx-right-arrow-alt'></i></a>
            </div>
        </section>
    </div>
</div>
<script>
(function () {
    const page = document.getElementById('authPage');
    const btn = document.getElementById('themeBtn');
    function applyTheme(theme) {
        const dark = theme === 'dark';
        page.classList.toggle('auth-dark', dark);
        btn.textContent = dark ? '☀' : '◐';
        localStorage.setItem('auth-theme', theme);
    }
    applyTheme(localStorage.getItem('auth-theme') || 'light');
    btn.addEventListener('click', function () {
        applyTheme(page.classList.contains('auth-dark') ? 'light' : 'dark');
    });
})();
</script>
</body>
</html>
'''

REGISTER_PAGE = '''
<!DOCTYPE html>
<html>
<head>
    <title>Ro'yxatdan o'tish | Kuzatuv Tizimi</title>
    <link href='https://unpkg.com/boxicons@2.1.4/css/boxicons.min.css' rel='stylesheet'>
    <style>''' + CSS_STYLES + '''</style>
</head>
<body>
<div class="auth-page" id="authPage">
    <button class="auth-theme-btn" id="themeBtn" type="button" aria-label="Oq/qora rejim">◐</button>
    <div class="auth-shell">
        <section class="auth-form-side">
            <div class="auth-brand"><span class="auth-brand-mark">◈</span>KUZATUV TIZIMI</div>
            <h1 class="auth-title">Ro'yxatdan o'tish</h1>
            <p class="auth-subtitle">Yangi profilingizni bir necha soniyada yarating.</p>
            {% if error %}<div class="auth-alert error">{{ error }}</div>{% endif %}
            {% if success %}<div class="auth-alert success">{{ success }}</div>{% endif %}
            <form class="auth-form" method="POST" action="/register">
                <div class="auth-field">
                    <input type="text" name="username" placeholder="Foydalanuvchi nomi" required>
                    <i class='bx bxs-user'></i>
                </div>
                <div class="auth-field">
                    <input type="password" name="password" placeholder="Parol" required>
                    <i class='bx bxs-lock-alt'></i>
                </div>
                <div class="auth-field">
                    <input type="password" name="confirm_password" placeholder="Parolni tasdiqlang" required>
                    <i class='bx bxs-check-shield'></i>
                </div>
                <button type="submit" class="auth-submit">Ro'yxatdan o'tish <i class='bx bx-right-arrow-alt'></i></button>
            </form>
            <div class="auth-switch">Hisobingiz bormi? <a href="/login">Kirish</a></div>
        </section>
        <section class="auth-side">
            <div class="auth-side-content">
                <div class="auth-side-icon">＋</div>
                <h2>Welcome!</h2>
                <p>Yangi profil yarating va tizimga xavfsiz kirish uchun o'z hisobingizdan foydalaning.</p>
                <a class="auth-side-btn" href="/login">Kirish <i class='bx bx-log-in'></i></a>
            </div>
        </section>
    </div>
</div>
<script>
(function () {
    const page = document.getElementById('authPage');
    const btn = document.getElementById('themeBtn');
    function applyTheme(theme) {
        const dark = theme === 'dark';
        page.classList.toggle('auth-dark', dark);
        btn.textContent = dark ? '☀' : '◐';
        localStorage.setItem('auth-theme', theme);
    }
    applyTheme(localStorage.getItem('auth-theme') || 'light');
    btn.addEventListener('click', function () {
        applyTheme(page.classList.contains('auth-dark') ? 'light' : 'dark');
    });
})();
</script>
</body>
</html>
'''

ADMIN_PAGE = '''
<!DOCTYPE html>
<html>
<head>
    <title>Admin Panel | Kuzatuv Tizimi</title>
    <link href='https://unpkg.com/boxicons@2.1.4/css/boxicons.min.css' rel='stylesheet'>
    <style>''' + CSS_STYLES + '''</style>
</head>
<body>
    <div class="admin-header">
        <h1>📊 Admin Panel</h1>
        <div class="user-info">
            <span><i class='bx bxs-user-circle'></i> {{ username }}</span>
            <span class="time-badge"><i class='bx bx-time'></i> {{ current_time }}</span>
            <div class="logout-wrapper">
                <a href="/logout" class="logout-btn"><i class='bx bx-log-out'></i> Chiqish</a>
            </div>
        </div>
    </div>
    <div class="admin-container">
        <h2>👥 Foydalanuvchilar</h2>

        <div class="excel-buttons">
            <a href="/export_excel" class="btn-excel green">
                <i class='bx bx-download'></i> Excel yuklab olish (24 soat)
            </a>
            <a href="/export_excel_all" class="btn-excel purple">
                <i class='bx bx-download'></i> Barcha ma'lumotlar
            </a>
            <a href="/export_excel_detailed" class="btn-excel blue">
                <i class='bx bx-download'></i> Batafsil faoliyat
            </a>
        </div>

        <!-- Tozalash tugmalari -->
        <div class="excel-buttons" style="margin-top: 15px; border-top: 1px solid rgba(255,255,255,.05); padding-top: 15px;">
            <a href="/cleanup" class="btn-excel red">
                <i class='bx bx-trash'></i> Eski ma'lumotlarni tozalash
            </a>
            <a href="/cleanup_status" class="btn-excel orange">
                <i class='bx bx-stats'></i> Holatni ko'rish
            </a>
        </div>

        <div class="user-grid">
            {% for user in users %}
            <div class="user-card" onclick="location.href='/admin?user={{ user.id }}'">
                <div class="user-icon">👤</div>
                <h3>{{ user.username }}</h3>
                <div class="user-meta">
                    <span>📊 {{ user.activity_count }} aktivlik</span>
                    <span>📅 {{ user.created_at[:10] }}</span>
                </div>
            </div>
            {% endfor %}
        </div>
        {% if selected_user %}
        <div class="activities-section">
            <a href="/admin" class="back-btn"><i class='bx bx-arrow-back'></i> Orqaga</a>
            <h3>📋 {{ selected_user.username }} - Aktivliklar</h3>
            {% for act in activities %}
            <div class="activity-item">
                <div class="activity-info">
                    <strong>🖥 {{ act.app_name }}</strong>
                    {% if act.window_title %} - {{ act.window_title }}{% endif %}
                    {% if act.url %}<br>🌐 {{ act.url }}{% endif %}
                </div>
                <div class="activity-time">⏰ {{ act.start_time }}</div>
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
    <link href='https://unpkg.com/boxicons@2.1.4/css/boxicons.min.css' rel='stylesheet'>
    <style>''' + CSS_STYLES + '''</style>
</head>
<body>
    <div class="glow-orb glow-orb-1"></div>
    <div class="glow-orb glow-orb-2"></div>
    <div class="wrapper profile">
        <div class="profile-avatar">👤</div>
        <h1 style="font-size:28px;text-align:center;">Salom, {{ username }}!</h1>
        <p style="color:#51cf66;text-align:center;font-weight:500;margin-bottom:5px;">
            <i class='bx bxs-circle' style="font-size:10px;"></i> Tizimda
        </p>
        <p style="color:rgba(255,255,255,0.15);text-align:center;font-size:13px;">
            📅 Qo'shilgan: {{ created_at[:10] }}
        </p>
        <div class="profile-stats">
            <div class="profile-stat">
                <div class="number">{{ total_activities }}</div>
                <div class="label">Jami aktivliklar</div>
            </div>
            <div class="profile-stat">
                <div class="number">{{ today_activities }}</div>
                <div class="label">Bugungi</div>
            </div>
        </div>
        <a href="/logout" class="btn" style="text-align:center;display:block;text-decoration:none;">
            <i class='bx bx-log-out'></i> Chiqish
        </a>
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
        conn = sqlite3.connect('kuzatuv.db')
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
        conn = sqlite3.connect('kuzatuv.db')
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
    conn = sqlite3.connect('kuzatuv.db')
    c = conn.cursor()

    # Vaqtni O'zbekiston vaqtiga o'tkazib olish (SQLite da +5 soat)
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
            c.execute('''SELECT app_name,
                                window_title,
                                url,
                                datetime(start_time, '+5 hours') as start_time_uzb
                         FROM activities
                         WHERE user_id = ?
                         ORDER BY start_time DESC LIMIT 100''', (selected_user_id,))
            activities = [{'app_name': a[0] or 'Noma\'lum', 'window_title': a[1] or '',
                           'url': a[2] or '', 'start_time': a[3]} for a in c.fetchall()]
    conn.close()
    return render_template_string(ADMIN_PAGE, username=session['username'], users=users,
                                  selected_user=selected_user, activities=activities,
                                  current_time=get_uzbek_time().strftime('%H:%M:%S'))


@app.route('/profile')
@login_required
def user_profile():
    conn = sqlite3.connect('kuzatuv.db')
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


@app.route('/api/log_activity', methods=['POST'])
def log_activity():
    data = request.json
    username = data.get('username')
    password = data.get('password')
    conn = sqlite3.connect('kuzatuv.db')
    c = conn.cursor()
    c.execute("SELECT id FROM users WHERE username=? AND password=?", (username, password))
    user = c.fetchone()
    if not user:
        conn.close()
        return {'status': 'error'}, 401

    # O'zbekiston vaqti bilan yozish
    uzb_time = get_uzbek_time()

    c.execute('''INSERT INTO activities (user_id, app_name, window_title, url, start_time)
                 VALUES (?, ?, ?, ?, ?)''',
              (user[0], data.get('app_name'), data.get('window_title'), data.get('url'),
               uzb_time.strftime('%Y-%m-%d %H:%M:%S')))
    conn.commit()
    conn.close()
    return {'status': 'success'}


@app.route('/api/log_activity_detailed', methods=['POST'])
def log_activity_detailed():
    data = request.json
    username = data.get('username')
    password = data.get('password')

    conn = sqlite3.connect('kuzatuv.db')
    c = conn.cursor()
    c.execute("SELECT id FROM users WHERE username=? AND password=?", (username, password))
    user = c.fetchone()

    if not user:
        conn.close()
        return {'status': 'error', 'message': 'Invalid credentials'}, 401

    # O'zbekiston vaqti bilan yozish
    uzb_time = get_uzbek_time()

    c.execute('''INSERT INTO detailed_activities
                 (user_id, username, computer_name, computer_owner, app_name, window_title, url,
                  duration, traffic_sent, traffic_recv, session_start, session_end, created_at)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
              (user[0], username,
               data.get('computer_name', ''),
               data.get('computer_owner', ''),
               data.get('app_name', ''),
               data.get('window_title', ''),
               data.get('url', ''),
               data.get('duration', 0),
               data.get('traffic_sent', 0),
               data.get('traffic_recv', 0),
               data.get('session_start'),
               data.get('session_end'),
               uzb_time.strftime('%Y-%m-%d %H:%M:%S')))

    conn.commit()
    conn.close()
    return {'status': 'success'}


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
                body {{ font-family: Arial; background: #0a0a0f; color: #f8fafc; display: grid; place-items: center; min-height: 100vh; margin: 0; }}
                .card {{ background: rgba(20,24,36,.86); padding: 40px; border-radius: 20px; border: 1px solid rgba(255,255,255,.08); max-width: 500px; text-align: center; }}
                .success {{ color: #86efac; font-size: 48px; }}
                .info {{ color: #94a3b8; margin: 10px 0; }}
                .btn {{ display: inline-block; padding: 12px 30px; background: linear-gradient(110deg, #0ea5e9, #6366f1); border-radius: 12px; color: white; text-decoration: none; margin-top: 20px; }}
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
        body { font-family: Arial; background: #0a0a0f; color: #f8fafc; display: grid; place-items: center; min-height: 100vh; margin: 0; }
        .card { background: rgba(20,24,36,.86); padding: 40px; border-radius: 20px; border: 1px solid rgba(255,255,255,.08); max-width: 450px; text-align: center; }
        input, button { width: 100%; padding: 12px; margin: 10px 0; border-radius: 12px; border: 1px solid rgba(255,255,255,.1); background: rgba(255,255,255,.05); color: white; font-size: 16px; }
        button { background: linear-gradient(110deg, #0ea5e9, #6366f1); border: none; cursor: pointer; font-weight: bold; }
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
    conn = sqlite3.connect('kuzatuv.db')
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

    return f"""
    <html>
    <head><title>Tozalash holati</title>
    <style>
        body {{ font-family: Arial; background: #0a0a0f; color: #f8fafc; display: grid; place-items: center; min-height: 100vh; margin: 0; }}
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
            <div class="stat">
                <span class="label">📋 Jami activities</span>
                <span class="value">{total_activities}</span>
            </div>
            <div class="stat">
                <span class="label">📋 Jami detailed_activities</span>
                <span class="value">{total_detailed}</span>
            </div>
            <div class="stat">
                <span class="label">🕐 Eng eski activity</span>
                <span class="value">{min_act or 'Yo\'q'}</span>
            </div>
            <div class="stat">
                <span class="label">🕐 Eng yangi activity</span>
                <span class="value">{max_act or 'Yo\'q'}</span>
            </div>
            <div class="stat">
                <span class="label">🕐 Eng eski detailed</span>
                <span class="value">{min_det or 'Yo\'q'}</span>
            </div>
            <div class="stat">
                <span class="label">🕐 Eng yangi detailed</span>
                <span class="value">{max_det or 'Yo\'q'}</span>
            </div>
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
        conn = sqlite3.connect('kuzatuv.db')
        yesterday = (get_uzbek_time() - timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S')

        query = '''
                SELECT username, \
                       computer_name, \
                       computer_owner, \
                       app_name, \
                       window_title, \
                       url, \
                       duration, \
                       traffic_sent, \
                       traffic_recv, \
                       datetime(session_start, '+5 hours') as session_start_uzb, \
                       datetime(session_end, '+5 hours')   as session_end_uzb
                FROM detailed_activities
                WHERE created_at >= ?
                ORDER BY session_start DESC \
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
        conn = sqlite3.connect('kuzatuv.db')
        query = '''
                SELECT username, \
                       computer_name, \
                       computer_owner, \
                       app_name, \
                       window_title, \
                       url, \
                       duration, \
                       traffic_sent, \
                       traffic_recv, \
                       datetime(session_start, '+5 hours') as session_start_uzb, \
                       datetime(session_end, '+5 hours')   as session_end_uzb, \
                       datetime(created_at, '+5 hours')    as created_at_uzb
                FROM detailed_activities
                ORDER BY session_start DESC \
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
        conn = sqlite3.connect('kuzatuv.db')
        query = '''
                SELECT u.username, \
                       da.computer_name, \
                       da.computer_owner, \
                       da.app_name, \
                       da.window_title, \
                       da.url, \
                       da.duration, \
                       da.traffic_sent, \
                       da.traffic_recv, \
                       datetime(da.session_start, '+5 hours') as session_start_uzb, \
                       datetime(da.session_end, '+5 hours')   as session_end_uzb, \
                       datetime(da.created_at, '+5 hours')    as created_at_uzb
                FROM detailed_activities da
                         JOIN users u ON u.id = da.user_id
                ORDER BY da.created_at DESC LIMIT 1000 \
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

    # Avtomatik tozalash thread'ini ishga tushirish
    cleanup_thread = threading.Thread(target=auto_cleanup_scheduler, daemon=True)
    cleanup_thread.start()
    logger.info("🔄 Avtomatik tozalash scheduler ishga tushdi")

    # Dastlabki tozalash
    logger.info("🧹 Dastlabki tozalash boshlandi...")
    delete_old_data(days_to_keep=1)

    print("=" * 50)
    print("🚀 KUZATUV TIZIMI ISHGA TUSHDI")
    print("=" * 50)
    print("📌 Admin login: admin")
    print("📌 Admin parol: admin123")
    print("📌 Vaqt zonasi: O'zbekiston (+5 soat)")
    print("📌 Avtomatik tozalash: har kuni 00:00 da (1 kunlik ma'lumot saqlanadi)")
    print("📌 Qo'lda tozalash: /cleanup")
    print("📌 Holat ko'rish: /cleanup_status")
    print("=" * 50)

    socketio.run(app, host='0.0.0.0', port=port, debug=False, allow_unsafe_werkzeug=True)