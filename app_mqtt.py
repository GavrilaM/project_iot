from flask import Flask, render_template_string, request, send_from_directory, redirect, url_for
import paho.mqtt.client as mqtt
import json
import random
import os
from datetime import datetime

app = Flask(__name__)
APP_DIR = os.path.dirname(__file__)
PHOTO_DIR = os.path.join(APP_DIR, "photos")
os.makedirs(PHOTO_DIR, exist_ok=True)

# --- KONFIGURASI ---
BROKER_ADDRESS = "localhost"
PORT = 1883
TOPIC = "gavri/project/alarm/data"
PAGE_SIZE = 20

# Data Terkini
current_data = {
    "device_id": "Menunggu...",
    "status": "MENUNGGU...",
    "temp": "--",
    "hum": "--",
    "timestamp": "--:--:--"
}

# LOG HISTORY (List Kosong)
log_history = [] 

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print(f"Flask Terhubung!")
        client.subscribe(TOPIC)

def on_message(client, userdata, msg):
    global current_data, log_history
    try:
        payload = json.loads(msg.payload.decode())
        current_data = payload
        
        # --- LOGIKA LOGGING ---
        # Masukkan data baru ke paling atas list (index 0)
        log_history.insert(0, payload)
        
        # Batasi cuma simpan 10 data terakhir biar gak berat
        if len(log_history) > 10:
            log_history.pop() # Hapus yang paling lama
            
        print(f"Data: {payload['status']}")
    except: pass

client_id = f"Flask_Server_{random.randint(1000,9999)}"
mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id)
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message
try:
    mqtt_client.connect(BROKER_ADDRESS, PORT)
    mqtt_client.loop_start()
except:
    pass

# --- DASHBOARD UI DENGAN TABEL LOG ---
HTML_PAGE = """
<!DOCTYPE html>
<html>
<head>
    <meta http-equiv="refresh" content="2">
    <title>Smart Alarm Dashboard</title>
    <style>
        body { font-family: Inter, Arial, sans-serif; padding: 24px; background: #F8F9FA; color: #222; }
        header { display:flex; justify-content:space-between; align-items:center; margin-bottom:24px; }
        nav a { margin-right:16px; text-decoration:none; color:#2C3E50; font-weight:600; }
        .container { max-width: 1000px; margin: 0 auto; }
        .card { background:#fff; border:1px solid #e5e7eb; border-radius:12px; padding:20px; margin-bottom:20px; }
        .status { display:flex; gap:12px; align-items:center; }
        .badge { padding:6px 12px; border-radius:999px; font-weight:600; color:#fff; }
        .badge.green { background:#27ae60; }
        .badge.red { background:#c0392b; }
        .metric { display:flex; justify-content:space-between; }
        .metric .item { flex:1; text-align:center; }
        .metric .value { font-size:28px; font-weight:700; }
        table { width:100%; border-collapse:collapse; background:#fff; border:1px solid #e5e7eb; border-radius:12px; overflow:hidden; }
        th, td { padding:12px 14px; border-bottom:1px solid #eee; text-align:left; }
        th { background:#2C3E50; color:#fff; }
        tr:nth-child(even) { background:#fafafa; }
        .footer { text-align:center; color:#6b7280; margin-top:24px; }
        .button { display:inline-block; padding:8px 14px; border-radius:8px; text-decoration:none; background:#2C3E50; color:#fff; }
        .muted { color:#6b7280; }
    </style>
</head>
<body>
    <header>
        <div>
            <strong>Smart Alarm</strong>
        </div>
        <nav>
            <a href="/">Dashboard</a>
            <a href="/gallery">Galeri Foto</a>
        </nav>
    </header>
    <div class="container">
        <div class="card">
            <div class="status">
                <div class="badge {{ 'red' if 'BAHAYA' in data.status else 'green' }}">{{ data.status }}</div>
                <div class="muted">{{ data.device_id }}</div>
                <div class="muted">Update: {{ data.timestamp }}</div>
            </div>
            <div class="metric" style="margin-top:16px;">
                <div class="item"><div class="value">{{ data.temp }}°C</div><div class="muted">Suhu</div></div>
                <div class="item"><div class="value">{{ data.hum }}%</div><div class="muted">Kelembapan</div></div>
                <div class="item"><div class="value">{{ stats.today_photos }}</div><div class="muted">Foto Hari Ini</div></div>
                <div class="item"><div class="value">{{ stats.total_photos }}</div><div class="muted">Total Foto</div></div>
            </div>
        </div>
        <div class="card">
            <div style="display:flex; justify-content:space-between; align-items:center;">
                <h3 style="margin:0;">Log Sensor</h3>
                <a class="button" href="/gallery">Lihat Galeri</a>
            </div>
            <table style="margin-top:12px;">
                <thead>
                    <tr>
                        <th>Jam</th>
                        <th>Status</th>
                        <th>Suhu</th>
                    </tr>
                </thead>
                <tbody>
                    {% for log in history %}
                    <tr>
                        <td>{{ log.timestamp }}</td>
                        <td>{{ log.status }}</td>
                        <td>{{ log.temp }}°C</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
        <div class="footer">© Smart Alarm</div>
    </div>
</body>
</html>
"""

