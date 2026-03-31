import asyncio
import json
import time
from aiomqtt import Client
from influxdb_client import InfluxDBClient, Point, WriteOptions
from influxdb_client.client.write_api import SYNCHRONOUS
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

# --- Configuration ---
MQTT_BROKER = "localhost"
SENSOR_TOPIC = "siemens/factory/sensor/+"
INFLUX_URL = "http://localhost:8086"
INFLUX_TOKEN = "your-token"
INFLUX_ORG = "siemens"
INFLUX_BUCKET = "telemetry"

app = FastAPI()

# InfluxDB Setup
influx_client = InfluxDBClient(url=INFLUX_URL, token=INFLUX_TOKEN, org=INFLUX_ORG)
write_api = influx_client.write_api(write_options=SYNCHRONOUS)

# WebSocket Manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)

manager = ConnectionManager()

# --- Real-time Processing Logic ---
ema_values = {}  # Store S_t-1 for each sensor
ALPHA = 0.3      # Smoothing factor

def process_and_store(sensor_id, raw_value):
    # 1. Calculate EMA (Smoothing)
    prev_ema = ema_values.get(sensor_id, raw_value)
    current_ema = (ALPHA * raw_value) + (1 - ALPHA) * prev_ema
    ema_values[sensor_id] = current_ema

    # 2. Store in InfluxDB
    point = Point("sensor_data") \
        .tag("sensor_id", sensor_id) \
        .field("raw_value", raw_value) \
        .field("ema_value", current_ema)
    
    write_api.write(bucket=INFLUX_BUCKET, record=point)
    return current_ema

# --- Background MQTT Task ---
async def mqtt_listener():
    async with Client(MQTT_BROKER) as client:
        await client.subscribe(SENSOR_TOPIC)
        print(f"📡 Listening for MQTT on {SENSOR_TOPIC}...")
        async for message in client.messages:
            sensor_id = message.topic.value.split("/")[-1]
            try:
                payload = json.loads(message.payload.decode())
                raw_val = float(payload.get("value", 0))
                
                # Process data
                smoothed_val = process_and_store(sensor_id, raw_val)
                
                # Broadcast to Dashboard
                data_packet = json.dumps({
                    "sensor": sensor_id,
                    "raw": raw_val,
                    "ema": round(smoothed_val, 2),
                    "time": time.strftime("%H:%M:%S")
                })
                await manager.broadcast(data_packet)
                
            except Exception as e:
                print(f"❌ Error: {e}")

@app.on_event("startup")
async def startup_event():
    asyncio.create_task(mqtt_listener())

@app.websocket("/ws/live")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text() # Keep connection alive
    except WebSocketDisconnect:
        manager.disconnect(websocket)

@app.get("/")
async def get_dashboard():
    from fastapi.responses import HTMLResponse
    with open("index.html") as f:
        return HTMLResponse(content=f.read())