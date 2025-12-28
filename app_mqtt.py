"""
===================================================================
SMART SECURITY SYSTEM - FLASK SERVER
===================================================================
File        : app_mqtt.py
Description : Flask server for security monitoring dashboard.
              Receives sensor data via MQTT and displays on web UI.
UI          : Bootstrap 5 Modern Dashboard
Author      : Gavri
===================================================================
"""

# ========================================
# SECTION 1: LIBRARY IMPORTS
# ========================================
from flask import Flask, render_template_string, request, send_from_directory, redirect, url_for
import paho.mqtt.client as mqtt
import json
import random
import os
import logging
from datetime import datetime


# ========================================
# SECTION 2: LOGGING CONFIGURATION
# ========================================
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s: %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)


# ========================================
# SECTION 3: APPLICATION CONFIGURATION
# ========================================

# Flask Configuration
app = Flask(__name__)
APP_DIR = os.path.dirname(__file__)
PHOTO_DIR = os.path.join(APP_DIR, "photos")
os.makedirs(PHOTO_DIR, exist_ok=True)

# MQTT Configuration
MQTT_BROKER = "localhost"
MQTT_PORT = 1883
TOPIC_DATA = "gavri/project/alarm/data"
TOPIC_ALERT = "gavri/project/alarm/alert"

# Display Configuration
LOG_DISPLAY_COUNT = 5    # Number of logs shown on dashboard
PHOTOS_PER_PAGE = 20     # Photos per page in gallery


# ========================================
# SECTION 4: GLOBAL STATE
# ========================================

# Current sensor data (updated via MQTT)
sensor_data = {
    "device_id": "Waiting...",
    "status": "WAITING...",
    "temp": "--",
    "hum": "--",
    "timestamp": "--:--:--",
    "dht_ok": False
}

# Activity log history
activity_log = []

# MQTT connection status
mqtt_connected = False


# ========================================
# SECTION 5: MQTT HANDLERS
# ========================================

def on_connect(client, userdata, flags, rc):
    """Callback when connected to MQTT broker."""
    global mqtt_connected
    if rc == 0:
        mqtt_connected = True
        logger.info("Connected to MQTT broker")
        client.subscribe(TOPIC_DATA)
        client.subscribe(TOPIC_ALERT)
    else:
        mqtt_connected = False
        logger.error(f"MQTT connection failed with code: {rc}")


def on_disconnect(client, userdata, rc):
    """Callback when disconnected from MQTT broker."""
    global mqtt_connected
    mqtt_connected = False
    logger.warning("Disconnected from MQTT broker")


def on_message(client, userdata, msg):
    """Callback when MQTT message received."""
    global sensor_data, activity_log
    
    try:
        payload = json.loads(msg.payload.decode())
        
        # Update current sensor data
        sensor_data = payload
        
        # Add to activity log
        activity_log.insert(0, payload.copy())
        
        # Limit log size
        if len(activity_log) > LOG_DISPLAY_COUNT:
            activity_log.pop()
        
        logger.info(f"Data received: {payload.get('status', 'unknown')}")
        
    except json.JSONDecodeError:
        logger.warning("Failed to decode MQTT JSON payload")
    except Exception as e:
        logger.error(f"Error processing MQTT message: {e}")


# Initialize MQTT Client
client_id = f"Flask_Dashboard_{random.randint(1000, 9999)}"
mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id)
mqtt_client.on_connect = on_connect
mqtt_client.on_disconnect = on_disconnect
mqtt_client.on_message = on_message

try:
    mqtt_client.connect(MQTT_BROKER, MQTT_PORT)
    mqtt_client.loop_start()
    logger.info(f"Connecting to MQTT broker at {MQTT_BROKER}:{MQTT_PORT}")
except Exception as e:
    logger.error(f"MQTT connection failed: {e}")


# ========================================
# SECTION 6: HELPER FUNCTIONS
# ========================================

