from typing import List, Dict
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query, HTTPException, status
from datetime import datetime

app = FastAPI(title="Siemens TeamConnect Real-Time Server")

# --- Mock Authentication Logic ---
# In a real Siemens app, you would validate this against Siemens IDM or an OIDC provider.
SECRET_TOKEN = "siemens-secure-2024"

def get_authenticated_user(token: str) -> str:
    """Validates the token and returns the username."""
    if token != SECRET_TOKEN:
        return None
    # Mocking user extraction from token
    return "Siemens_Engineer_Alpha"

# --- Connection Management ---
class ConnectionManager:
    def __init__(self):
        # Store active connections: {username: websocket}
        self.active_connections: Dict[str, WebSocket] = {}

    async def connect(self, websocket: WebSocket, username: str):
        await websocket.accept()
        self.active_connections[username] = websocket
        print(f"🔌 User {username} connected.")

    def disconnect(self, username: str):
        if username in self.active_connections:
            del self.active_connections[username]
            print(f"❌ User {username} disconnected.")

    async def send_personal_message(self, message: str, websocket: WebSocket):
        await websocket.send_text(message)

    async def broadcast(self, message: dict):
        """Sends a JSON message to all authenticated sessions."""
        for connection in self.active_connections.values():
            await connection.send_json(message)

manager = ConnectionManager()

# --- WebSocket Endpoint ---
@app.websocket("/ws/chat")
async def websocket_endpoint(
    websocket: WebSocket, 
    token: str = Query(...)
):
    # 1. Authenticate before accepting the connection
    username = get_authenticated_user(token)
    if not username:
        # Close connection if unauthorized
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # 2. Register the connection
    await manager.connect(websocket, username)
    
    try:
        # Notify others that a new user joined
        await manager.broadcast({
            "user": "System",
            "content": f"{username} joined the collaboration room.",
            "timestamp": datetime.now().isoformat()
        })

        while True:
            # 3. Wait for messages from the client
            data = await websocket.receive_text()
            
            # 4. Broadcast the message to everyone
            await manager.broadcast({
                "user": username,
                "content": data,
                "timestamp": datetime.now().isoformat()
            })

    except WebSocketDisconnect:
        # 5. Handle disconnection
        manager.disconnect(username)
        await manager.broadcast({
            "user": "System",
            "content": f"{username} left the room.",
            "timestamp": datetime.now().isoformat()
        })