import json
import asyncio
import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from sklearn.ensemble import IsolationForest

app = FastAPI()

model = IsolationForest(contamination=0.1)
model.fit(np.random.normal(size=(100, 1)))

dashboards = []

html_content = """
<!DOCTYPE html>
<html>
<head>
    <title>IoT Real-Time Dashboard</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        body { font-family: sans-serif; margin: 20px; }
        #container { width: 80%; margin: auto; }
    </style>
</head>
<body>
    <div id="container">
        <h1>IoT Sensor Live Feed</h1>
        <canvas id="iotChart"></canvas>
    </div>
    <script>
        const ctx = document.getElementById('iotChart').getContext('2d');
        const chart = new Chart(ctx, {
            type: 'line',
            data: {
                labels: [],
                datasets: [{
                    label: 'Sensor Value',
                    borderColor: 'rgba(75, 192, 192, 1)',
                    backgroundColor: 'rgba(75, 192, 192, 0.2)',
                    data: [],
                    fill: true,
                    tension: 0.4
                }, {
                    label: 'Anomaly Detection',
                    borderColor: 'rgba(255, 99, 132, 1)',
                    backgroundColor: 'rgba(255, 99, 132, 1)',
                    data: [],
                    showLine: false,
                    pointRadius: 6,
                    pointStyle: 'triangle'
                }]
            },
            options: {
                scales: {
                    x: { title: { display: true, text: 'Time' } },
                    y: { title: { display: true, text: 'Value' } }
                }
            }
        });

        const ws = new WebSocket("ws://localhost:8000/ws/dashboard");
        ws.onmessage = (event) => {
            const data = JSON.parse(event.data);
            const timestamp = new Date().toLocaleTimeString();
            
            chart.data.labels.push(timestamp);
            chart.data.datasets[0].data.push(data.value);
            chart.data.datasets[1].data.push(data.anomaly === -1 ? data.value : null);

            if (chart.data.labels.length > 20) {
                chart.data.labels.shift();
                chart.data.datasets[0].data.shift();
                chart.data.datasets[1].data.shift();
            }
            chart.update('none');
        };
    </script>
</body>
</html>
"""

@app.get("/")
async def get():
    return HTMLResponse(content=html_content)

@app.websocket("/ws/sensor")
async def sensor_input(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_text()
            payload = json.loads(data)
            value = float(payload.get("value", 0))
            
            prediction = model.predict([[value]])[0]
            
            message = json.dumps({
                "value": value,
                "anomaly": int(prediction)
            })
            
            for client in dashboards:
                await client.send_text(message)
    except WebSocketDisconnect:
        pass

@app.websocket("/ws/dashboard")
async def dashboard_output(websocket: WebSocket):
    await websocket.accept()
    dashboards.append(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        dashboards.remove(websocket)

async def simulate_iot_device():
    await asyncio.sleep(2)
    uri = "ws://localhost:8000/ws/sensor"
    import websockets
    async with websockets.connect(uri) as websocket:
        while True:
            val = np.random.normal(10, 2)
            if np.random.random() > 0.9:
                val += np.random.uniform(10, 20)
            await websocket.send(json.dumps({"value": val}))
            await asyncio.sleep(1)

if __name__ == "__main__":
    import uvicorn
    import threading

    def run_simulation():
        asyncio.run(simulate_iot_device())

    threading.Thread(target=run_simulation, daemon=True).start()
    uvicorn.run(app, host="0.0.0.0", port=8000)