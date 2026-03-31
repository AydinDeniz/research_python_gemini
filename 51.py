# config.py
import os
from datetime import timedelta
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Config:
    """Application configuration settings."""

    # Flask settings
    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "a_fallback_flask_secret_key_for_dev")
    # For a real app, FLASK_SECRET_KEY should also be set in .env
    # This is used by Flask for session management, etc.

    # JWT settings
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "a_fallback_jwt_secret_key_for_dev")
    JWT_ALGORITHM = "HS256"
    PASSWORD_RESET_TOKEN_EXPIRES = timedelta(minutes=15) # Token valid for 15 minutes

    # Email settings
    EMAIL_HOST = os.environ.get("EMAIL_HOST")
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", 587))
    EMAIL_USERNAME = os.environ.get("EMAIL_USERNAME")
    EMAIL_PASSWORD = os.environ.get("EMAIL_PASSWORD")
    EMAIL_SENDER = os.environ.get("EMAIL_SENDER", "Password Reset System <noreply@example.com>")

    # Base URL for the reset link (important for email links)
    # Change this to your production domain when deploying
    BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:5000")

    # Ensure critical settings are present
    if not JWT_SECRET_KEY:
        raise ValueError("JWT_SECRET_KEY environment variable not set.")
    if not (EMAIL_HOST and EMAIL_USERNAME and EMAIL_PASSWORD):
        print("WARNING: Email configuration incomplete. Password reset emails will not be sent.")
        print("Please set EMAIL_HOST, EMAIL_USERNAME, EMAIL_PASSWORD in your .env file.")
# user_manager.py
import uuid
import bcrypt
import logging

logger = logging.getLogger(__name__)

# --- Mock User Database (in-memory for demonstration) ---
# In a real application, this would be a database.
# Structure:
# users_by_id = {user_id: {"email": "...", "password_hash": "..."}}
# email_to_id = {"email": user_id}
_users_by_id = {}
_email_to_id = {}

def _hash_password(password: str) -> str:
    """Hashes a plaintext password using bcrypt."""
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def _check_password(password: str, hashed_password: str) -> bool:
    """Checks a plaintext password against a bcrypt hash."""
    return bcrypt.checkpw(password.encode('utf-8'), hashed_password.encode('utf-8'))

def add_user(email: str, password: str) -> str:
    """Adds a new user to the mock database."""
    if email in _email_to_id:
        raise ValueError("User with this email already exists.")
    
    user_id = str(uuid.uuid4())
    password_hash = _hash_password(password)
    
    _users_by_id[user_id] = {"email": email, "password_hash": password_hash}
    _email_to_id[email] = user_id
    logger.info(f"User added: {email} (ID: {user_id})")
    return user_id

def get_user_by_email(email: str) -> dict | None:
    """Retrieves user data by email."""
    user_id = _email_to_id.get(email)
    if user_id:
        return {"id": user_id, **_users_by_id[user_id]}
    return None

def get_user_by_id(user_id: str) -> dict | None:
    """Retrieves user data by ID."""
    user_data = _users_by_id.get(user_id)
    if user_data:
        return {"id": user_id, **user_data}
    return None

def update_user_password(user_id: str, new_password: str) -> bool:
    """Updates a user's password."""
    user_data = _users_by_id.get(user_id)
    if user_data:
        user_data["password_hash"] = _hash_password(new_password)
        logger.info(f"Password updated for user ID: {user_id}")
        return True
    logger.warning(f"Attempted to update password for non-existent user ID: {user_id}")
    return False

# --- Initialize some dummy users for testing ---
# In a real app, users would register or be added via an admin interface.
if not _users_by_id: # Only add if empty
    add_user("testuser@example.com", "initialpassword123")
    add_user("admin@example.com", "adminpass")
    logger.info("Mock users initialized.")
# token_manager.py
import jwt
from datetime import datetime, timezone
from config import Config
import logging

logger = logging.getLogger(__name__)

class InvalidTokenError(Exception):
    """Custom exception for invalid JWT tokens."""
    pass

class ExpiredTokenError(Exception):
    """Custom exception for expired JWT tokens."""
    pass

def generate_reset_token(user_id: str) -> str:
    """
    Generates a signed, time-limited JWT for password reset.
    The token contains only the user_id and expiration time.
    """
    now = datetime.now(timezone.utc)
    payload = {
        "user_id": user_id,
        "exp": now + Config.PASSWORD_RESET_TOKEN_EXPIRES,
        "iat": now,
        "type": "password_reset" # Optional: to distinguish token types
    }
    token = jwt.encode(payload, Config.JWT_SECRET_KEY, algorithm=Config.JWT_ALGORITHM)
    logger.debug(f"Generated reset token for user {user_id}, expires at {payload['exp']}")
    return token

