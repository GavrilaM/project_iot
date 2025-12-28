# Laporan Singkat Smart Alarm IoT

## Ringkasan Proyek
- Sistem alarm Raspberry Pi: deteksi gerakan (PIR), baca suhu/kelembapan (DHT), nyalakan LED/Buzzer, ambil foto saat motion, dan tampilkan di website profesional yang sederhana.

## Arsitektur
- Runtime sensor: `sensor_real.py` (loop PIR + thread DHT + capture foto + MQTT)
- Dashboard web: `app_mqtt.py` (status realtime via MQTT, log, galeri foto, detail & unduh)

## Potongan Kode & Penjelasan

1) Logika motion stabil + kontrol output

```python
signal = GPIO.input(PIR_PIN)
if signal == 1:
    last_high_at = now
    if pir_high_since is None:
        pir_high_since = now
    if not motion and (now - start_time) >= WARMUP_SECONDS and (now - pir_high_since) >= MOTION_ON_MIN_HOLD:
        motion = True
        print("🚨 Gerakan terdeteksi")
        if (now - LAST_CAPTURE_AT) >= MIN_CAPTURE_INTERVAL:
            p, n = _capture_photo()
            if p and n:
                ok = _upload_photo(p, n)
                print("📸 Foto diunggah:" if ok else "⚠️ Gagal unggah foto")
                LAST_CAPTURE_AT = now
else:
    pir_high_since = None
    if motion and (now - last_high_at) >= MOTION_OFF_HYSTERESIS:
        motion = False
        print("✅ Tidak ada gerakan")

GPIO.output(LED_PIN, GPIO.HIGH if motion else GPIO.LOW)
GPIO.output(BUZZER_PIN, GPIO.HIGH if (motion and BUZZER_ON_DURING_MOTION) else GPIO.LOW)
```

Penjelasan: debounce (`MOTION_ON_MIN_HOLD`), histeresis off (`MOTION_OFF_HYSTERESIS`), dan warm‑up awal mencegah false trigger; LED/Buzzer dikontrol setiap iterasi untuk stabilitas; foto diambil dan diunggah saat state berubah ke motion dengan interval minimum.

2) Thread DHT non‑blocking + re‑init otomatis

```python
def dht_worker():
    global dht_device, last_temp, last_hum, last_dht_at, dht_fail_count
    while True:
        try:
            if dht_device is None:
                try:
                    dht_device = _create_dht()
                except Exception:
                    time.sleep(2); continue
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
                print("⚠️ DHT belum ada bacaan (cek wiring)")
            time.sleep(1)
        except Exception:
            try: dht_device.exit()
            except Exception: pass
            dht_device = None
            time.sleep(2)
```

Penjelasan: pembacaan DHT berjalan di thread terpisah agar loop motion tetap responsif; jika gagal, lakukan re‑init; hitung kegagalan untuk log diagnosa.

3) Capture foto (Picamera2/legacy/OpenCV) dan upload ke server

```python
def _capture_photo():
    ts = time.strftime("%Y%m%d_%H%M%S")
    filename = f"photo_{ts}.jpg"
    path = f"/tmp/{filename}"
    try:
        if _HAS_PICAMERA2:
            cam = Picamera2()
            cam.configure(cam.create_preview_configuration(main={'size': (1280, 720)}))
            cam.start(); time.sleep(0.4)
            cam.capture_file(path); cam.stop(); return path, filename
        elif _HAS_PICAMERA:
            cam = picamera.PiCamera(); cam.resolution = (1280, 720)
            cam.start_preview(); time.sleep(0.4)
            cam.capture(path); cam.close(); return path, filename
        elif _HAS_OPENCV:
            cap = cv2.VideoCapture(0); ok, frame = cap.read(); cap.release()
            if ok: cv2.imwrite(path, frame); return path, filename
    except Exception: pass
    return None, None

def _upload_photo(path, name):
    with open(path, 'rb') as f:
        files = {'file': (name, f, 'image/jpeg')}
        r = requests.post(UPLOAD_URL, files=files, timeout=5)
        return r.status_code == 200
```

Penjelasan: foto disimpan sementara, lalu diunggah ke endpoint dashboard; mendukung Picamera2 sebagai prioritas, dengan fallback legacy/OpenCV.

4) Update status realtime & logging di web

```python
def on_message(client, userdata, msg):
    global current_data, log_history
    try:
        payload = json.loads(msg.payload.decode())
        current_data = payload
        log_history.insert(0, payload)
        if len(log_history) > 10: log_history.pop()
        print(f"📥 Data: {payload['status']}")
    except: pass
```

Penjelasan: dashboard menerima payload MQTT, memperbarui status, dan menyimpan log 10 terakhir untuk ditampilkan.

5) Galeri foto & API upload

```python
@app.route('/api/photos', methods=['POST'])
def upload_photo():
    f = request.files.get('file')
    if not f: return {"ok": False, "error": "no_file"}, 400
    name = f.filename or f"photo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
    p = os.path.join(PHOTO_DIR, name)
    f.save(p)
    return {"ok": True, "filename": name}
```

Penjelasan: server menerima file multipart, menyimpan ke folder `photos`, dan otomatis muncul di galeri.

## Progress
- Motion stabil: debounce, histeresis, warm‑up; LED/Buzzer konsisten.
- DHT: thread non‑blocking, re‑init otomatis, indikator `dht_ok` di payload.
- Kamera: foto diambil saat motion dan langsung masuk galeri.
- Web: dashboard profesional sederhana, galeri dengan filter/cari/pagination, detail & unduh.
- Deploy: skrip `deploy.ps1`/`deploy.sh` untuk transfer dan setup cepat.

## Jalankan
- Dashboard: `python3 app_mqtt.py` → `http://<ip-pi>:5000/`
- Sensor: `python3 sensor_real.py`
- Uji DHT: `python3 dht_test.py`