def get_latest_photo():
    """
    Get information about the most recently uploaded photo.
    
    Returns:
        dict: Photo info (filename, timestamp) or None if no photos exist
    """
    try:
        files = [f for f in os.listdir(PHOTO_DIR) 
                 if f.lower().endswith(('.jpg', '.jpeg', '.png'))]
        
        if not files:
            return None
        
        # Sort by modification time (newest first)
        files_with_time = []
        for f in files:
            path = os.path.join(PHOTO_DIR, f)
            mtime = os.path.getmtime(path)
            files_with_time.append((f, mtime))
        
        files_with_time.sort(key=lambda x: x[1], reverse=True)
        
        filename, mtime = files_with_time[0]
        timestamp = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
        
        return {"filename": filename, "timestamp": timestamp}
        
    except Exception:
        return None


def get_photo_statistics():
    """
    Calculate photo statistics.
    
    Returns:
        dict: Count of photos today and total
    """
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        files = [f for f in os.listdir(PHOTO_DIR) 
                 if f.lower().endswith(('.jpg', '.jpeg', '.png'))]
        
        photos_today = 0
        for f in files:
            path = os.path.join(PHOTO_DIR, f)
            mtime = datetime.fromtimestamp(os.path.getmtime(path))
            if mtime.strftime("%Y-%m-%d") == today:
                photos_today += 1
        
        return {
            "photos_today": photos_today,
            "total_photos": len(files)
        }
    except Exception:
        return {"photos_today": 0, "total_photos": 0}


def get_photo_list(date_filter=None, search_query=None, page=1):
    """
    Get filtered and paginated photo list.
    
    Args:
        date_filter: Filter by date (YYYY-MM-DD format)
        search_query: Filter by filename
        page: Page number for pagination
        
    Returns:
        tuple: (list of photo dicts, total count)
    """
    try:
        files = [f for f in os.listdir(PHOTO_DIR) 
                 if f.lower().endswith(('.jpg', '.jpeg', '.png'))]
        
        items = []
        for f in files:
            path = os.path.join(PHOTO_DIR, f)
            stat = os.stat(path)
            timestamp = datetime.fromtimestamp(stat.st_mtime)
            
            # Apply date filter
            if date_filter and timestamp.strftime("%Y-%m-%d") != date_filter:
                continue
            
            # Apply search filter
            if search_query and search_query.lower() not in f.lower():
                continue
            
            items.append({
                "filename": f,
                "size": stat.st_size,
                "timestamp": timestamp.strftime("%Y-%m-%d %H:%M:%S")
            })
        
        # Sort by timestamp (newest first)
        items.sort(key=lambda x: x["timestamp"], reverse=True)
        
        # Apply pagination
        total = len(items)
        start = (page - 1) * PHOTOS_PER_PAGE
        end = start + PHOTOS_PER_PAGE
        
        return items[start:end], total
        
    except Exception:
        return [], 0


# ========================================
# SECTION 7: HTML TEMPLATES
# ========================================

