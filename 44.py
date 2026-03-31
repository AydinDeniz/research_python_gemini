# auth_dependency.py
from fastapi import Request, HTTPException, status, Depends
from typing import Optional

# In a real app, this would involve JWT verification, API key lookup, etc.
# For this demo, we'll just simulate a user being authenticated.
async def get_current_user_id(request: Request) -> Optional[str]:
    """
    Simulates an authentication dependency that extracts a user ID.
    In a real application, this would parse a JWT, API key, etc.
    """
    # For demonstration: let's assume a header 'X-User-ID' is present
    # or that a previous auth middleware has already set request.state.user_id
    
    # If a user ID is already set by a prior auth middleware, use it.
    if hasattr(request.state, "user_id"):
        return request.state.user_id

    # For demo purposes, we can check a custom header or just return None
    # if no user is explicitly 'logged in' for this request.
    user_id_header = request.headers.get("x-user-id")
    if user_id_header:
        request.state.user_id = user_id_header # Store for subsequent access
        return user_id_header
    
    # If no user ID found, return None (anonymous user)
    return None

# A dependency that *requires* authentication (for specific endpoints)
async def get_required_user_id(user_id: str = Depends(get_current_user_id)) -> str:
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return user_id
# main.py
import time
import logging
import json
from typing import Dict, Any, Optional

from fastapi import FastAPI, Request, Response, status, Depends
from fastapi.routing import APIRoute
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import Message

from config import SENSITIVE_HEADERS, MAX_BODY_LOG_LENGTH
from auth_dependency import get_current_user_id # For demo purposes

# --- Configure Logging ---
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("fastapi_logger")

# --- Custom Route Class for Endpoint Logging ---
class LoggedRoute(APIRoute):
    """
    A custom APIRoute class to log the endpoint function name.
    """
    def get_route_handler(self):
        original_route_handler = super().get_route_handler()

        async def custom_route_handler(request: Request) -> Response:
            # Store the endpoint function name in request.state
            request.state.endpoint_name = self.endpoint.__name__
            return await original_route_handler(request)

        return custom_route_handler

app = FastAPI(
    title="FastAPI Request/Response Logger",
    description="Demonstrates a robust logging middleware for FastAPI.",
    version="1.0.0",
    # Use the custom route class for all routes in this app
    # This allows us to easily get the endpoint name in the middleware
    route_class=LoggedRoute
)

# --- Logging Middleware ---
class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()

        # --- 1. Log Request ---
        request_log_data = await self._log_request(request)
        
        # --- 2. Process Request ---
        response = await call_next(request)

        # --- 3. Log Response ---
        response_log_data = await self._log_response(request, response, start_time)

        # Combine and log the full event
        full_log_entry = {
            "request": request_log_data,
            "response": response_log_data,
            "duration_ms": (time.time() - start_time) * 1000,
            "user_id": request.state.get("user_id", "anonymous"), # Get user_id from request.state
            "endpoint": request.state.get("endpoint_name", "unknown")
        }
        logger.info(json.dumps(full_log_entry))

        return response

    async def _log_request(self, request: Request) -> Dict[str, Any]:
        """Logs details of the incoming request."""
        # Read request body without consuming it for the endpoint
        request_body = await self._get_request_body(request)
        
        filtered_headers = {
            k.decode("latin-1").lower(): "[REDACTED]" if k.decode("latin-1").lower() in SENSITIVE_HEADERS else v.decode("latin-1")
            for k, v in request.headers.raw
        }

        return {
            "method": request.method,
            "url": str(request.url),
            "headers": filtered_headers,
            "body": self._truncate_body(request_body.decode("utf-8", errors="ignore")) if request_body else None,
            "client_ip": request.client.host if request.client else "unknown"
        }

    async def _log_response(self, request: Request, response: Response, start_time: float) -> Dict[str, Any]:
        """Logs details of the outgoing response."""
        # Read response body without consuming it for the client
        response_body = await self._get_response_body(response)

        filtered_headers = {
            k.decode("latin-1").lower(): "[REDACTED]" if k.decode("latin-1").lower() in SENSITIVE_HEADERS else v.decode("latin-1")
            for k, v in response.headers.raw
        }

        return {
            "status_code": response.status_code,
            "headers": filtered_headers,
            "body": self._truncate_body(response_body.decode("utf-8", errors="ignore")) if response_body else None,
        }

    async def _get_request_body(self, request: Request) -> bytes:
        """Reads request body and reconstructs the stream for the endpoint."""
        body = await request.body()
        
        # Reconstruct the request stream for the endpoint
        async def receive() -> Message:
            return {"type": "http.request", "body": body}
        request._receive = receive
        
        return body

    async def _get_response_body(self, response: Response) -> bytes:
        """Reads response body and reconstructs the stream for the client."""
        response_body = b""
        async for chunk in response.body_iterator:
            response_body += chunk

        # Reconstruct the response with the read body
        response.headers["Content-Length"] = str(len(response_body)) # Ensure Content-Length is correct
        response = Response(
            content=response_body,
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=response.media_type
        )
        return response_body
    
    def _truncate_body(self, body_str: str) -> str:
        """Truncates body string if it exceeds MAX_BODY_LOG_LENGTH."""
        if len(body_str) > MAX_BODY_LOG_LENGTH:
            return body_str[:MAX_BODY_LOG_LENGTH] + f"... (truncated, original length: {len(body_str)})"
        return body_str


# Add the logging middleware to the application
app.add_middleware(LoggingMiddleware)

# --- Example Endpoints ---

@app.get("/")
async def read_root(user_id: Optional[str] = Depends(get_current_user_id)):
    """A simple endpoint that returns a welcome message."""
    user_msg = f"User ID: {user_id}" if user_id else "Anonymous User"
    return {"message": f"Welcome to the API! {user_msg}"}

@app.post("/items/")
async def create_item(item: Dict[str, Any], user_id: str = Depends(get_current_user_id)):
    """An endpoint to create an item, requiring a user ID."""
    if user_id is None:
        # This should ideally be handled by get_required_user_id if auth is mandatory
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User ID not provided")
    return {"message": f"Item created by user {user_id}", "item": item}

@app.get("/protected-data/")
async def get_protected_data(user_id: str = Depends(get_current_user_id)):
    """
    An endpoint that demonstrates user identification from a prior auth step.
    Requires 'X-User-ID' header or similar to be set by auth_dependency.
    """
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required to access protected data.")
    return {"data": f"Sensitive data for user {user_id}", "access_time": time.time()}

# --- Run the Application ---
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)