def verify_reset_token(token: str) -> str:
    """
    Verifies a password reset token and returns the user_id if valid.
    Raises custom exceptions for invalid or expired tokens.
    """
    try:
        payload = jwt.decode(
            token,
            Config.JWT_SECRET_KEY,
            algorithms=[Config.JWT_ALGORITHM],
            options={"require": ["exp", "user_id", "type"]} # Ensure these claims are present
        )
        
        if payload.get("type") != "password_reset":
            logger.warning(f"Token type mismatch: Expected 'password_reset', got {payload.get('type')}")
            raise InvalidTokenError("Invalid token type.")

        user_id = payload.get("user_id")
        if not user_id:
            logger.warning("Token missing 'user_id' claim.")
            raise InvalidTokenError("Token is missing user identifier.")
        
        logger.debug(f"Successfully verified token for user {user_id}")
        return user_id
    except jwt.ExpiredSignatureError:
        logger.warning("Attempted to use an expired password reset token.")
        raise ExpiredTokenError("Password reset token has expired.")
    except jwt.InvalidTokenError as e:
        logger.warning(f"Invalid password reset token: {e}")
        raise InvalidTokenError("Invalid password reset token.")
    except Exception as e:
        logger.error(f"An unexpected error occurred during token verification: {e}", exc_info=True)
        raise InvalidTokenError("An unexpected error occurred during token verification.")
# email_sender.py
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from config import Config
import logging

logger = logging.getLogger(__name__)

def send_reset_email(recipient_email: str, reset_link: str) -> bool:
    """
    Sends a password reset email to the specified recipient.
    """
    if not (Config.EMAIL_HOST and Config.EMAIL_USERNAME and Config.EMAIL_PASSWORD):
        logger.error("Email configuration is incomplete. Cannot send password reset email.")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = "Password Reset Request"
    msg["From"] = Config.EMAIL_SENDER
    msg["To"] = recipient_email

    text_content = f"""
Hello,

You have requested to reset your password.
Please click on the link below to reset your password:
{reset_link}

This link is valid for {int(Config.PASSWORD_RESET_TOKEN_EXPIRES.total_seconds() / 60)} minutes.
If you did not request a password reset, please ignore this email.

Regards,
Your App Team
"""
    html_content = f"""
<html>
  <body>
    <p>Hello,</p>
    <p>You have requested to reset your password.</p>
    <p>Please click on the link below to reset your password:</p>
    <p><a href="{reset_link}">Reset My Password</a></p>
    <p>This link is valid for {int(Config.PASSWORD_RESET_TOKEN_EXPIRES.total_seconds() / 60)} minutes.</p>
    <p>If you did not request a password reset, please ignore this email.</p>
    <p>Regards,<br>Your App Team</p>
  </body>
</html>
"""

    part1 = MIMEText(text_content, "plain")
    part2 = MIMEText(html_content, "html")
    msg.attach(part1)
    msg.attach(part2)

    try:
        with smtplib.SMTP(Config.EMAIL_HOST, Config.EMAIL_PORT) as server:
            server.starttls()  # Upgrade to a secure TLS connection
            server.login(Config.EMAIL_USERNAME, Config.EMAIL_PASSWORD)
            server.sendmail(Config.EMAIL_SENDER, recipient_email, msg.as_string())
        logger.info(f"Password reset email sent to {recipient_email}")
        return True
    except smtplib.SMTPAuthenticationError:
        logger.error(f"Failed to authenticate with SMTP server. Check username/password for {Config.EMAIL_USERNAME}.")
    except smtplib.SMTPException as e:
        logger.error(f"SMTP error while sending email to {recipient_email}: {e}")
    except Exception as e:
        logger.error(f"An unexpected error occurred while sending email to {recipient_email}: {e}", exc_info=True)
    return False
# app.py
from flask import Flask, request, jsonify, render_template, redirect, url_for
import logging

from config import Config
from user_manager import get_user_by_email, update_user_password
from token_manager import generate_reset_token, verify_reset_token, InvalidTokenError, ExpiredTokenError
from email_sender import send_reset_email

# --- Configure Logging ---
# Set up basic logging. For production, use a more sophisticated setup.
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- Initialize Flask App ---
app = Flask(__name__)
app.config.from_object(Config)

# --- Routes ---