# Main Dashboard Template
HTML_DASHBOARD = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta http-equiv="refresh" content="2">
    <title>Smart Security Dashboard</title>
    
    <!-- Bootstrap 5 CDN -->
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
    
    <style>
        :root {
            --bg-primary: #0f172a;
            --bg-secondary: #1e293b;
            --text-primary: #f8fafc;
            --text-muted: #94a3b8;
            --status-safe: #22c55e;
            --status-danger: #ef4444;
            --accent-blue: #3b82f6;
        }
        
        body {
            background: var(--bg-primary);
            color: var(--text-primary);
            min-height: 100vh;
            font-family: 'Segoe UI', system-ui, sans-serif;
        }
        
        .navbar {
            background: var(--bg-secondary) !important;
            border-bottom: 1px solid rgba(255,255,255,0.1);
        }
        
        .card {
            background: var(--bg-secondary);
            border: 1px solid rgba(255,255,255,0.1);
            border-radius: 12px;
        }
        
        .card-metric {
            text-align: center;
            padding: 1.5rem;
        }
        
        .metric-icon {
            font-size: 1.75rem;
            margin-bottom: 0.5rem;
            opacity: 0.9;
        }
        
        .metric-value {
            font-size: 2rem;
            font-weight: 700;
            margin-bottom: 0.25rem;
        }
        
        .metric-label {
            color: var(--text-muted);
            font-size: 0.875rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }
        
        .status-badge {
            display: inline-block;
            padding: 0.625rem 1.5rem;
            border-radius: 50px;
            font-weight: 600;
            font-size: 1.125rem;
            letter-spacing: 0.025em;
        }
        
        .status-safe {
            background: rgba(34, 197, 94, 0.15);
            color: var(--status-safe);
            border: 2px solid var(--status-safe);
        }
        
        .status-danger {
            background: rgba(239, 68, 68, 0.15);
            color: var(--status-danger);
            border: 2px solid var(--status-danger);
            animation: pulse 1.5s ease-in-out infinite;
        }
        
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.7; }
        }
        
        .connection-indicator {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            font-size: 0.875rem;
        }
        
        .connection-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
        }
        
        .dot-connected { background: var(--status-safe); }
        .dot-disconnected { background: var(--status-danger); }
        
        .photo-container {
            border-radius: 8px;
            overflow: hidden;
            background: #000;
        }
        
        .photo-container img {
            width: 100%;
            height: 280px;
            object-fit: cover;
        }
        
        .photo-placeholder {
            height: 280px;
            display: flex;
            align-items: center;
            justify-content: center;
            color: var(--text-muted);
            background: rgba(0,0,0,0.3);
        }
        
        .table {
            color: var(--text-primary);
            margin-bottom: 0;
        }
        
        .table thead th {
            background: rgba(255,255,255,0.05);
            border-bottom: 1px solid rgba(255,255,255,0.1);
            font-weight: 600;
            font-size: 0.8125rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            padding: 0.75rem 1rem;
        }
        
        .table tbody td {
            padding: 0.75rem 1rem;
            border-bottom: 1px solid rgba(255,255,255,0.05);
            vertical-align: middle;
        }
        
        .table tbody tr:hover {
            background: rgba(255,255,255,0.02);
        }
        
        .badge-status {
            padding: 0.25rem 0.625rem;
            border-radius: 50px;
            font-weight: 500;
            font-size: 0.75rem;
            text-transform: uppercase;
        }
        
        .badge-safe {
            background: rgba(34, 197, 94, 0.15);
            color: var(--status-safe);
        }
        
        .badge-danger {
            background: rgba(239, 68, 68, 0.15);
            color: var(--status-danger);
        }
        
        .section-title {
            font-size: 1rem;
            font-weight: 600;
            margin-bottom: 1rem;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }
        
        .footer-text {
            color: var(--text-muted);
            font-size: 0.8125rem;
        }
    </style>
