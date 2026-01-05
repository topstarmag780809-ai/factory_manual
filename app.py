import os
import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'factory_manual_key_2026'

# 경로 설정
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'files')
BANNER_FOLDER = os.path.join(BASE_DIR, 'static', 'images')
DB_PATH = os.path.join(BASE_DIR, 'manual.db')

for folder in [UPLOAD_FOLDER, BANNER_FOLDER]:
    os.makedirs(folder, exist_ok=True)

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS settings (
        id INTEGER PRIMARY KEY,
        main_title TEXT, sub_title TEXT, banner_img TEXT,
        cat1_name TEXT, cat1_img TEXT,
        cat2_name TEXT, cat2_img TEXT,
        cat3_name TEXT, cat3_img TEXT
    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS manuals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT, description TEXT, file_name TEXT, category_id INTEGER
    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS timestamps (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        manual_id INTEGER, label TEXT, seconds INTEGER,
        FOREIGN KEY (manual_id) REFERENCES manuals (id)
    )''')
    cursor.execute("SELECT COUNT(*) FROM settings")
    if cursor.fetchone()[0] == 0:
        cursor.execute('''INSERT INTO settings VALUES (1, 
            '산업용 기계 매뉴얼 센터', '안전한 작업과 정밀한 설비 운용을 위한 통합 매뉴얼 시스템입니다.', 'default_banner.jpg',
            '운용 매뉴얼', 'cat1_default.jpg',
            '안전 수칙', 'cat2_default.jpg',
            '유지 보수', 'cat3_default.jpg')''')
    conn.commit()
    conn.close()

init_db()

def get_file_type(filename):
    ext = filename.split('.')[-1].lower()
    if ext in ['mp4', 'mov', 'avi', 'wmv']: return 'video'
    if ext in ['jpg', 'jpeg', 'png', 'gif']: return 'image'
    return 'doc'

@app.context_processor
def inject_nav_data():
    conn = get_db()
    config = conn.execute("SELECT * FROM settings WHERE id=1").fetchone()
    conn.close()
    return {'nav_config': config}

@app.route('/')
def index():
    query = request.args.get('q', '').upper()
    conn = get_db()
    if query:
        rows = conn.execute("SELECT * FROM manuals WHERE UPPER(title) LIKE ? ORDER BY id DESC", ('%' + query + '%',)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM manuals ORDER BY id DESC").fetchall()
    config = conn.execute("SELECT * FROM settings WHERE id=1").fetchone()
    items = []
    for row in rows:
        item = dict(row)
        item['file_type'] = get_file_type(item['file_name'])
        item['file_url'] = f"/static/files/{item['file_name']}"
        items.append(item)
    conn.close()
    return render_template('index.html', items=items, config=config, query=query)

@app.route('/category/<int:cat_id>')
def category_page(cat_id):
    conn = get_db()
    rows = conn.execute("SELECT * FROM manuals WHERE category_id = ? ORDER BY id DESC", (cat_id,)).fetchall()
    config = conn.execute("SELECT * FROM settings WHERE id=1").fetchone()
    cat_name = config[f'cat{cat_id}_name']
    cat_img = config[f'cat{cat_id}_img']
    items = [dict(row) for row in rows]
    for item in items:
        item['file_url'] = f"/static/files/{item['file_name']}"
    conn.close()
    return render_template('category.html', items=items, config=config, cat_name=cat_name, cat_img=cat_img)

@app.route('/detail/<int:item_id>')
def detail_page(item_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM manuals WHERE id = ?", (item_id,)).fetchone()
    ts_rows = conn.execute("SELECT * FROM timestamps WHERE manual_id = ? ORDER BY seconds ASC", (item_id,)).fetchall()
    config = conn.execute("SELECT * FROM settings WHERE id=1").fetchone()
    conn.close()
    if not row: return "파일을 찾을 수 없습니다.", 404
    item = dict(row)
    item['file_type'] = get_file_type(item['file_name'])
    item['file_url'] = f"/static/files/{item['file_name']}"
    return render_template('detail.html', item=item, config=config, timestamps=ts_rows)

@app.route('/admin')
def admin():
    if not session.get('logged_in'): return redirect(url_for('login'))
    conn = get_db()
    items = conn.execute("SELECT * FROM manuals ORDER BY id DESC").fetchall()
    config = conn.execute("SELECT * FROM settings WHERE id=1").fetchone()
    conn.close()
    return render_template('admin.html', items=items, config=config)

@app.route('/admin/settings', methods=['GET', 'POST'])
def edit_settings():
    if not session.get('logged_in'): return redirect(url_for('login'))
    conn = get_db()
    if request.method == 'POST':
        conn.execute('''UPDATE settings SET main_title=?, sub_title=?, cat1_name=?, cat2_name=?, cat3_name=? WHERE id=1''',
                     (request.form['main_title'], request.form['sub_title'], request.form['cat1_name'], request.form['cat2_name'], request.form['cat3_name']))
        for key in ['banner_img', 'cat1_img', 'cat2_img', 'cat3_img']:
            img_file = request.files.get(key)
            if img_file and img_file.filename:
                filename = secure_filename(img_file.filename)
                img_file.save(os.path.join(BANNER_FOLDER, filename))
                conn.execute(f"UPDATE settings SET {key}=? WHERE id=1", (filename,))
        conn.commit()
        conn.close()
        return redirect(url_for('admin'))
    config = conn.execute("SELECT * FROM settings WHERE id=1").fetchone()
    conn.close()
    return render_template('settings.html', config=config)

@app.route('/admin/add', methods=['GET', 'POST'])
def add_manual():
    if not session.get('logged_in'): return redirect(url_for('login'))
    if request.method == 'POST':
        file = request.files.get('main_file')
        if file:
            filename = secure_filename(file.filename)
            file.save(os.path.join(UPLOAD_FOLDER, filename))
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("INSERT INTO manuals (title, description, file_name, category_id) VALUES (?, ?, ?, ?)",
                         (request.form['title'], request.form['description'], filename, int(request.form['category_id'])))
            manual_id = cursor.lastrowid
            labels, secs = request.form.getlist('ts_label[]'), request.form.getlist('ts_seconds[]')
            for l, s in zip(labels, secs):
                if l and s: cursor.execute("INSERT INTO timestamps (manual_id, label, seconds) VALUES (?, ?, ?)", (manual_id, l, int(s)))
            conn.commit()
            conn.close()
        return redirect(url_for('admin'))
    return render_template('edit.html', mode='등록', item=None)

@app.route('/admin/edit/<int:item_id>', methods=['GET', 'POST'])
def edit_manual(item_id):
    if not session.get('logged_in'): return redirect(url_for('login'))
    conn = get_db()
    if request.method == 'POST':
        conn.execute("UPDATE manuals SET title=?, description=?, category_id=? WHERE id=?", 
                     (request.form['title'], request.form['description'], int(request.form['category_id']), item_id))
        file = request.files.get('main_file')
        if file and file.filename:
            filename = secure_filename(file.filename)
            file.save(os.path.join(UPLOAD_FOLDER, filename))
            conn.execute("UPDATE manuals SET file_name=? WHERE id=?", (filename, item_id))
        conn.execute("DELETE FROM timestamps WHERE manual_id=?", (item_id,))
        labels, secs = request.form.getlist('ts_label[]'), request.form.getlist('ts_seconds[]')
        for l, s in zip(labels, secs):
            if l and s: conn.execute("INSERT INTO timestamps (manual_id, label, seconds) VALUES (?, ?, ?)", (item_id, l, int(s)))
        conn.commit()
        conn.close()
        return redirect(url_for('admin'))
    item = conn.execute("SELECT * FROM manuals WHERE id=?", (item_id,)).fetchone()
    ts = conn.execute("SELECT * FROM timestamps WHERE manual_id=? ORDER BY seconds ASC", (item_id,)).fetchall()
    config = conn.execute("SELECT * FROM settings WHERE id=1").fetchone()
    conn.close()
    return render_template('edit.html', mode='수정', item=item, timestamps=ts, config=config)

@app.route('/admin/delete/<int:item_id>')
def delete_manual(item_id):
    if not session.get('logged_in'): return redirect(url_for('login'))
    conn = get_db()
    conn.execute("DELETE FROM manuals WHERE id=?", (item_id,))
    conn.execute("DELETE FROM timestamps WHERE manual_id=?", (item_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('admin'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        if request.form['username'] == 'admin' and request.form['password'] == '1234':
            session['logged_in'] = True
            return redirect(url_for('admin'))
        return "<script>alert('실패'); history.back();</script>"
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)