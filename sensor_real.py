"""
===================================================================
SMART SECURITY SYSTEM - SENSOR CLIENT
===================================================================
File        : sensor_real.py
Description : Client program for reading sensors and sending data to server.
Hardware    : Raspberry Pi 4
Sensors     : DHT22 (Temperature/Humidity), PIR (Motion Detection)
Outputs     : Buzzer, LED, Camera
Author      : Gavri
===================================================================
"""

# ========================================
# SECTION 1: LIBRARY IMPORTS
# ========================================
import time
import json
import threading
import os
import logging

# Raspberry Pi GPIO Libraries
import board
import adafruit_dht
import RPi.GPIO as GPIO

# Communication Libraries
import paho.mqtt.client as mqtt
import requests

# Camera Library (with fallback handling)
try:
    from picamera2 import Picamera2
    CAMERA_AVAILABLE = True
except ImportError:
    CAMERA_AVAILABLE = False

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
# SECTION 3: HARDWARE & MQTT CONFIGURATION
# ========================================

# --- GPIO Pin Configuration (BCM Mode) ---
PIN_DHT = board.D27        # DHT22 sensor on GPIO 27
PIN_PIR = 13               # PIR motion sensor on GPIO 13
PIN_BUZZER = 14            # Buzzer output on GPIO 14
PIN_LED = 17               # LED indicator on GPIO 17

# --- MQTT Configuration ---
MQTT_BROKER = "localhost"
MQTT_PORT = 1883
TOPIC_DATA = "gavri/project/alarm/data"
TOPIC_ALERT = "gavri/project/alarm/alert"
DEVICE_ID = "RASPI_SECURITY_01"

# --- Photo Upload Configuration ---
UPLOAD_URL = "http://localhost:5000/api/photos"

# --- Timing Configuration (in seconds) ---
WARMUP_DURATION = 5.0      # PIR sensor warmup time at startup
MQTT_SEND_INTERVAL = 2.0   # Interval between MQTT data transmissions
PHOTO_MIN_INTERVAL = 5.0   # Minimum interval between photo captures
MOTION_HYSTERESIS = 2.0    # Delay before status returns to SAFE
BUZZER_ENABLED = True      # Enable buzzer on motion detection


# ========================================
# SECTION 4: HARDWARE INITIALIZATION
# ========================================

def initialize_gpio():
    """Initialize GPIO pins for PIR sensor, buzzer, and LED."""
    logger.info("Initializing GPIO pins...")
    GPIO.setmode(GPIO.BCM)
    GPIO.setwarnings(False)
    GPIO.setup(PIN_PIR, GPIO.IN, pull_up_down=GPIO.PUD_DOWN)
    GPIO.setup(PIN_BUZZER, GPIO.OUT)
    GPIO.setup(PIN_LED, GPIO.OUT)
    GPIO.output(PIN_BUZZER, GPIO.LOW)
    GPIO.output(PIN_LED, GPIO.LOW)
    logger.info("GPIO initialization complete")


def initialize_dht_sensor():
    """Initialize DHT22 temperature and humidity sensor."""
    logger.info("Initializing DHT22 sensor...")
    try:
        sensor = adafruit_dht.DHT22(PIN_DHT, use_pulseio=False)
        logger.info("DHT22 sensor initialized successfully")
        return sensor
    except Exception as e:
        logger.error(f"Failed to initialize DHT22: {e}")
        return None


def initialize_camera():
    """
    Initialize camera with global singleton pattern.
    Camera is started once to prevent 'resource busy' errors.
    """
    if not CAMERA_AVAILABLE:
        logger.warning("Picamera2 library not available")
        return None
    
    logger.info("Initializing camera...")
    try:
        camera = Picamera2()
        config = camera.create_preview_configuration(
            main={'size': (1280, 720)}
        )
        camera.configure(config)
        camera.start()
        logger.info("Camera initialized and ready")
        return camera
    except Exception as e:
        logger.error(f"Failed to initialize camera: {e}")
        return None


def initialize_mqtt_client():
    """Initialize and connect MQTT client to broker."""
    logger.info(f"Connecting to MQTT broker at {MQTT_BROKER}:{MQTT_PORT}...")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, f"Sensor_{DEVICE_ID}")
    
    try:
        client.connect(MQTT_BROKER, MQTT_PORT)
        client.loop_start()
        logger.info("MQTT connection established")
        return client
    except Exception as e:
        logger.error(f"Failed to connect to MQTT broker: {e}")
        logger.warning("Ensure app_mqtt.py server is running")
        return client