def _photo_list(date=None, search=None, page=1):
    files = [f for f in os.listdir(PHOTO_DIR) if f.lower().endswith((".jpg", ".jpeg", ".png"))]
    items = []
    for f in files:
        p = os.path.join(PHOTO_DIR, f)
        st = os.stat(p)
        ts = datetime.fromtimestamp(st.st_mtime)
        if date and ts.strftime("%Y-%m-%d") != date:
            continue
        if search and search.lower() not in f.lower():
            continue
        items.append({
            "filename": f,
            "size": st.st_size,
            "captured_at": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "path": f
        })
    items.sort(key=lambda x: x["captured_at"], reverse=True)
    total = len(items)
    start = (page-1)*PAGE_SIZE
    end = start + PAGE_SIZE
    return items[start:end], total

def _stats():
    today = datetime.now().strftime("%Y-%m-%d")
    today_items, _ = _photo_list(date=today, search=None, page=1)
    all_files = [f for f in os.listdir(PHOTO_DIR) if f.lower().endswith((".jpg", ".jpeg", ".png"))]
    return {"today_photos": len(today_items), "total_photos": len(all_files)}

@app.route('/')
def index():
    return render_template_string(HTML_PAGE, data=current_data, history=log_history, stats=_stats())

GALLERY_PAGE = """
<!DOCTYPE html>
<html>
<head>
    <title>Galeri Foto</title>
    <style>
        body{font-family:Inter, Arial, sans-serif; padding:24px; background:#F8F9FA; color:#222}
        .container{max-width:1000px; margin:0 auto}
        header{display:flex; justify-content:space-between; align-items:center; margin-bottom:24px}
        nav a{margin-right:16px; text-decoration:none; color:#2C3E50; font-weight:600}
        .grid{display:grid; grid-template-columns:repeat(4,1fr); gap:16px}
        .card{background:#fff; border:1px solid #e5e7eb; border-radius:12px; overflow:hidden}
        img{width:100%; height:180px; object-fit:cover; display:block}
        .meta{padding:10px; font-size:12px; color:#6b7280}
        .toolbar{display:flex; gap:8px; margin-bottom:16px}
        input, select{padding:8px 10px; border:1px solid #e5e7eb; border-radius:8px}
        .pager{margin-top:16px; display:flex; gap:8px}
        .button{padding:8px 14px; border-radius:8px; text-decoration:none; background:#2C3E50; color:#fff}
        @media(max-width:900px){.grid{grid-template-columns:repeat(2,1fr)}}
    </style>
    </head>
<body>
    <header>
        <div><strong>Smart Alarm</strong></div>
        <nav>
            <a href="/">Dashboard</a>
            <a href="/gallery">Galeri Foto</a>
        </nav>
    </header>
    <div class="container">
        <div class="toolbar">
            <form method="get" action="/gallery" style="display:flex; gap:8px">
                <input type="date" name="date" value="{{ date }}">
                <input type="text" name="q" placeholder="Cari nama file" value="{{ q }}">
                <input type="hidden" name="page" value="1">
                <button class="button" type="submit">Filter</button>
            </form>
        </div>
        <div class="grid">
            {% for ph in photos %}
            <a class="card" href="/photo/{{ ph.filename }}">
                <img src="/photos/{{ ph.filename }}" alt="{{ ph.filename }}">
                <div class="meta">{{ ph.captured_at }} • {{ ph.size }} bytes</div>
            </a>
            {% endfor %}
        </div>
        <div class="pager">
            {% if page>1 %}
            <a class="button" href="/gallery?date={{ date }}&q={{ q }}&page={{ page-1 }}">Prev</a>
            {% endif %}
            {% if total > page*page_size %}
            <a class="button" href="/gallery?date={{ date }}&q={{ q }}&page={{ page+1 }}">Next</a>
            {% endif %}
        </div>
    </div>
</body>
</html>
"""

