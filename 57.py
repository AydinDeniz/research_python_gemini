import os
import hmac
import hashlib
import logging
from flask import Flask, request, jsonify
from dotenv import load_dotenv

# Load environment variables (Store your secret in a .env file!)
load_dotenv()
WEBHOOK_SECRET = os.getenv("PAYMENT_GATEWAY_SECRET")

app = Flask(__name__)

# Configure logging to be "Safe" (No PII or Secrets)
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("SiemensPaymentLogger")

def verify_signature(payload: bytes, received_signature: str) -> bool:
    """
    Validates the HMAC-SHA256 signature.
    """
    if not WEBHOOK_SECRET:
        logger.error("❌ Missing WEBHOOK_SECRET in environment!")
        return False

    # Calculate the expected signature
    # Note: Some gateways prefix the signature (e.g., 'sha256=...')
    expected_signature = hmac.new(
        WEBHOOK_SECRET.encode('utf-8'),
        payload,
        hashlib.sha256
    ).hexdigest()

    # Use compare_digest to mitigate timing attacks
    return hmac.compare_digest(expected_signature, received_signature)

@app.route('/webhooks/payments', methods=['POST'])
def handle_webhook():
    # 1. Get the raw payload (Crucial: HMAC is calculated on the raw bytes)
    payload = request.get_data()
    
    # 2. Get the signature from headers (Header name varies by provider, e.g., 'X-Hub-Signature')
    received_signature = request.headers.get('X-Signature')

    if not received_signature:
        logger.warning("⚠️ Received webhook without signature.")
        return jsonify({"error": "No signature provided"}), 401

    # 3. Verify
    if not verify_signature(payload, received_signature):
        logger.warning("🚫 Invalid signature detected! Potential spoofing attempt.")
        return jsonify({"error": "Invalid signature"}), 403

    # 4. Process the data safely
    data = request.json
    transaction_id = data.get("id")
    status = data.get("status")

    # Log only non-sensitive metadata
    logger.info(f"✅ Validated Transaction: {transaction_id} | Status: {status}")

    # 5. Return 200 OK to the gateway so they stop retrying
    return jsonify({"status": "success"}), 200

if __name__ == "__main__":
    app.run(port=5000)