# ========================================
# SECTION 5: GLOBAL STATE VARIABLES
# ========================================

# Temperature sensor data (accessed by worker thread)
current_temperature = 0.0
current_humidity = 0.0
last_dht_reading_time = 0.0
dht_sensor_active = False

# Control timestamps
last_mqtt_send_time = 0.0
last_photo_capture_time = 0.0

# Hardware instances (initialized at startup)
dht_sensor = None
camera = None
mqtt_client = None


# ========================================
# SECTION 6: CORE FUNCTIONS
# ========================================

def dht_reader_thread():
    """
    Background thread for continuous DHT22 sensor reading.
    
    Runs in separate thread to prevent blocking motion detection.
    DHT22 requires ~2 seconds between readings.
    """
    global current_temperature, current_humidity, last_dht_reading_time
    global dht_sensor_active, dht_sensor
    
    while True:
        try:
            # Attempt to recreate sensor if not available
            if dht_sensor is None:
                dht_sensor = adafruit_dht.DHT22(PIN_DHT, use_pulseio=False)
            
            # Read sensor values
            temperature = dht_sensor.temperature
            humidity = dht_sensor.humidity
            
            # Store valid readings
            if temperature is not None and humidity is not None:
                current_temperature = float(temperature)
                current_humidity = float(humidity)
                last_dht_reading_time = time.time()
                dht_sensor_active = True
            
            time.sleep(2)
            
        except RuntimeError:
            # Normal DHT read failure (occasional checksum errors)
            time.sleep(1)
        except Exception:
            # Serious error - reset sensor
            dht_sensor = None
            dht_sensor_active = False
            time.sleep(2)


def capture_photo():
    """
    Capture a photo using the pre-initialized camera.
    
    Returns:
        tuple: (file_path, filename) on success, (None, None) on failure
    """
    if camera is None:
        logger.warning("Camera not available for capture")
        return None, None
    
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    filename = f"motion_{timestamp}.jpg"
    filepath = f"/tmp/{filename}"
    
    try:
        camera.capture_file(filepath)
        logger.info(f"Photo captured: {filename}")
        return filepath, filename
    except Exception as e:
        logger.error(f"Photo capture failed: {e}")
        return None, None


def upload_photo(filepath, filename):
    """
    Upload captured photo to Flask server via HTTP POST.
    
    Args:
        filepath: Full path to photo file
        filename: Photo filename
        
    Returns:
        bool: True on successful upload, False otherwise
    """
    try:
        with open(filepath, 'rb') as file:
            files = {'file': (filename, file, 'image/jpeg')}
            response = requests.post(UPLOAD_URL, files=files, timeout=5)
            
            if response.status_code == 200:
                logger.info(f"Photo uploaded successfully: {filename}")
                return True
            else:
                logger.error(f"Upload failed with HTTP {response.status_code}")
                return False
                
    except requests.exceptions.Timeout:
        logger.error("Upload timeout - server not responding")
        return False
    except Exception as e:
        logger.error(f"Upload error: {e}")
        return False


def publish_sensor_data(alarm_status, is_new_motion=False):
    """
    Publish sensor data to MQTT broker in JSON format.
    
    Args:
        alarm_status: Current status string ("SAFE" or "DANGER - MOTION DETECTED")
        is_new_motion: True if this is a new motion detection event
    """
    # Check if DHT sensor data is recent (within 30 seconds)
    dht_ok = (time.time() - last_dht_reading_time) < 30
    
    # Construct data payload
    payload = {
        "timestamp": time.strftime("%H:%M:%S"),
        "device_id": DEVICE_ID,
        "status": alarm_status,
        "temp": round(current_temperature, 1),
        "hum": round(current_humidity, 1),
        "dht_ok": dht_ok
    }
    
    # Publish to data topic
    mqtt_client.publish(TOPIC_DATA, json.dumps(payload))
    
    # Send alert for new motion events
    if is_new_motion:
        alert_payload = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "device_id": DEVICE_ID,
            "type": "MOTION_DETECTED",
            "message": "Motion detected by PIR sensor"
        }
        mqtt_client.publish(TOPIC_ALERT, json.dumps(alert_payload))
        logger.info("Motion alert published to MQTT")


