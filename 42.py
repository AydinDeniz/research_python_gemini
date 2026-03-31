# notes_app.py
import argparse
import json
import os
import base64
from datetime import datetime
from getpass import getpass

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend

# --- Configuration ---
NOTES_FILE = 'encrypted_notes.json'
KDF_ITERATIONS = 100000  # Number of iterations for PBKDF2. Higher is more secure, but slower.
SALT_SIZE = 16           # Size of the salt in bytes.

# --- Helper Functions for Encryption/Decryption ---

def derive_key(password: str, salt: bytes) -> bytes:
    """Derives a Fernet key from a password and salt using PBKDF2HMAC."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,  # Fernet keys are 32 bytes
        salt=salt,
        iterations=KDF_ITERATIONS,
        backend=default_backend()
    )
    # Fernet requires a URL-safe base64-encoded key
    return base64.urlsafe_b64encode(kdf.derive(password.encode()))

def encrypt_data(data: dict, password: str) -> tuple[bytes, bytes]:
    """
    Encrypts a dictionary of data using a new random salt and the provided password.
    Returns the salt and the encrypted data.
    """
    salt = os.urandom(SALT_SIZE)
    key = derive_key(password, salt)
    fernet = Fernet(key)
    encrypted_data = fernet.encrypt(json.dumps(data).encode())
    return salt, encrypted_data

def decrypt_data(encrypted_data: bytes, salt: bytes, password: str) -> dict:
    """
    Decrypts data using the provided salt and password.
    Raises InvalidToken if the password/key is incorrect or data is tampered.
    """
    key = derive_key(password, salt)
    fernet = Fernet(key)
    decrypted_bytes = fernet.decrypt(encrypted_data)
    return json.loads(decrypted_bytes.decode())

# --- File Operations ---

def load_encrypted_notes_file() -> dict:
    """Loads the raw encrypted content from the notes file."""
    if not os.path.exists(NOTES_FILE):
        return {"salt": None, "encrypted_data": None}
    
    with open(NOTES_FILE, 'rb') as f:
        content = json.load(f)
        # Decode base64 strings back to bytes
        salt = base64.b64decode(content['salt']) if content['salt'] else None
        encrypted_data = base64.b64decode(content['encrypted_data']) if content['encrypted_data'] else None
        return {"salt": salt, "encrypted_data": encrypted_data}

def save_encrypted_notes_file(salt: bytes, encrypted_data: bytes):
    """Saves the raw encrypted content and salt to the notes file."""
    content = {
        "salt": base64.b64encode(salt).decode(),
        "encrypted_data": base64.b64encode(encrypted_data).decode()
    }
    with open(NOTES_FILE, 'w') as f:
        json.dump(content, f, indent=4)

# --- Application Logic ---

def get_password_input(prompt: str = "Enter your password: ") -> str:
    """Securely prompts the user for a password."""
    password = getpass(prompt)
    if not password:
        print("Password cannot be empty.")
        exit(1)
    return password

def add_note():
    """Adds a new note to the encrypted file."""
    password = get_password_input("Enter your password to add a note: ")
    
    # Load existing encrypted data
    file_content = load_encrypted_notes_file()
    existing_salt = file_content["salt"]
    existing_encrypted_data = file_content["encrypted_data"]
    
    notes = []
    if existing_encrypted_data and existing_salt:
        try:
            notes = decrypt_data(existing_encrypted_data, existing_salt, password)
            print("Existing notes loaded.")
        except InvalidToken:
            print("Error: Incorrect password or corrupted notes file.")
            return
        except Exception as e:
            print(f"An unexpected error occurred while decrypting existing notes: {e}")
            return

    note_content = input("Enter your note (Ctrl+D or Ctrl+Z then Enter to finish):\n")
    if not note_content.strip():
        print("Note cannot be empty. Aborting.")
        return

    description = input("Enter a short description for this note (optional): ")
    
    new_note = {
        "timestamp": datetime.now().isoformat(),
        "description": description.strip() if description.strip() else f"Note from {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "content": note_content
    }
    notes.append(new_note)

    # Re-encrypt all notes with a NEW salt and the password
    # This is important for security if the password is ever changed (though we don't have a change password feature yet)
    # For now, if the file exists, we reuse the salt. If it's a new file, we generate a new salt.
    if existing_salt:
        new_salt = existing_salt # Reuse existing salt for consistency with current password
    else:
        new_salt = os.urandom(SALT_SIZE) # New file, new salt

    try:
        new_encrypted_data = encrypt_data({"notes": notes}, password)[1] # Use the new_salt for encryption
        save_encrypted_notes_file(new_salt, new_encrypted_data)
        print("Note added and encrypted successfully!")
    except Exception as e:
        print(f"Error encrypting or saving note: {e}")

def view_notes():
    """Views all notes from the encrypted file."""
    if not os.path.exists(NOTES_FILE):
        print("No notes file found. Add some notes first!")
        return

    password = get_password_input("Enter your password to view notes: ")
    
    file_content = load_encrypted_notes_file()
    salt = file_content["salt"]
    encrypted_data = file_content["encrypted_data"]

    if not salt or not encrypted_data:
        print("Notes file is empty or corrupted. Cannot decrypt.")
        return

    try:
        decrypted_content = decrypt_data(encrypted_data, salt, password)
        notes = decrypted_content.get("notes", [])

        if not notes:
            print("No notes found in the file.")
            return

        print("\n--- Your Encrypted Notes ---")
        for i, note in enumerate(notes):
            print(f"\nNote {i+1}:")
            print(f"  Description: {note.get('description', 'N/A')}")
            print(f"  Timestamp:   {note.get('timestamp', 'N/A')}")
            print(f"  Content:\n{note.get('content', 'N/A')}")
        print("\n--------------------------")

    except InvalidToken:
        print("Error: Incorrect password or corrupted notes file.")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")

# --- Main CLI Entry Point ---

def main():
    parser = argparse.ArgumentParser(description="A command-line tool for encrypted text notes.")
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Add command
    add_parser = subparsers.add_parser("add", help="Add a new encrypted note.")

    # View command
    view_parser = subparsers.add_parser("view", help="View all stored encrypted notes.")

    args = parser.parse_args()

    if args.command == "add":
        add_note()
    elif args.command == "view":
        view_notes()
    else:
        parser.print_help()

if __name__ == "__main__":
    main()