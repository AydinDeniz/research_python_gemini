import paho.mqtt.client as mqtt
import time
import random
import json
from datetime import datetime

# --- MQTT Broker Settings ---
MQTT_BROKER = "localhost"  # Or the IP address of your MQTT broker
MQTT_PORT = 1883
MQTT_TOPIC_BASE = "iot/sensor" # Base topic for all sensors

# --- Device Settings ---
DEVICE_ID = "iot_device_001"
PUBLISH_INTERVAL_SECONDS = 3 # How often to send data

# --- Sensor Simulation Parameters ---
TEMP_MIN, TEMP_MAX = 20.0, 30.0 # Celsius
HUM_MIN, HUM_MAX = 40.0, 70.0  # Percentage
LAT_MIN, LAT_MAX = 34.0, 34.5  # Latitude range (e.g., near Los Angeles)
LON_MIN, LON_MAX = -118.0, -118.5 # Longitude range

def generate_sensor_data():
    """Generates simulated sensor readings."""
    temperature = round(random.uniform(TEMP_MIN, TEMP_MAX), 2)
    humidity = round(random.uniform(HUM_MIN, HUM_MAX), 2)
    
    # Simulate slight GPS movement
    latitude = round(random.uniform(LAT_MIN, LAT_MAX), 5)
    longitude = round(random.uniform(LON_MIN, LON_MAX), 5)
    
    timestamp = datetime.now().isoformat()

    return {
        "device_id": DEVICE_ID,
        "timestamp": timestamp,
        "temperature": temperature,
        "humidity": humidity,
        "gps": {"latitude": latitude, "longitude": longitude}
    }

def on_connect(client, userdata, flags, rc):
    """Callback function for when the client connects to the MQTT broker."""
    if rc == 0:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Publisher connected to MQTT Broker!")
    else:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Failed to connect, return code {rc}\n")

def run_publisher():
    """Sets up the MQTT client and publishes sensor data."""
    client = mqtt.Client(client_id=DEVICE_ID)
    client.on_connect = on_connect

    try:
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
    except ConnectionRefusedError:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Connection refused. Is the MQTT broker running at {MQTT_BROROKER}:{MQTT_PORT}?")
        return
    except Exception as e:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] An error occurred during connection: {e}")
        return

    client.loop_start() # Start a non-blocking loop for network traffic

    print(f"[{datetime.now().strftime('%H:%M:%S')}] Starting IoT device simulation ({DEVICE_ID})...")
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Publishing data to topics like '{MQTT_TOPIC_BASE}/<sensor_type>' every {PUBLISH_INTERVAL_SECONDS} seconds.")

    try:
        while True:
            sensor_data = generate_sensor_data()
            
            # Publish each sensor reading to its specific topic
            # For simplicity, we'll send the entire data payload to a general topic as well
            # and let the subscriber parse it.
            topic = f"{MQTT_TOPIC_BASE}/{DEVICE_ID}/data"
            payload = json.dumps(sensor_data)
            
            client.publish(topic, payload, qos=1) # QoS 1 ensures message delivery at least once
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Published to '{topic}': {payload}")
            
            time.sleep(PUBLISH_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] IoT device simulation stopped by user.")
    finally:
        client.loop_stop()
        client.disconnect()
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Publisher disconnected.")

if __name__ == "__main__":
    run_publisher()
import paho.mqtt.client as mqtt
import json
from datetime import datetime

# --- MQTT Broker Settings ---
MQTT_BROKER = "localhost"  # Or the IP address of your MQTT broker
MQTT_PORT = 1883
MQTT_SUBSCRIBE_TOPIC = "iot/sensor/#" # Subscribe to all sensor data from any device

def on_connect(client, userdata, flags, rc):
    """Callback function for when the client connects to the MQTT broker."""
    if rc == 0:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Subscriber connected to MQTT Broker!")
        client.subscribe(MQTT_SUBSCRIBE_TOPIC)
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Subscribed to topic: '{MQTT_SUBSCRIBE_TOPIC}'")
    else:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Failed to connect, return code {rc}\n")

def on_message(client, userdata, msg):
    """Callback function for when a message is received from the MQTT broker."""
    try:
        payload = json.loads(msg.payload.decode())
        
        device_id = payload.get("device_id", "N/A")
        timestamp = payload.get("timestamp", "N/A")
        temperature = payload.get("temperature", "N/A")
        humidity = payload.get("humidity", "N/A")
        gps = payload.get("gps", {})
        latitude = gps.get("latitude", "N/A")
        longitude = gps.get("longitude", "N/A")

        print(f"\n--- New Sensor Reading ---")
        print(f"  Received Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"  Device ID:     {device_id}")
        print(f"  Timestamp:     {timestamp}")
        print(f"  Temperature:   {temperature}°C")
        print(f"  Humidity:      {humidity}%")
        print(f"  GPS:           Lat {latitude}, Lon {longitude}")
        print(f"--------------------------")

    except json.JSONDecodeError:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Received non-JSON message on topic '{msg.topic}': {msg.payload.decode()}")
    except Exception as e:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Error processing message: {e}")

def run_subscriber():
    """Sets up the MQTT client and listens for sensor data."""
    client = mqtt.Client(client_id="iot_monitor_001")
    client.on_connect = on_connect
    client.on_message = on_message

    try:
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
    except ConnectionRefusedError:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Connection refused. Is the MQTT broker running at {MQTT_BROKER}:{MQTT_PORT}?")
        return
    except Exception as e:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] An error occurred during connection: {e}")
        return

    print(f"[{datetime.now().strftime('%H:%M:%S')}] Starting IoT data subscriber. Waiting for messages...")

    try:
        client.loop_forever() # Blocks the program, continuously listening for messages
    except KeyboardInterrupt:
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Subscriber stopped by user.")
    finally:
        client.disconnect()
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Subscriber disconnected.")

if __name__ == "__main__":
    run_subscriber()