def handle_motion_detected():
    """
    Handle motion detection event:
    1. Capture evidence photo
    2. Upload to server
    3. Publish MQTT alert
    """
    global last_photo_capture_time
    
    current_time = time.time()
    
    # Enforce minimum interval between captures
    if (current_time - last_photo_capture_time) < PHOTO_MIN_INTERVAL:
        return
    
    logger.info("MOTION DETECTED - Processing...")
    
    # Capture photo evidence
    filepath, filename = capture_photo()
    
    if filepath and filename:
        # Upload to server
        success = upload_photo(filepath, filename)
        
        if success:
            last_photo_capture_time = current_time
            
            # Clean up temporary file
            try:
                os.remove(filepath)
            except OSError:
                pass
    
    # Publish alert via MQTT
    publish_sensor_data("DANGER - MOTION DETECTED", is_new_motion=True)


def cleanup_resources():
    """
    Clean up all hardware resources on program exit.
    Called on Ctrl+C or program termination.
    """
    logger.info("Shutting down - cleaning up resources...")
    
    # Turn off outputs
    GPIO.output(PIN_BUZZER, GPIO.LOW)
    GPIO.output(PIN_LED, GPIO.LOW)
    GPIO.cleanup()
    logger.info("  - GPIO released")
    
    # Stop camera
    if camera:
        camera.stop()
        logger.info("  - Camera stopped")
    
    # Stop DHT sensor
    if dht_sensor:
        dht_sensor.exit()
        logger.info("  - DHT sensor released")
    
    # Disconnect MQTT
    if mqtt_client:
        mqtt_client.loop_stop()
        mqtt_client.disconnect()
        logger.info("  - MQTT disconnected")
    
    logger.info("Shutdown complete")


# ========================================
# SECTION 7: MAIN PROGRAM LOOP
# ========================================

def main():
    """Main program entry point."""
    global dht_sensor, camera, mqtt_client, last_mqtt_send_time
    
    logger.info("=" * 50)
    logger.info("SMART SECURITY SYSTEM - STARTING")
    logger.info("=" * 50)
    
    # Initialize hardware
    initialize_gpio()
    dht_sensor = initialize_dht_sensor()
    camera = initialize_camera()
    mqtt_client = initialize_mqtt_client()
    
    # Start temperature reading thread
    temp_thread = threading.Thread(target=dht_reader_thread, daemon=True)
    temp_thread.start()
    logger.info("Temperature monitoring thread started")
    
    # Motion detection state variables
    motion_detected = False
    pir_high_start_time = None
    last_motion_time = 0.0
    program_start_time = time.time()
    
    logger.info(f"PIR sensor warmup: {WARMUP_DURATION} seconds")
    logger.info("=" * 50)
    logger.info("System ready - monitoring for motion")
    logger.info("")
    
    try:
        while True:
            current_time = time.time()
            
            # Read PIR sensor state
            pir_signal = GPIO.input(PIN_PIR)
            
            # --- Motion Detection Logic ---
            
            if pir_signal == 1:  # PIR triggered
                last_motion_time = current_time
                
                # Record start of HIGH signal
                if pir_high_start_time is None:
                    pir_high_start_time = current_time
                
                # Check conditions for confirmed motion
                warmup_complete = (current_time - program_start_time) >= WARMUP_DURATION
                signal_stable = (current_time - pir_high_start_time) >= 0.2
                
                if not motion_detected and warmup_complete and signal_stable:
                    motion_detected = True
                    handle_motion_detected()
                    
            else:  # No PIR signal
                pir_high_start_time = None
                
                # Return to SAFE status after hysteresis period
                if motion_detected:
                    if (current_time - last_motion_time) >= MOTION_HYSTERESIS:
                        motion_detected = False
                        logger.info("Status returned to SAFE")
            
            # --- Update Outputs (LED & Buzzer) ---
            
            GPIO.output(PIN_LED, GPIO.HIGH if motion_detected else GPIO.LOW)
            
            if BUZZER_ENABLED:
                GPIO.output(PIN_BUZZER, GPIO.HIGH if motion_detected else GPIO.LOW)
            
            # --- Periodic MQTT Data Transmission ---
            
            if (current_time - last_mqtt_send_time) > MQTT_SEND_INTERVAL:
                status = "DANGER - MOTION DETECTED" if motion_detected else "SAFE"
                publish_sensor_data(status)
                last_mqtt_send_time = current_time
            
            # Loop delay (50ms for responsive detection)
            time.sleep(0.05)
            
    except KeyboardInterrupt:
        cleanup_resources()


if __name__ == "__main__":
    main()