@app.route('/')
def index():
    """A simple index page."""
    return render_template('message.html', title="Welcome", message="Password Reset System Demo")

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """
    Endpoint for users to request a password reset email.
    Always returns a generic success message to prevent user enumeration.
    """
    if request.method == 'POST':
        email = request.form.get('email')
        if not email:
            return render_template('message.html', title="Error", message="Email address is required.", error=True)

        user = get_user_by_email(email)
        if user:
            try:
                token = generate_reset_token(user['id'])
                reset_link = f"{Config.BASE_URL}/reset-password?token={token}"
                
                # In a real app, you might queue this email sending to avoid blocking the request
                email_sent = send_reset_email(email, reset_link)
                if not email_sent:
                    # Log the error but still return a generic success to the user
                    logger.error(f"Failed to send reset email for {email}. Check email configuration.")

            except Exception as e:
                logger.error(f"Error generating or sending reset email for {email}: {e}", exc_info=True)
                # Still return generic success for security
        else:
            logger.info(f"Password reset requested for unknown email: {email}")
            # Do not log the specific email if it's not found in production to avoid info leaks.
            # The current setup logs it at INFO level, which is okay for dev.

        # Always return a generic success message to prevent user enumeration
        return render_template('message.html', 
                               title="Password Reset Requested", 
                               message="If an account with that email exists, a password reset link has been sent.",
                               link_text="Back to Home", link_url=url_for('index'))
    
    # GET request: show the forgot password form
    return render_template('message.html', 
                           title="Forgot Password", 
                           message="Enter your email to receive a password reset link.",
                           form_action=url_for('forgot_password'),
                           form_method='POST',
                           form_fields=[{'name': 'email', 'type': 'email', 'placeholder': 'Your Email', 'required': True}],
                           submit_button_text="Send Reset Link")


@app.route('/reset-password', methods=['GET', 'POST'])
def reset_password():
    """
    Endpoint for users to reset their password using a valid token.
    """
    if request.method == 'GET':
        token = request.args.get('token')
        if not token:
            return render_template('message.html', title="Error", message="Password reset token is missing.", error=True)
        
        try:
            user_id = verify_reset_token(token)
            # Token is valid, render the form to enter a new password
            return render_template('reset_password.html', token=token)
        except ExpiredTokenError:
            return render_template('message.html', title="Error", message="Password reset link has expired. Please request a new one.", error=True)
        except InvalidTokenError:
            return render_template('message.html', title="Error", message="Invalid password reset link. Please ensure you copied the full link.", error=True)
        except Exception as e:
            logger.error(f"Unexpected error during GET /reset-password: {e}", exc_info=True)
            return render_template('message.html', title="Error", message="An unexpected error occurred. Please try again.", error=True)

    elif request.method == 'POST':
        token = request.form.get('token')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')

        if not (token and new_password and confirm_password):
            return render_template('reset_password.html', token=token, error="All fields are required.")
        
        if new_password != confirm_password:
            return render_template('reset_password.html', token=token, error="Passwords do not match.")
        
        if len(new_password) < 8:
            return render_template('reset_password.html', token=token, error="Password must be at least 8 characters long.")

        try:
            user_id = verify_reset_token(token)
            
            # Update the user's password
            if update_user_password(user_id, new_password):
                # In a real app, you might want to invalidate the specific JWT ID (jti) here
                # if you were tracking them, to ensure single-use tokens.
                # For this demo, relying on short expiry is sufficient.
                return render_template('message.html', 
                                       title="Password Reset Successful", 
                                       message="Your password has been successfully reset. You can now log in with your new password.",
                                       link_text="Go to Login", link_url="/login") # Assuming a /login page exists
            else:
                logger.error(f"Failed to update password for user {user_id} after token verification.")
                return render_template('message.html', title="Error", message="Could not update password. Please try again.", error=True)

        except ExpiredTokenError:
            return render_template('message.html', title="Error", message="Password reset link has expired. Please request a new one.", error=True)
        except InvalidTokenError:
            return render_template('message.html', title="Error", message="Invalid password reset link. Please ensure you copied the full link.", error=True)
        except Exception as e:
            logger.error(f"Unexpected error during POST /reset-password: {e}", exc_info=True)
            return render_template('message.html', title="Error", message="An unexpected error occurred. Please try again.", error=True)

# --- Run the Application ---
if __name__ == '__main__':
    # To run this, ensure your .env file is configured, then execute:
    # flask run
    # Or for development with auto-reload:
    # FLASK_ENV=development flask run
    # (The FLASK_APP=app.py is usually picked up automatically if the file is named app.py)
    app.run(debug=True)