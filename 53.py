import os
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature

def verify_document_signature(public_key_path, document_path, signature_path):
    """
    Verifies an RSA signature for a given document using a PEM public key.
    """
    try:
        # 1. Load the Public Key from a PEM file
        with open(public_key_path, "rb") as key_file:
            public_key = serialization.load_pem_public_key(
                key_file.read()
            )

        if not isinstance(public_key, rsa.RSAPublicKey):
            print("❌ Error: The provided key is not an RSA Public Key.")
            return False

        # 2. Read the Document content
        with open(document_path, "rb") as doc_file:
            document_data = doc_file.read()

        # 3. Read the Signature (binary format)
        with open(signature_path, "rb") as sig_file:
            signature = sig_file.read()

        # 4. Perform the Verification
        # We use SHA-256 and PSS padding for maximum security
        public_key.verify(
            signature,
            document_data,
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.MAX_LENGTH
            ),
            hashes.SHA256()
        )
        
        print(f"✅ Success: The signature for '{document_path}' is VALID.")
        return True

    except InvalidSignature:
        print(f"🚫 Alert: The signature for '{document_path}' is INVALID or untrusted!")
        return False
    except FileNotFoundError as e:
        print(f"📂 Error: File not found - {e.filename}")
        return False
    except Exception as e:
        print(f"⚠️ Error: A malformed input or unexpected error occurred: {e}")
        return False

# --- Example Usage ---
if __name__ == "__main__":
    # Paths to your files
    PUB_KEY = "siemens_public_key.pem"
    DOC = "project_specs.pdf"
    SIG = "project_specs.pdf.sig"

    # Run verification
    is_valid = verify_document_signature(PUB_KEY, DOC, SIG)