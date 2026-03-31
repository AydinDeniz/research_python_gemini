import asyncio
import os
import re
import boto3
from fastapi import FastAPI, UploadFile, File, BackgroundTasks, WebSocket, WebSocketDisconnect
from typing import Dict

app = FastAPI(title="Siemens Media Transcoder")

# --- Configuration ---
S3_BUCKET = "siemens-media-assets"
s3_client = boto3.client('s3')

class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}

    async def connect(self, client_id: str, websocket: WebSocket):
        await websocket.accept()
        self.active_connections[client_id] = websocket

    def disconnect(self, client_id: str):
        if client_id in self.active_connections:
            del self.active_connections[client_id]

    async def send_progress(self, client_id: str, message: dict):
        if client_id in self.active_connections:
            await self.active_connections[client_id].send_json(message)

manager = ConnectionManager()

# --- Transcoding Logic ---
async def transcode_and_upload(client_id: str, input_path: str, output_path: str):
    # 1. Get total duration for progress calculation
    # (Simplified: In production, use ffprobe to get exact duration)
    total_duration = 100.0 

    # 2. Run FFmpeg Subprocess
    cmd = [
        "ffmpeg", "-i", input_path, 
        "-vcodec", "libx264", "-crf", "28", 
        "-preset", "fast", output_path, "-y"
    ]
    
    process = await asyncio.create_subprocess_exec(
        *cmd,
        stderr=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE
    )

    # 3. Parse FFmpeg stderr for progress
    while True:
        line = await process.stderr.readline()
        if not line:
            break
        
        line_str = line.decode()
        # Regex to find time=00:00:00.00
        match = re.search(r"time=(\d+):(\d+):(\d+.\d+)", line_str)
        if match:
            h, m, s = map(float, match.groups())
            current_time = h * 3600 + m * 60 + s
            progress = min(99, (current_time / total_duration) * 100)
            await manager.send_progress(client_id, {"status": "processing", "progress": round(progress, 2)})

    await process.wait()

    # 4. Upload to S3
    await manager.send_progress(client_id, {"status": "uploading", "progress": 99})
    s3_client.upload_file(output_path, S3_BUCKET, os.path.basename(output_path))
    
    # 5. Cleanup & Final Update
    os.remove(input_path)
    os.remove(output_path)
    await manager.send_progress(client_id, {"status": "completed", "progress": 100, "url": f"s3://{S3_BUCKET}/{os.path.basename(output_path)}"})

# --- Endpoints ---
@app.post("/upload/{client_id}")
async def upload_video(client_id: str, background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    temp_input = f"temp_in_{client_id}_{file.filename}"
    temp_output = f"out_{client_id}.mp4"
    
    with open(temp_input, "wb") as buffer:
        buffer.write(await file.read())
    
    background_tasks.add_task(transcode_and_upload, client_id, temp_input, temp_output)
    return {"message": "Transcoding started", "client_id": client_id}

@app.websocket("/ws/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str):
    await manager.connect(client_id, websocket)
    try:
        while True:
            await websocket.receive_text() # Keep connection alive
    except WebSocketDisconnect:
        manager.disconnect(client_id)