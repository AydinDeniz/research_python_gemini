# main.py
from fastapi import FastAPI, Request, HTTPException, status
from pydantic import BaseModel
from datetime import datetime, timedelta
import uvicorn
import logging

# --- Configuration ---
MAX_FAILED_ATTEMPTS = 5
BLOCK_DURATION_MINUTES = 10

# --- In-memory storage for failed login attempts ---
# In a production environment, this would ideally be a persistent and
# distributed store like Redis to handle multiple application instances
# and app restarts gracefully.
# Structure: {ip_address: {"count": int, "last_attempt_time": datetime, "blocked_until": datetime}}
failed_attempts = {}

# --- FastAPI Application Setup ---
app = FastAPI(
    title="Login Service with IP-based Rate Limiting",
    description="A simple FastAPI application demonstrating IP-based rate limiting for failed login attempts.",
    version="1.0.0"
)

# --- Configure Logging ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- Pydantic Model for Login Request Body ---
class LoginRequest(BaseModel):
    """
    Defines the expected structure for the login request body.
    """
    username: str
    password: str

# --- Helper function for simulated user authentication ---
def authenticate_user(username, password) -> bool:
    """
    Simulates user authentication against a predefined set of credentials.
    
    In a real-world application, this function would:
    - Query a user database (e.g., PostgreSQL, MongoDB).
    - Retrieve the user's hashed password.
    - Verify the provided password against the hashed password using a secure
      hashing algorithm (e.g., bcrypt, Argon2).
    - Handle scenarios like user not found, account locked, etc.
    """
    # --- DEMO: Simple hardcoded credentials for demonstration ---
    if username == "testuser" and password == "password123":
        return True  # Authentication successful
    return False # Authentication failed

# --- Endpoint: User Login ---
@app.post("/login", summary="User Login", response_description="Login status")
async def login(request: Request, credentials: LoginRequest):
    """
    Handles user login attempts. It tracks failed attempts from each IP address
    and temporarily blocks IPs that exceed the maximum allowed failed attempts.
    """
    # Get the client's IP address. For local development, this might be '127.0.0.1'.
    # In production behind a proxy, you might need to check X-Forwarded-For headers.
    client_ip = request.client.host
    now = datetime.now()

    # Retrieve or initialize failed attempt data for this IP
    ip_data = failed_attempts.get(client_ip, {
        "count": 0,
        "last_attempt_time": None,
        "blocked_until": None
    })

    # --- Step 1: Check if the IP is currently blocked ---
    if ip_data["blocked_until"] and ip_data["blocked_until"] > now:
        remaining_time = ip_data["blocked_until"] - now
        logger.warning(f"Blocked IP {client_ip} attempted login. Remaining block: {remaining_time}")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts from this IP. Please try again in "
                   f"{int(remaining_time.total_seconds() // 60)} minutes and {int(remaining_time.total_seconds() % 60)} seconds."
        )
    
    # --- Step 2: If a block has expired, reset the count for this IP ---
    if ip_data["blocked_until"] and ip_data["blocked_until"] <= now:
        logger.info(f"Block expired for IP {client_ip}. Resetting failed attempt count.")
        ip_data["count"] = 0
        ip_data["blocked_until"] = None
        # Update the global dictionary with the reset data
        failed_attempts[client_ip] = ip_data 

    # --- Step 3: Attempt to authenticate the user ---
    if authenticate_user(credentials.username, credentials.password):
        # Successful login: Clear any failed attempt records for this IP
        if client_ip in failed_attempts:
            logger.info(f"Successful login for {credentials.username} from {client_ip}. Clearing failed attempts.")
            del failed_attempts[client_ip]
        return {"message": "Login successful!"}
    else:
        # --- Step 4: Failed login: Increment count and update timestamp ---
        ip_data["count"] += 1
        ip_data["last_attempt_time"] = now
        logger.warning(f"Failed login attempt for {credentials.username} from {client_ip}. "
                       f"Attempts: {ip_data['count']}/{MAX_FAILED_ATTEMPTS}")

        if ip_data["count"] >= MAX_FAILED_ATTEMPTS:
            # --- Step 5: If max attempts reached, block the IP ---
            ip_data["blocked_until"] = now + timedelta(minutes=BLOCK_DURATION_MINUTES)
            failed_attempts[client_ip] = ip_data # Update the global dictionary
            logger.error(f"IP {client_ip} blocked for {BLOCK_DURATION_MINUTES} minutes due to {MAX_FAILED_ATTEMPTS} failed attempts.")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed login attempts. This IP has been blocked for {BLOCK_DURATION_MINUTES} minutes."
            )
        else:
            # --- Step 6: Update failed attempts and return invalid credentials error ---
            failed_attempts[client_ip] = ip_data # Update the global dictionary
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid credentials. You have {MAX_FAILED_ATTEMPTS - ip_data['count']} attempts remaining before your IP is blocked."
            )

# --- Optional: Root endpoint for health check or info ---
@app.get("/", summary="Root", response_description="API status")
async def read_root():
    """
    A simple root endpoint to confirm the API is running.
    """
    return {"message": "Welcome to the Login Service!"}

# --- Run the application ---
if __name__ == "__main__":
    # To run this, save it as main.py and then execute the following command
    # in your terminal:
    # uvicorn main:app --reload --port 8000
    # The '--reload' flag is great for development as it restarts the server
    # automatically on code changes.
    logger.info(f"Starting FastAPI application on http://0.0.0.0:8000")
    logger.info(f"Login attempts will be rate-limited: {MAX_FAILED_ATTEMPTS} failed attempts, then block for {BLOCK_DURATION_MINUTES} minutes.")
    uvicorn.run(app, host="0.0.0.0", port=8000)