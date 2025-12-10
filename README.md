# Smart Alarm IoT (Raspberry Pi)

A simple, professional dashboard and sensor runtime for a motion-triggered alarm on Raspberry Pi. It reads PIR motion and DHT temperature/humidity, drives LED/Buzzer, captures a photo on motion, and serves a clean web UI to view live status, logs, and a photo gallery.

## Features
- Real-time motion status with debouncing/hysteresis
- DHT11/DHT22 reading in a non-blocking background thread
- LED/Buzzer control on motion
- Photo capture (Picamera2 preferred, fallback Picamera/OpenCV) and upload via HTTP
- Minimal, professional dashboard and gallery

## Hardware (default)
- PIR: BCM `13`
- Buzzer: BCM `14`
- LED: BCM `17`
- DHT: BCM `4` (set type to DHT11 or DHT22 in code)

Important for DHT: use 3.3V and a 10k pull-up resistor between DATA and 3.3V if your module doesn’t include one.

## Quick Start
### Raspberry Pi
```bash
git clone <YOUR_REPO_URL> smart_alarm_project
cd smart_alarm_project
bash setup.sh
python3 app_mqtt.py   # start dashboard (http://<pi-ip>:5000/)
python3 sensor_real.py  # start sensors & motion capture
```

### Dashboard
- Dashboard: `http://<pi-ip>:5000/`
- Gallery: `http://<pi-ip>:5000/gallery`
- Upload API (used by sensor runtime): `POST /api/photos` (multipart file)

## Deploy from PC (optional)
Windows PowerShell:
```powershell
./deploy.ps1 -User pi -Host <pi-ip> -Dest /home/pi/smart_alarm_project
```

Linux/macOS:
```bash
HOST=<pi-ip> USER=pi DEST=/home/pi/smart_alarm_project ./deploy.sh
```

## Development
This project is intentionally simple — no external env files required. Pins and parameters are defined in `sensor_real.py`.

## License
MIT
