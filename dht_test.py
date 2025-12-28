import time
import board
import adafruit_dht

# Ubah ke pin yang Anda pakai: D4 = GPIO4 (fisik pin 7)
PIN = board.D4

# Ubah tipe sesuai sensor: DHT11 atau DHT22
SENSOR_TYPE = "DHT11"

def create_sensor():
    if SENSOR_TYPE.upper() == "DHT22":
        return adafruit_dht.DHT22(PIN, use_pulseio=False)
    return adafruit_dht.DHT11(PIN, use_pulseio=False)

def main():
    print(f"Mulai uji DHT di GPIO4 dengan tipe {SENSOR_TYPE}")
    dht = None
    try:
        dht = create_sensor()
    except Exception as e:
        print(f"Gagal inisialisasi DHT: {e}")
        return

    ok_count = 0
    fail_count = 0
    for i in range(20):
        try:
            t = dht.temperature
            h = dht.humidity
            if t is not None and h is not None:
                ok_count += 1
                print(f"[{i+1}] Suhu: {t:.1f}°C | Hum: {h:.1f}%")
            else:
                fail_count += 1
                print(f"[{i+1}] Bacaan kosong")
        except RuntimeError as e:
            fail_count += 1
            print(f"[{i+1}] RuntimeError: {e}")
        except Exception as e:
            fail_count += 1
            print(f"[{i+1}] Error: {e}")
        time.sleep(2)

    print(f"Selesai. OK: {ok_count}, Gagal: {fail_count}")

if __name__ == "__main__":
    main()