</head>
<body>
    <!-- Navigation Bar -->
    <nav class="navbar navbar-dark py-3">
        <div class="container">
            <span class="navbar-brand fw-bold mb-0">
                Smart Security Dashboard
            </span>
            <div class="d-flex align-items-center gap-3">
                <span class="connection-indicator">
                    <span class="connection-dot {{ 'dot-connected' if mqtt_connected else 'dot-disconnected' }}"></span>
                    {{ 'Connected' if mqtt_connected else 'Disconnected' }}
                </span>
                <a href="/gallery" class="btn btn-outline-light btn-sm">Gallery</a>
            </div>
        </div>
    </nav>

    <div class="container py-4">
        <!-- Main Status Card -->
        <div class="card mb-4">
            <div class="card-body text-center py-4">
                <div class="status-badge {{ 'status-danger' if 'DANGER' in data.status else 'status-safe' }}">
                    {{ data.status }}
                </div>
                <div class="mt-3 text-muted small">
                    Device: {{ data.device_id }} | Last Update: {{ data.timestamp }}
                </div>
            </div>
        </div>
        
        <!-- Metric Cards Row -->
        <div class="row g-4 mb-4">
            <!-- Temperature -->
            <div class="col-md-4">
                <div class="card card-metric h-100">
                    <div class="metric-icon">Temperature</div>
                    <div class="metric-value">{{ data.temp }}°C</div>
                    <div class="metric-label">Room Temperature</div>
                </div>
            </div>
            
            <!-- Humidity -->
            <div class="col-md-4">
                <div class="card card-metric h-100">
                    <div class="metric-icon">Humidity</div>
                    <div class="metric-value">{{ data.hum }}%</div>
                    <div class="metric-label">Relative Humidity</div>
                </div>
            </div>
            
            <!-- Photo Statistics -->
            <div class="col-md-4">
                <div class="card card-metric h-100">
                    <div class="metric-icon">Captures</div>
                    <div class="metric-value">{{ stats.photos_today }} / {{ stats.total_photos }}</div>
                    <div class="metric-label">Today / Total</div>
                </div>
            </div>
        </div>
        
        <div class="row g-4">
            <!-- Latest Photo -->
            <div class="col-lg-5">
                <div class="card h-100">
                    <div class="card-body">
                        <div class="section-title">Latest Evidence Photo</div>
                        {% if latest_photo %}
                        <div class="photo-container">
                            <img src="/photos/{{ latest_photo.filename }}" alt="Latest capture">
                        </div>
                        <div class="mt-2 text-muted small">
                            {{ latest_photo.filename }}<br>
                            {{ latest_photo.timestamp }}
                        </div>
                        {% else %}
                        <div class="photo-container">
                            <div class="photo-placeholder">
                                No photos captured yet
                            </div>
                        </div>
                        {% endif %}
                    </div>
                </div>
            </div>
            
            <!-- Activity Log -->
            <div class="col-lg-7">
                <div class="card h-100">
                    <div class="card-body">
                        <div class="section-title">Recent Activity</div>
                        {% if logs %}
                        <div class="table-responsive">
                            <table class="table">
                                <thead>
                                    <tr>
                                        <th>Time</th>
                                        <th>Status</th>
                                        <th>Temp</th>
                                        <th>Humidity</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {% for log in logs %}
                                    <tr>
                                        <td>{{ log.timestamp }}</td>
                                        <td>
                                            <span class="badge-status {{ 'badge-danger' if 'DANGER' in log.status else 'badge-safe' }}">
                                                {{ 'DANGER' if 'DANGER' in log.status else 'SAFE' }}
                                            </span>
                                        </td>
                                        <td>{{ log.temp }}°C</td>
                                        <td>{{ log.hum }}%</td>
                                    </tr>
                                    {% endfor %}
                                </tbody>
                            </table>
                        </div>
                        {% else %}
                        <div class="text-center text-muted py-5">
                            No activity data available
                        </div>
                        {% endif %}
                    </div>
                </div>
            </div>
        </div>
        
        <!-- Footer -->
        <div class="text-center mt-4 footer-text">
            Smart Security System | Auto-refresh: 2 seconds
        </div>
    </div>
    
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>
"""


# Gallery Template
HTML_GALLERY = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Photo Gallery - Smart Security</title>
    
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
    
    <style>
        :root {
            --bg-primary: #0f172a;
            --bg-secondary: #1e293b;
            --text-primary: #f8fafc;
            --text-muted: #94a3b8;
        }
        
        body {
            background: var(--bg-primary);
            color: var(--text-primary);
            min-height: 100vh;
            font-family: 'Segoe UI', system-ui, sans-serif;
        }
        
        .navbar {
            background: var(--bg-secondary) !important;
            border-bottom: 1px solid rgba(255,255,255,0.1);
        }
        
        .card {
            background: var(--bg-secondary);
            border: 1px solid rgba(255,255,255,0.1);
            border-radius: 8px;
            overflow: hidden;
            transition: transform 0.2s, box-shadow 0.2s;
        }
        
        .card:hover {
            transform: translateY(-4px);
            box-shadow: 0 8px 25px rgba(0,0,0,0.3);
        }
        
        .card img {
            height: 160px;
            object-fit: cover;
        }
        
        .card-body {
            padding: 0.75rem;
        }
        
        .card-text {
            font-size: 0.75rem;
            color: var(--text-muted);
        }
        
        .form-control {
            background: var(--bg-secondary);
            border: 1px solid rgba(255,255,255,0.15);
            color: var(--text-primary);
            border-radius: 6px;
        }
        
        .form-control:focus {
            background: var(--bg-secondary);
            border-color: #3b82f6;
            color: var(--text-primary);
            box-shadow: 0 0 0 2px rgba(59,130,246,0.25);
        }
        
        .btn-primary {
            background: #3b82f6;
            border-color: #3b82f6;
        }
        
        .empty-state {
            text-align: center;
            padding: 4rem 2rem;
            color: var(--text-muted);
        }
    </style>
</head>
<body>
    <nav class="navbar navbar-dark py-3">
        <div class="container">
            <span class="navbar-brand fw-bold mb-0">Smart Security Dashboard</span>
            <div>
                <a href="/" class="btn btn-outline-light btn-sm me-2">Dashboard</a>
                <a href="/gallery" class="btn btn-light btn-sm">Gallery</a>
            </div>
        </div>
    </nav>
    
    <div class="container py-4">
        <h4 class="mb-4">Photo Gallery</h4>
        
        <!-- Filters -->
        <form method="get" class="row g-2 mb-4">
            <div class="col-auto">
                <input type="date" name="date" class="form-control" value="{{ date_filter }}">
            </div>
            <div class="col-auto">
                <input type="text" name="q" class="form-control" placeholder="Search filename..." value="{{ search_query }}">
            </div>
            <div class="col-auto">
                <button type="submit" class="btn btn-primary">Filter</button>
            </div>
            {% if date_filter or search_query %}
            <div class="col-auto">
                <a href="/gallery" class="btn btn-outline-secondary">Reset</a>
            </div>
            {% endif %}
        </form>
        
        <!-- Photo Grid -->
        {% if photos %}
        <div class="row g-3">
            {% for photo in photos %}
            <div class="col-6 col-md-4 col-lg-3">
                <a href="/photo/{{ photo.filename }}" class="card text-decoration-none">
                    <img src="/photos/{{ photo.filename }}" alt="{{ photo.filename }}">
                    <div class="card-body">
                        <div class="text-truncate text-light small">{{ photo.filename }}</div>
                        <div class="card-text">{{ photo.timestamp }}</div>
                    </div>
                </a>
            </div>
            {% endfor %}
        </div>
        
        <!-- Pagination -->
        <div class="d-flex gap-2 mt-4">
            {% if page > 1 %}
            <a href="/gallery?date={{ date_filter }}&q={{ search_query }}&page={{ page - 1 }}" class="btn btn-outline-light">Previous</a>
            {% endif %}
            {% if total > page * page_size %}
            <a href="/gallery?date={{ date_filter }}&q={{ search_query }}&page={{ page + 1 }}" class="btn btn-outline-light">Next</a>
            {% endif %}
        </div>
        {% else %}
        <div class="empty-state">
            <p class="fs-5">No photos found</p>
            <p class="small">Photos will appear here when motion is detected</p>
        </div>
        {% endif %}
    </div>
    
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>
"""


