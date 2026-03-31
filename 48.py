# encrypted_config_reader.py
import os
import json
import base64
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend
from cryptography.exceptions import InvalidTag

class DecryptionError(Exception):
    """Custom exception for decryption failures."""
    pass

class EncryptedConfigReader:
    """
    A module to read and decrypt AES-256 GCM encrypted configuration files.
    The decryption passphrase must be provided at runtime.
    """
    def __init__(self, encrypted_file_path: str):
        """
        Initializes the reader with the path to the encrypted configuration file.

        Args:
            encrypted_file_path: The file path to the AES-256 GCM encrypted configuration.
        """
        if not os.path.exists(encrypted_file_path):
            raise FileNotFoundError(f"Encrypted configuration file not found at: {encrypted_file_path}")
        self.encrypted_file_path = encrypted_file_path

    def _derive_key(self, passphrase: str, salt: bytes) -> bytes:
        """
        Derives a 256-bit (32-byte) AES key from the passphrase and salt
        using PBKDF2HMAC with SHA256.
        """
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,  # 256-bit key
            salt=salt,
            iterations=100000, # Industry standard for security
            backend=default_backend()
        )
        return kdf.derive(passphrase.encode('utf-8'))

    def decrypt_config(self, passphrase: str) -> dict:
        """
        Reads an AES-256 GCM encrypted configuration file, decrypts it using
        the provided passphrase, and returns the configuration as a dictionary.

        Args:
            passphrase: The decryption key (passphrase) provided at runtime.

        Returns:
            A dictionary containing the decrypted configuration.

        Raises:
            DecryptionError: If decryption fails due to an incorrect passphrase,
                             corrupted file, or other cryptographic issues.
            json.JSONDecodeError: If the decrypted content is not valid JSON.
            FileNotFoundError: If the specified encrypted file does not exist.
        """
        try:
            with open(self.encrypted_file_path, 'r') as f:
                encrypted_data_json = json.load(f)

            # Decode base64 components from the JSON structure
            salt = base64.b64decode(encrypted_data_json['salt'])
            iv = base64.b64decode(encrypted_data_json['iv'])
            ciphertext = base64.b64decode(encrypted_data_json['ciphertext'])
            tag = base64.b64decode(encrypted_data_json['tag'])

            # Derive the key using the provided passphrase and the salt from the file
            key = self._derive_key(passphrase, salt)

            # Create AES GCM cipher object
            # For decryption, GCM mode takes both the IV and the authentication tag.
            cipher = Cipher(
                algorithms.AES(key),
                modes.GCM(iv, tag),
                backend=default_backend()
            )
            decryptor = cipher.decryptor()

            # Decrypt the data. The authentication tag is automatically verified by GCM mode.
            # If the tag is invalid (meaning data was tampered with or passphrase is wrong),
            # an InvalidTag exception will be raised.
            decrypted_bytes = decryptor.update(ciphertext) + decryptor.finalize()

            # Decode the decrypted bytes to a UTF-8 string and parse it as JSON
            decrypted_content = decrypted_bytes.decode('utf-8')
            config = json.loads(decrypted_content)
            return config

        except InvalidTag as e:
            # This is the most common error for incorrect passphrase or corrupted data
            raise DecryptionError("Decryption failed: Incorrect passphrase or corrupted data.") from e
        except FileNotFoundError as e:
            # Re-raise FileNotFoundError if the file wasn't found during open()
            raise DecryptionError(f"Encrypted configuration file not found: {self.encrypted_file_path}") from e
        except json.JSONDecodeError as e:
            # If the encrypted file itself isn't valid JSON, or the decrypted content isn't
            raise DecryptionError(f"Failed to parse encrypted file or decrypted content as JSON: {e}") from e
        except KeyError as e:
            # If the encrypted file is missing required JSON keys (salt, iv, ciphertext, tag)
            raise DecryptionError(f"Encrypted file is malformed; missing required component: {e}") from e
        except Exception as e:
            # Catch any other unexpected errors during the decryption process
            raise DecryptionError(f"An unexpected error occurred during decryption: {e}") from e
# encrypt_config.py
import os
import json
import base64
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend

def _derive_key(passphrase: str, salt: bytes) -> bytes:
    """
    Derives a 256-bit (32-byte) AES key from the passphrase and salt
    using PBKDF2HMAC with SHA256.
    """
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,  # 256-bit key
        salt=salt,
        iterations=100000,
        backend=default_backend()
    )
    return kdf.derive(passphrase.encode('utf-8'))

def encrypt_config_file(input_filepath: str, passphrase: str, output_filepath: str):
    """
    Encrypts a plaintext configuration file (expected to be JSON) using AES-256 GCM.

    Args:
        input_filepath: Path to the plaintext configuration file.
        passphrase: The passphrase to use for encryption. This passphrase will be
                    required for decryption.
        output_filepath: Path where the encrypted file will be saved.
    """
    if not os.path.exists(input_filepath):
        raise FileNotFoundError(f"Input configuration file not found at: {input_filepath}")

    # Read the plaintext content as bytes
    with open(input_filepath, 'rb') as f:
        plaintext = f.read()

    # Generate a random salt for key derivation (unique per encryption)
    salt = os.urandom(16) # 128-bit salt is standard for PBKDF2
    key = _derive_key(passphrase, salt)

    # Generate a random IV (Initialization Vector) for GCM mode (unique per encryption)
    iv = os.urandom(12) # 96-bit IV is recommended for GCM

    # Create AES GCM cipher object
    cipher = Cipher(
        algorithms.AES(key),
        modes.GCM(iv),
        backend=default_backend()
    )
    encryptor = cipher.encryptor()

    # Encrypt the data
    ciphertext = encryptor.update(plaintext) + encryptor.finalize()
    tag = encryptor.tag # Get the authentication tag

    # Store all components needed for decryption (salt, IV, ciphertext, tag)
    # in a JSON structure, base64-encoded for safe text representation.
    encrypted_data_json = {
        'salt': base64.b64encode(salt).decode('utf-8'),
        'iv': base64.b64encode(iv).decode('utf-8'),
        'ciphertext': base64.b64encode(ciphertext).decode('utf-8'),
        'tag': base64.b64encode(tag).decode('utf-8')
    }

    # Write the encrypted JSON to the output file
    with open(output_filepath, 'w') as f:
        json.dump(encrypted_data_json, f, indent=4)

    print(f"Configuration encrypted from '{input_filepath}' to '{output_filepath}'")

