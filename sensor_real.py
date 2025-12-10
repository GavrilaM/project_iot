import time
import json
import board
import adafruit_dht
import paho.mqtt.client as mqtt
import RPi.GPIO as GPIO
import threading
import requests

try:
    import picamera
    _HAS_PICAMERA = True
except Exception:
    _HAS_PICAMERA = False
try:
    from picamera2 import Picamera2
    _HAS_PICAMERA2 = True
except Exception:
    _HAS_PICAMERA2 = False
try:
    import cv2
    _HAS_OPENCV = True
except Exception:
    _HAS_OPENCV = False

PIR_PIN = 13
BUZZER_PIN = 14
LED_PIN = 17
DHT_PIN = board.D4

BROKER = "localhost"
TOPIC = "gavri/project/alarm/data"
DEVICE_ID = "RASPI_POS_SATPAM"
DHT_TYPE = "DHT11"
PORT = 1883

UPLOAD_URL = "http://localhost:5000/api/photos"

# --- SETUP HARDWARE ---
GPIO.setmode(GPIO.BCM)
GPIO.setup(PIR_PIN, GPIO.IN, pull_up_down=GPIO.PUD_DOWN)
GPIO.setup(BUZZER_PIN, GPIO.OUT)
GPIO.setup(LED_PIN, GPIO.OUT)
GPIO.output(BUZZER_PIN, GPIO.LOW)
GPIO.output(LED_PIN, GPIO.LOW)

def _create_dht():
    if DHT_TYPE == "DHT11":
        return adafruit_dht.DHT11(DHT_PIN, use_pulseio=False)
    else:
        return adafruit_dht.DHT22(DHT_PIN, use_pulseio=False)

try:
    dht_device = _create_dht()
except Exception as e:
    dht_device = None
    print(f"Warning Awal DHT: {e}")

print(f"Konfigurasi: PIR={PIR_PIN} LED={LED_PIN} BUZZER={BUZZER_PIN} DHT={DHT_TYPE}@GPIO4")

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, "Sensor_Final_Assembly")
try:
    client.connect(BROKER, PORT)
    print("Terhubung ke Broker MQTT Localhost")
except:
    print("Gagal konek MQTT (Cek apakah mosquitto jalan?)")

print("SISTEM MONITORING NONSTOP DIMULAI...")
print("-> Tekan Ctrl+C untuk berhenti")

last_mqtt_send = 0
last_temp = 0.0
last_hum = 0.0
last_dht_at = 0.0
dht_fail_count = 0

WARMUP_SECONDS = 30.0
MOTION_ON_MIN_HOLD = 0.2
MOTION_OFF_HYSTERESIS = 1.5
MQTT_INTERVAL = 2.0
LOOP_SLEEP = 0.05
BUZZER_ON_DURING_MOTION = True

LAST_CAPTURE_AT = 0.0
MIN_CAPTURE_INTERVAL = 5.0

def _capture_photo():
    ts = time.strftime("%Y%m%d_%H%M%S")
    filename = f"photo_{ts}.jpg"
    path = f"/tmp/{filename}"
    try:
        if _HAS_PICAMERA2:
            cam = Picamera2()
            cam.configure(cam.create_preview_configuration(main={'size': (1280, 720)}))
            cam.start()
            time.sleep(0.4)
            cam.capture_file(path)
            cam.stop()
            return path, filename
        elif _HAS_PICAMERA:
            cam = picamera.PiCamera()
            cam.resolution = (1280, 720)
            cam.start_preview()
            time.sleep(0.4)
            cam.capture(path)
            cam.close()
            return path, filename
        elif _HAS_OPENCV:
            cap = cv2.VideoCapture(0)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            ok, frame = cap.read()
            cap.release()
            if ok:
                cv2.imwrite(path, frame)
                return path, filename
    except Exception:
        pass
    return None, None

def _upload_photo(path, name):
    try:
        with open(path, 'rb') as f:
            files = {'file': (name, f, 'image/jpeg')}
            r = requests.post(UPLOAD_URL, files=files, timeout=5)
            return r.status_code == 200
    except Exception:
        return False

def dht_worker():
    global dht_device, last_temp, last_hum, last_dht_at, dht_fail_count
    while True:
        try:
            if dht_device is None:
                try:
                    dht_device = _create_dht()
                except Exception:
                    time.sleep(2)
                    continue
            t = dht_device.temperature
            h = dht_device.humidity
            if t is not None and h is not None:
                last_temp = float(t)
                last_hum = float(h)
                last_dht_at = time.time()
                dht_fail_count = 0
            time.sleep(2)
        except RuntimeError:
            dht_fail_count += 1
            if dht_fail_count % 10 == 0:
                print("⚠️ DHT belum ada bacaan (cek wiring dan resistor pull-up)")
            time.sleep(1)
        except Exception:
            try:
                dht_device.exit()
            except Exception:
                pass
            dht_device = None
            time.sleep(2)

threading.Thread(target=dht_worker, daemon=True).start()

try:
    motion = False
    pir_high_since = None
    last_high_at = 0.0
    start_time = time.time()
    while True:
        now = time.time()
        signal = GPIO.input(PIR_PIN)
        if signal == 1:
            last_high_at = now
            if pir_high_since is None:
                pir_high_since = now
            if not motion and (now - start_time) >= WARMUP_SECONDS and (now - pir_high_since) >= MOTION_ON_MIN_HOLD:
                motion = True
                print("Gerakan terdeteksi")
                if (now - LAST_CAPTURE_AT) >= MIN_CAPTURE_INTERVAL:
                    p, n = _capture_photo()
                    if p and n:
                        ok = _upload_photo(p, n)
                        if ok:
                            print(f"Foto diunggah: {n}")
                        else:
                            print("Gagal unggah foto (cek server dashboard)")
                        LAST_CAPTURE_AT = now
        else:
            pir_high_since = None
            if motion and (now - last_high_at) >= MOTION_OFF_HYSTERESIS:
                motion = False
                print("Tidak ada gerakan")

        status_alarm = "BAHAYA! ADA GERAKAN!" if motion else "AMAN"

        GPIO.output(LED_PIN, GPIO.HIGH if motion else GPIO.LOW)
        GPIO.output(BUZZER_PIN, GPIO.HIGH if (motion and BUZZER_ON_DURING_MOTION) else GPIO.LOW)

        if (now - last_mqtt_send) > MQTT_INTERVAL:
            payload = json.dumps({
                "timestamp": time.strftime("%H:%M:%S"),
                "device_id": DEVICE_ID,
                "status": status_alarm,
                "temp": round(last_temp, 1),
                "hum": round(last_hum, 1),
                "dht_ok": (time.time() - last_dht_at) < 30
            })
            client.publish(TOPIC, payload)
            last_mqtt_send = now

        time.sleep(LOOP_SLEEP)

except KeyboardInterrupt:
    print("\nProgram Berhenti. Membersihkan Pin GPIO...")
    GPIO.output(LED_PIN, GPIO.LOW)
    GPIO.output(BUZZER_PIN, GPIO.LOW)
    GPIO.cleanup()
    try:
        if dht_device is not None:
            dht_device.exit()
    except Exception:
        pass