# Photo Detail Template
HTML_PHOTO_DETAIL = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ filename }} - Smart Security</title>
    
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
    
    <style>
        :root {
            --bg-primary: #0f172a;
            --bg-secondary: #1e293b;
            --text-primary: #f8fafc;
            --text-muted: #94a3b8;
        }
        
        body {
            background: var(--bg-primary);
            color: var(--text-primary);
            min-height: 100vh;
            font-family: 'Segoe UI', system-ui, sans-serif;
        }
        
        .navbar {
            background: var(--bg-secondary) !important;
            border-bottom: 1px solid rgba(255,255,255,0.1);
        }
        
        .photo-viewer {
            background: #000;
            border-radius: 8px;
            overflow: hidden;
        }
        
        .photo-viewer img {
            width: 100%;
            max-height: 70vh;
            object-fit: contain;
        }
        
        .info-panel {
            background: var(--bg-secondary);
            border-radius: 8px;
            padding: 1.5rem;
        }
        
        .info-table td {
            padding: 0.5rem 0;
        }
        
        .info-table td:first-child {
            color: var(--text-muted);
            width: 100px;
        }
    </style>
</head>
<body>
    <nav class="navbar navbar-dark py-3">
        <div class="container">
            <span class="navbar-brand fw-bold mb-0">Smart Security Dashboard</span>
            <a href="/gallery" class="btn btn-outline-light btn-sm">Back to Gallery</a>
        </div>
    </nav>
    
    <div class="container py-4">
        <div class="row g-4">
            <div class="col-lg-8">
                <div class="photo-viewer">
                    <img src="/photos/{{ filename }}" alt="{{ filename }}">
                </div>
            </div>
            <div class="col-lg-4">
                <div class="info-panel">
                    <h5 class="mb-3">Photo Details</h5>
                    <table class="info-table w-100 mb-4">
                        <tr>
                            <td>Filename</td>
                            <td>{{ filename }}</td>
                        </tr>
                        <tr>
                            <td>Size</td>
                            <td>{{ meta.size | filesizeformat }}</td>
                        </tr>
                        <tr>
                            <td>Captured</td>
                            <td>{{ meta.timestamp }}</td>
                        </tr>
                    </table>
                    <a href="/download/{{ filename }}" class="btn btn-primary w-100">
                        Download Photo
                    </a>
                </div>
            </div>
        </div>
    </div>
    
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>
"""


# ========================================
# SECTION 8: FLASK ROUTES
# ========================================

@app.route('/')
def dashboard():
    """Main dashboard route."""
    return render_template_string(
        HTML_DASHBOARD,
        data=sensor_data,
        logs=activity_log,
        stats=get_photo_statistics(),
        latest_photo=get_latest_photo(),
        mqtt_connected=mqtt_connected
    )


@app.route('/gallery')
def gallery():
    """Photo gallery route."""
    date_filter = request.args.get('date', '')
    search_query = request.args.get('q', '')
    
    try:
        page = int(request.args.get('page', 1))
    except ValueError:
        page = 1
    
    photos, total = get_photo_list(
        date_filter=date_filter or None,
        search_query=search_query or None,
        page=page
    )
    
    return render_template_string(
        HTML_GALLERY,
        photos=photos,
        date_filter=date_filter,
        search_query=search_query,
        page=page,
        total=total,
        page_size=PHOTOS_PER_PAGE
    )


@app.route('/photo/<path:filename>')
def photo_detail(filename):
    """Photo detail view route."""
    filepath = os.path.join(PHOTO_DIR, filename)
    
    if not os.path.isfile(filepath):
        return redirect(url_for('gallery'))
    
    stat = os.stat(filepath)
    timestamp = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    
    meta = {
        "size": stat.st_size,
        "timestamp": timestamp
    }
    
    return render_template_string(HTML_PHOTO_DETAIL, filename=filename, meta=meta)


@app.route('/photos/<path:filename>')
def serve_photo(filename):
    """Static photo serving route."""
    return send_from_directory(PHOTO_DIR, filename)


@app.route('/download/<path:filename>')
def download_photo(filename):
    """Photo download route."""
    return send_from_directory(PHOTO_DIR, filename, as_attachment=True)


@app.route('/api/photos', methods=['POST'])
def upload_photo():
    """
    API endpoint for photo upload from sensor.
    Accepts multipart/form-data with 'file' field.
    """
    file = request.files.get('file')
    
    if not file:
        return {"ok": False, "error": "No file provided"}, 400
    
    filename = file.filename
    if not filename:
        filename = f"motion_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
    
    filepath = os.path.join(PHOTO_DIR, filename)
    file.save(filepath)
    
    logger.info(f"Photo received: {filename}")
    
    return {"ok": True, "filename": filename}


# ========================================
# SECTION 9: APPLICATION ENTRY POINT
# ========================================

if __name__ == '__main__':
    logger.info("=" * 50)
    logger.info("SMART SECURITY DASHBOARD - STARTING")
    logger.info("=" * 50)
    logger.info(f"Dashboard URL: http://localhost:5000")
    logger.info("=" * 50)
    
    app.run(host='0.0.0.0', port=5000, debug=False)
