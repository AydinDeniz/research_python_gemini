import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from typing import List

# Initialize FastAPI application
app = FastAPI()

# --- Connection Manager Class ---
# This class handles all active WebSocket connections.
class ConnectionManager:
    def __init__(self):
        # List to keep track of all currently active WebSocket connections
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        """
        Accepts a new WebSocket connection and adds it to the list of active connections.
        """
        await websocket.accept() # Accept the WebSocket connection
        self.active_connections.append(websocket)
        print(f"New client connected. Total active connections: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        """
        Removes a disconnected WebSocket from the list of active connections.
        """
        self.active_connections.remove(websocket)
        print(f"Client disconnected. Total active connections: {len(self.active_connections)}")

    async def send_personal_message(self, message: str, websocket: WebSocket):
        """
        Sends a message to a specific WebSocket client.
        """
        await websocket.send_text(message)

    async def broadcast(self, message: str):
        """
        Sends a message to all active WebSocket clients.
        Handles potential disconnections during broadcast.
        """
        # Create a list of connections to remove if they fail during broadcast
        connections_to_remove = []
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except WebSocketDisconnect:
                # If a client disconnects during broadcast, mark it for removal
                connections_to_remove.append(connection)
            except Exception as e:
                print(f"Error sending to a client: {e}")
                connections_to_remove.append(connection)
        
        # Remove disconnected clients after iterating
        for connection in connections_to_remove:
            self.disconnect(connection)

# Create a single instance of the ConnectionManager
manager = ConnectionManager()

# --- WebSocket Endpoint ---
@app.websocket("/ws/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: int):
    """
    Handles WebSocket connections for individual clients.
    Each client connects with a unique client_id.
    """
    await manager.connect(websocket) # Connect the new client
    
    # Broadcast a message to everyone that a new client has joined
    await manager.broadcast(f"📢 Client #{client_id} joined the chat")
    
    try:
        while True:
            # Continuously listen for messages from this client
            data = await websocket.receive_text()
            
            # Format the message and broadcast it to all connected clients
            message_to_broadcast = f"Client #{client_id}: {data}"
            await manager.broadcast(message_to_broadcast)
            
    except WebSocketDisconnect:
        # If a client disconnects, remove them from the manager and broadcast a message
        manager.disconnect(websocket)
        await manager.broadcast(f"🚫 Client #{client_id} left the chat")
    except Exception as e:
        print(f"An unexpected error occurred with client #{client_id}: {e}")
        manager.disconnect(websocket)
        await manager.broadcast(f"🚫 Client #{client_id} left the chat due to an error.")

# --- Root Endpoint (for serving the client HTML, optional but convenient) ---
@app.get("/")
async def get():
    """
    Serves the index.html file directly from the server.
    This makes it easy to open the chat in a browser by just navigating to the server URL.
    """
    with open("index.html", "r") as f:
        return f.read()

# --- How to run the server ---
# To run this server, save the code as `main.py` and then execute:
# uvicorn main:app --reload --port 8000
# The `--reload` flag is great for development, as it restarts the server on code changes.
# The server will be accessible at http://127.0.0.1:8000