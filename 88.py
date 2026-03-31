import asyncio
import json
from typing import Dict, List, Set
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

app = FastAPI()

# --- Data Models ---
class Player:
    def __init__(self, username: str, rank: int, websocket: WebSocket):
        self.username = username
        self.rank = rank
        self.websocket = websocket
        self.room_id = None

class LobbyManager:
    def __init__(self):
        self.active_connections: Dict[str, Player] = {}
        self.rooms: Dict[str, Set[str]] = {} # room_id -> set of usernames
        self.matchmaking_queue: List[str] = [] # List of usernames

    async def connect(self, player: Player):
        await player.websocket.accept()
        self.active_connections[player.username] = player
        await self.broadcast_to_lobby(f"📢 {player.username} joined the lobby.")

    def disconnect(self, username: str):
        if username in self.active_connections:
            del self.active_connections[username]
        if username in self.matchmaking_queue:
            self.matchmaking_queue.remove(username)

    async def broadcast_to_lobby(self, message: str):
        payload = json.dumps({"type": "chat", "content": message})
        for player in self.active_connections.values():
            await player.websocket.send_text(payload)

    async def send_personal_message(self, username: str, message: dict):
        if username in self.active_connections:
            await self.active_connections[username].websocket.send_text(json.dumps(message))

    async def create_room(self, owner_username: str, room_id: str):
        self.rooms[room_id] = {owner_username}
        await self.send_personal_message(owner_username, {"type": "info", "content": f"Room {room_id} created."})

manager = LobbyManager()

# --- Matchmaking Background Task ---
async def matchmaking_task():
    """Background loop that pairs players in the queue based on rank."""
    while True:
        if len(manager.matchmaking_queue) >= 2:
            # Simple logic: Sort by rank and pair closest neighbors
            players_in_queue = [manager.active_connections[u] for u in manager.matchmaking_queue]
            players_in_queue.sort(key=lambda x: x.rank)

            for i in range(len(players_in_queue) - 1):
                p1 = players_in_queue[i]
                p2 = players_in_queue[i+1]

                # If rank difference is within 100 points, match them!
                if abs(p1.rank - p2.rank) <= 100:
                    match_msg = {"type": "match", "content": f"Match Found! {p1.username} vs {p2.username}"}
                    await manager.send_personal_message(p1.username, match_msg)
                    await manager.send_personal_message(p2.username, match_msg)
                    
                    manager.matchmaking_queue.remove(p1.username)
                    manager.matchmaking_queue.remove(p2.username)
                    break 
        
        await asyncio.sleep(2) # Check every 2 seconds

@app.on_event("startup")
async def startup_event():
    asyncio.create_task(matchmaking_task())

# --- WebSocket Endpoint ---
@app.websocket("/ws/{username}/{rank}")
async def websocket_endpoint(websocket: WebSocket, username: str, rank: int):
    player = Player(username, rank, websocket)
    await manager.connect(player)
    
    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            
            action = message.get("action")
            
            if action == "chat":
                await manager.broadcast_to_lobby(f"{username}: {message['content']}")
            
            elif action == "join_queue":
                if username not in manager.matchmaking_queue:
                    manager.matchmaking_queue.append(username)
                    await manager.send_personal_message(username, {"type": "info", "content": "Entered matchmaking queue..."})
            
            elif action == "create_room":
                room_id = f"room_{username}"
                await manager.create_room(username, room_id)

    except WebSocketDisconnect:
        manager.disconnect(username)
        await manager.broadcast_to_lobby(f"❌ {username} left the lobby.")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)