if __name__ == '__main__':
    print("--- Encrypting a sample configuration file ---")
    
    # 1. Define paths for your plaintext and encrypted config files
    plaintext_config_path = "config.json.plaintext"
    encrypted_config_path = "config.json.encrypted"

    # 2. Create a dummy plaintext config file with sensitive data
    sample_config_data = {
        "database": {
            "host": "localhost",
            "port": 5432,
            "user": "admin",
            "password": "super_secret_db_password_123!" # This is a sensitive value
        },
        "api_keys": {
            "weather_api": "abcdef1234567890", # This is also sensitive
            "google_maps": "xyz7890abc"
        },
        "log_level": "INFO",
        "feature_flags": {
            "new_ui": True,
            "beta_testing": False
        }
    }
    with open(plaintext_config_path, 'w') as f:
        json.dump(sample_config_data, f, indent=4)
    print(f"Created plaintext config: {plaintext_config_path}")

    # 3. Prompt for the encryption passphrase
    encryption_passphrase = input("Enter a strong passphrase for encryption (remember this!): ")

    try:
        # 4. Encrypt the file
        encrypt_config_file(plaintext_config_path, encryption_passphrase, encrypted_config_path)
        print(f"Encrypted config saved to: {encrypted_config_path}")
        print("\nNow you can run 'main_app.py' to decrypt and use this configuration.")
    except Exception as e:
        print(f"Error during encryption: {e}")
    finally:
        # 5. Clean up the plaintext file (important for security!)
        if os.path.exists(plaintext_config_path):
            os.remove(plaintext_config_path)
            print(f"Removed plaintext config: {plaintext_config_path}")
# main_app.py
import os
import logging
from encrypted_config_reader import EncryptedConfigReader, DecryptionError

# --- Configure Logging ---
# Set up basic logging. For production, you'd use a more sophisticated setup
# (e.g., to file, syslog, or a log management system).
# The level is set to INFO, so DEBUG messages (which might contain sensitive data
# for development purposes) will not be printed by default.
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def run_application():
    """
    Simulates a main application that loads and uses encrypted configuration.
    """
    encrypted_config_path = "config.json.encrypted"

    # Check if the encrypted config file exists
    if not os.path.exists(encrypted_config_path):
        logger.error(f"Encrypted config file not found at '{encrypted_config_path}'. "
                     "Please run 'encrypt_config.py' first to create it.")
        return

    # Initialize the EncryptedConfigReader
    reader = EncryptedConfigReader(encrypted_config_path)
    
    # --- Runtime Key Provisioning ---
    # The passphrase is provided by the user at runtime.
    # In a real production environment, this might come from:
    # - A secure environment variable (e.g., `os.getenv('CONFIG_PASSPHRASE')`)
    # - A hardware security module (HSM)
    # - A secret management service (e.g., HashiCorp Vault, AWS Secrets Manager)
    # - An interactive prompt (as shown here for demonstration)
    passphrase = input("Enter the decryption passphrase: ")

    try:
        # Attempt to decrypt the configuration
        config = reader.decrypt_config(passphrase)
        logger.info("Configuration successfully decrypted and loaded.")

        # --- Using the configuration (without logging sensitive values directly) ---
        logger.info(f"Application Log Level: {config.get('log_level', 'DEFAULT')}")
        logger.info(f"Database Host: {config.get('database', {}).get('host', 'N/A')}")
        
        # Accessing a sensitive value:
        db_password = config.get('database', {}).get('password')
        if db_password:
            # IMPORTANT: DO NOT log the full password at INFO/WARNING/ERROR levels in production!
            # Use DEBUG for development-time inspection, which is typically disabled in production.
            logger.debug(f"Database Password (for debug only): {db_password}")
            logger.info("Database password accessed securely (not logged directly at INFO level).")
            # In a real app, you would pass `db_password` to a database connection function here.
        else:
            logger.warning("Database password not found in config.")

        # Accessing another sensitive value, showing only a partial view for non-debug logs
        weather_api_key = config.get('api_keys', {}).get('weather_api')
        if weather_api_key:
            logger.info(f"Weather API Key (first 5 chars): {weather_api_key[:5]}...")
        else:
            logger.warning("Weather API Key not found in config.")

        # Example of using a non-sensitive value
        if config.get('feature_flags', {}).get('new_ui'):
            logger.info("New UI feature is enabled!")
        else:
            logger.info("New UI feature is disabled.")

        # Simulate some application logic that uses the configuration
        logger.info("Application running with loaded configuration...")
        # ... your application logic would continue here ...

    except DecryptionError as e:
        logger.error(f"Failed to decrypt configuration: {e}")
        logger.error("Please ensure the correct passphrase is provided and the encrypted file is not corrupted.")
    except Exception as e:
        logger.error(f"An unexpected error occurred during application startup: {e}", exc_info=True)

if __name__ == '__main__':
    run_application()