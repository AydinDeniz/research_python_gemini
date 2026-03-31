# app.py
import os
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import Flask, request, jsonify, g
import jwt
from jwt.exceptions import InvalidTokenError, ExpiredSignatureError, DecodeError

# --- Configuration ---
# It's best practice to load sensitive configurations like SECRET_KEY from
# environment variables in a production environment.
class Config:
    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "your_super_secret_jwt_key_change_this_in_production!")
    JWT_ALGORITHM = "HS256"  # Common algorithms: HS256, RS256
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=30) # Token valid for 30 minutes

app = Flask(__name__)
app.config.from_object(Config)

# --- Custom Exception for Missing Authorization Header ---
class NoAuthorizationError(Exception):
    """Custom exception raised when the Authorization header is missing."""
    pass

# --- JWT Authentication Decorator ---
def jwt_required(f):
    """
    A Flask decorator that checks for a valid JWT token in the Authorization header,
    verifies its signature and expiration, and attaches the decoded user identity
    (payload claims) to Flask's request context (g.user).

    Usage:
    @app.route('/protected')
    @jwt_required
    def protected_resource():
        user_id = g.user.get('sub') # Access user ID from the token payload
        return jsonify({"message": f"Hello, user {user_id}! You accessed a protected resource."})
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        auth_header = request.headers.get('Authorization')

        # 1. Check if Authorization header is present
        if not auth_header:
            raise NoAuthorizationError("Authorization header is missing.")

        # 2. Extract the token (expecting "Bearer <token>")
        try:
            token_prefix, token = auth_header.split(' ', 1)
            if token_prefix.lower() != 'bearer':
                raise InvalidTokenError("Authorization header must start with 'Bearer'.")
        except ValueError:
            raise InvalidTokenError("Invalid Authorization header format. Expected 'Bearer <token>'.")

        # 3. Decode and Verify the Token
        try:
            # jwt.decode handles:
            # - Signature verification using the SECRET_KEY and ALGORITHM.
            # - Expiration (exp) claim verification by default.
            # - Other standard claims like 'iat' (issued at).
            payload = jwt.decode(
                token,
                app.config['SECRET_KEY'],
                algorithms=[app.config['JWT_ALGORITHM']],
                options={"verify_signature": True, "verify_exp": True, "verify_nbf": True}
            )
            
            # 4. Attach the decoded user identity to Flask's request context (g object)
            # This makes the user's claims available to the decorated view function.
            g.user = payload
            
        except ExpiredSignatureError:
            return jsonify({"message": "Token has expired."}), 401
        except InvalidTokenError:
            # Catches invalid signature, malformed token, or other validation failures
            return jsonify({"message": "Invalid token. Signature verification failed or malformed token."}), 401
        except DecodeError:
            # Catches issues where the token cannot be decoded at all
            return jsonify({"message": "Token decoding failed. Malformed token."}), 401
        except Exception as e:
            # Catch any other unexpected errors during token processing
            app.logger.error(f"Unexpected error during token validation: {e}", exc_info=True)
            return jsonify({"message": f"An unexpected server error occurred during token validation."}), 500

        return f(*args, **kwargs)
    return decorated_function

# --- Error Handlers for JWT-related exceptions ---
@app.errorhandler(NoAuthorizationError)
def handle_no_authorization_error(e):
    """Handles cases where the Authorization header is missing."""
    return jsonify({"message": str(e)}), 401

# --- Helper function to generate a JWT (for demonstration/login) ---
def generate_jwt_token(user_id: str, username: str) -> str:
    """
    Generates a JWT token for a given user.
    In a real application, this would be called after successful user authentication.
    """
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,  # Subject (typically the user's unique identifier)
        "username": username,
        "iat": now,      # Issued at time
        "exp": now + app.config['JWT_ACCESS_TOKEN_EXPIRES'] # Expiration time
    }
    token = jwt.encode(payload, app.config['SECRET_KEY'], algorithm=app.config['JWT_ALGORITHM'])
    return token

# --- Example Routes ---

@app.route('/login', methods=['POST'])
def login():
    """
    Simulates a login endpoint.
    In a real application, this would involve username/password verification against a database.
    If successful, it issues a JWT token.
    """
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    # --- DEMO: Simple hardcoded credentials for demonstration ---
    if username == "testuser" and password == "password123":
        user_id = "user123" # Example user ID
        token = generate_jwt_token(user_id, username)
        return jsonify({"access_token": token, "token_type": "bearer"}), 200
    else:
        return jsonify({"message": "Invalid credentials"}), 401

@app.route('/protected', methods=['GET'])
@jwt_required # Apply the decorator to protect this route
def protected_route():
    """
    An example protected route that requires a valid JWT token.
    Accesses user information from g.user, which was set by the decorator.
    """
    return jsonify({
        "message": "You successfully accessed a protected resource!",
        "user_info_from_token": g.user, # The full decoded payload
        "user_id": g.user.get('sub'),   # Specific claim: user ID
        "username": g.user.get('username') # Specific claim: username
    }), 200

@app.route('/public', methods=['GET'])
def public_route():
    """
    A public route that does not require any authentication.
    """
    return jsonify({"message": "This is a public resource. No authentication needed."}), 200

# --- Run the Application ---
if __name__ == '__main__':
    # For demonstration, you can set the secret key here if not using environment variables.
    # In production, use `export FLASK_SECRET_KEY="your_long_random_string"` before running.
    # os.environ["FLASK_SECRET_KEY"] = "a_very_strong_and_random_key_for_dev"
    app.run(debug=True)