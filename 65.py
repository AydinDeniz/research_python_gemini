import datetime
import re
from typing import List, Dict
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field

app = FastAPI(title="Siemens CollabChat")

# --- Database Setup ---
client = AsyncIOMotorClient("mongodb://localhost:27017")
db = client.siemens_chat
messages_collection = db.messages

# --- Models ---
class Message(BaseModel):
    sender: str
    content: str
    room: str
    timestamp: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)
    mentions: List[str] = []

# --- Connection Manager ---
class ConnectionManager:
    def __init__(self):
        # Dictionary mapping room names to lists of active WebSockets
        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, room: str):
        await websocket.accept()
        if room not in self.active_connections:
            self.active_connections[room] = []
        self.active_connections[room].append(websocket)

    def disconnect(self, websocket: WebSocket, room: str):
        self.active_connections[room].remove(websocket)

    async def broadcast(self, message: dict, room: str):
        if room in self.active_connections:
            for connection in self.active_connections[room]:
                await connection.send_json(message)

manager = ConnectionManager()

# --- Routes ---

@app.get("/history/{room}")
async def get_history(room: str, limit: int = 50):
    """Fetch recent message history for a specific room."""
    cursor = messages_collection.find({"room": room}).sort("timestamp", -1).limit(limit)
    messages = await cursor.to_list(length=limit)
    # Convert ObjectId to string for JSON serialization
    for msg in messages:
        msg["_id"] = str(msg["_id"])
    return messages

@app.get("/search")
async def search_messages(q: str = Query(..., min_length=3)):
    """Search for messages across all rooms using a regex (or text index)."""
    cursor = messages_collection.find({"content": {"$regex": q, "$options": "i"}})
    results = await cursor.to_list(length=20)
    for res in results:
        res["_id"] = str(res["_id"])
    return results

@app.websocket("/ws/{room}/{username}")
async def websocket_endpoint(websocket: WebSocket, room: str, username: str):
    await manager.connect(websocket, room)
    try:
        while True:
            data = await websocket.receive_text()
            
            # Extract mentions (e.g., @Engineer_A)
            mentions = re.findall(r"@(\w+)", data)
            
            msg_obj = Message(
                sender=username,
                content=data,
                room=room,
                mentions=mentions
            )
            
            # Save to MongoDB
            await messages_collection.insert_one(msg_obj.dict())
            
            # Broadcast to the room
            await manager.broadcast(msg_obj.dict(), room)
            
    except WebSocketDisconnect:
        manager.disconnect(websocket, room)
<!DOCTYPE html>
<html>
<head>
    <title>Siemens CollabChat</title>
    <style>
        body { font-family: 'Segoe UI', sans-serif; background: #f4f4f4; display: flex; flex-direction: column; height: 90vh; }
        #chat-box { flex: 1; border: 1px solid #005f6a; margin: 10px; padding: 10px; background: white; overflow-y: scroll; }
        .msg { margin-bottom: 8px; }
        .sender { font-weight: bold; color: #005f6a; }
        .mention { background: #ffeb3b; font-weight: bold; }
        #input-area { padding: 10px; }
    </style>
</head>
<body>
    <h2 style="color: #005f6a; padding-left: 10px;">🌐 Siemens Room: <span id="room-name">General</span></h2>
    <div id="chat-box"></div>
    <div id="input-area">
        <input type="text" id="messageText" placeholder="Type a message (use @name to mention)..." style="width: 80%; padding: 8px;">
        <button onclick="sendMessage()" style="padding: 8px; background: #005f6a; color: white; border: none;">Send</button>
    </div>

    <script>
        const room = "General";
        const user = "User_" + Math.floor(Math.random() * 1000);
        const ws = new WebSocket(`ws://localhost:8000/ws/${room}/${user}`);

        ws.onmessage = function(event) {
            const data = JSON.parse(event.data);
            const chat = document.getElementById('chat-box');
            const msgDiv = document.createElement('div');
            msgDiv.className = 'msg';
            
            // Highlight mentions
            let content = data.content;
            data.mentions.forEach(m => {
                content = content.replace(`@${m}`, `<span class="mention">@${m}</span>`);
            });

            msgDiv.innerHTML = `<span class="sender">${data.sender}:</span> ${content}`;
            chat.appendChild(msgDiv);
            chat.scrollTop = chat.scrollHeight;
        };

        function sendMessage() {
            const input = document.getElementById("messageText");
            ws.send(input.value);
            input.value = '';
        }
    </script>
</body>
</html>