@app.route('/gallery')
def gallery():
    date = request.args.get('date')
    q = request.args.get('q')
    try:
        page = int(request.args.get('page', '1'))
    except:
        page = 1
    photos, total = _photo_list(date=date, search=q, page=page)
    return render_template_string(GALLERY_PAGE, photos=photos, date=(date or ''), q=(q or ''), page=page, total=total, page_size=PAGE_SIZE)

PHOTO_PAGE = """
<!DOCTYPE html>
<html>
<head>
    <title>Detail Foto</title>
    <style>
        body{font-family:Inter, Arial, sans-serif; padding:24px; background:#F8F9FA; color:#222}
        .container{max-width:1000px; margin:0 auto}
        header{display:flex; justify-content:space-between; align-items:center; margin-bottom:24px}
        nav a{margin-right:16px; text-decoration:none; color:#2C3E50; font-weight:600}
        .viewer{background:#000; border-radius:12px; overflow:hidden}
        img{width:100%; height:auto; display:block}
        .panel{background:#fff; border:1px solid #e5e7eb; border-radius:12px; padding:16px; margin-top:16px}
        .button{padding:8px 14px; border-radius:8px; text-decoration:none; background:#2C3E50; color:#fff}
        .meta{color:#6b7280}
    </style>
</head>
<body>
    <header>
        <div><strong>Smart Alarm</strong></div>
        <nav>
            <a href="/">Dashboard</a>
            <a href="/gallery">Galeri Foto</a>
        </nav>
    </header>
    <div class="container">
        <div class="viewer">
            <img src="/photos/{{ filename }}" alt="{{ filename }}">
        </div>
        <div class="panel">
            <div><strong>{{ filename }}</strong></div>
            <div class="meta">Ukuran: {{ meta.size }} bytes</div>
            <div class="meta">Waktu: {{ meta.captured_at }}</div>
            <div style="margin-top:12px">
                <a class="button" href="/download/{{ filename }}">Download</a>
            </div>
        </div>
    </div>
</body>
</html>
"""

@app.route('/photo/<path:filename>')
def photo_detail(filename):
    p = os.path.join(PHOTO_DIR, filename)
    if not os.path.isfile(p):
        return redirect(url_for('gallery'))
    st = os.stat(p)
    ts = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    meta = {"size": st.st_size, "captured_at": ts}
    return render_template_string(PHOTO_PAGE, filename=filename, meta=meta)

@app.route('/photos/<path:filename>')
def photos_static(filename):
    return send_from_directory(PHOTO_DIR, filename)

@app.route('/download/<path:filename>')
def download(filename):
    return send_from_directory(PHOTO_DIR, filename, as_attachment=True)

@app.route('/api/photos', methods=['POST'])
def upload_photo():
    f = request.files.get('file')
    if not f:
        return {"ok": False, "error": "no_file"}, 400
    name = f.filename
    if not name:
        name = f"photo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
    p = os.path.join(PHOTO_DIR, name)
    f.save(p)
    return {"ok": True, "filename": name}

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)
