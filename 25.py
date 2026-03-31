import os
import json
from web3 import Web3
from solcx import compile_standard, install_solc
from eth_account import Account
from eth_account.signers.local import LocalAccount
from dotenv import load_dotenv # For environment variables

# --- Load Environment Variables ---
# This will load variables from a .env file in the same directory.
# This is crucial for securely handling your private key.
load_dotenv()

# --- Configuration ---
# Ethereum node URL (e.g., Ganache default)
NODE_URL = os.getenv("WEB3_PROVIDER_URL", "http://127.0.0.1:7545")
# Private key of the account that will deploy the contract and register identities (owner).
# IMPORTANT: In a real application, never hardcode private keys. Use environment variables
# or a secure vault. This script expects it from the .env file.
PRIVATE_KEY = os.getenv("PRIVATE_KEY") 

# --- Web3 Setup ---
w3 = Web3(Web3.HTTPProvider(NODE_URL))

def setup_web3_connection():
    """Establishes connection to the Ethereum node and sets up the deployer account."""
    if not w3.is_connected():
        raise ConnectionError(f"Failed to connect to Ethereum node at {NODE_URL}. Please ensure Ganache or your node is running.")
    print(f"✅ Connected to Ethereum node: {NODE_URL}")

    if not PRIVATE_KEY:
        raise ValueError("PRIVATE_KEY environment variable not set. Please set it to the private key of your Ethereum account (e.g., from Ganache).")

    # Get the account from the private key
    deployer_account: LocalAccount = Account.from_key(PRIVATE_KEY)
    w3.eth.default_account = deployer_account.address # Set default sender for transactions
    print(f"🔑 Using deployer account: {deployer_account.address}")
    print(f"💰 Deployer account balance: {w3.from_wei(w3.eth.get_balance(deployer_account.address), 'ether')} ETH")
    return deployer_account

# --- Solidity Contract Details ---
CONTRACT_FILE = "IdentityRegistry.sol"
CONTRACT_NAME = "IdentityRegistry"

# --- Helper Functions ---

def compile_contract():
    """Compiles the Solidity contract and returns ABI and bytecode."""
    print(f"\n⚙️ Compiling {CONTRACT_FILE}...")
    
    # Ensure solc compiler is installed. This might take a moment the first time.
    try:
        install_solc("0.8.0") # Or the specific version specified in your pragma
    except Exception as e:
        # This will catch if solc is already installed or other installation errors
        print(f"   Solc compiler (v0.8.0) check/installation complete (or already installed).")

    with open(CONTRACT_FILE, "r") as f:
        contract_source_code = f.read()

    compiled_sol = compile_standard(
        {
            "language": "Solidity",
            "sources": {CONTRACT_FILE: {"content": contract_source_code}},
            "settings": {
                "outputSelection": {
                    "*": {
                        "*": ["abi", "metadata", "evm.bytecode", "evm.bytecode.sourceMap"]
                    }
                }
            },
        },
        solc_version="0.8.0", # Must match pragma in .sol file
    )
    
    bytecode = compiled_sol["contracts"][CONTRACT_FILE][CONTRACT_NAME]["evm"]["bytecode"]["object"]
    abi = compiled_sol["contracts"][CONTRACT_FILE][CONTRACT_NAME]["abi"]
    
    print("   Contract compiled successfully.")
    return abi, bytecode

def deploy_contract(abi, bytecode, deployer_account: LocalAccount):
    """Deploys the compiled contract to the Ethereum network."""
    print("\n🚀 Deploying contract...")
    
    contract = w3.eth.contract(abi=abi, bytecode=bytecode)
    
    # Get the latest nonce for the deployer account
    nonce = w3.eth.get_transaction_count(deployer_account.address)
    
    # Build the transaction to deploy the contract
    transaction = contract.constructor().build_transaction({
        "chainId": w3.eth.chain_id,
        "gasPrice": w3.eth.gas_price,
        "from": deployer_account.address,
        "nonce": nonce,
    })
    
    # Sign the transaction with the deployer's private key
    signed_txn = w3.eth.account.sign_transaction(transaction, private_key=deployer_account.key)
    
    # Send the signed transaction
    tx_hash = w3.eth.send_raw_transaction(signed_txn.rawTransaction)
    
    # Wait for the transaction to be mined and get the receipt
    print(f"   Deployment transaction sent: {tx_hash.hex()}")
    print("   Waiting for contract deployment transaction to be mined...")
    tx_receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    
    contract_address = tx_receipt.contract_address
    print(f"✅ Contract deployed at address: {contract_address}")
    return w3.eth.contract(address=contract_address, abi=abi)

def register_identity(contract_instance, deployer_account: LocalAccount, user_address: str, identity_data: str):
    """Registers an identity for a user. Only callable by the contract owner."""
    print(f"\n📝 Registering identity for user {user_address}...")
    
    # Generate a hash for the identity data (e.g., hash of a document or unique ID)
    # In a real system, this would be a robust cryptographic hash of actual identity data.
    identity_hash = w3.keccak(text=identity_data)
    print(f"   Identity data '{identity_data}' hashed to: {identity_hash.hex()}")

    nonce = w3.eth.get_transaction_count(deployer_account.address)
    
    # Build the transaction to call the registerIdentity function
    transaction = contract_instance.functions.registerIdentity(
        Web3.to_checksum_address(user_address),
        identity_hash
    ).build_transaction({
        "chainId": w3.eth.chain_id,
        "gasPrice": w3.eth.gas_price,
        "from": deployer_account.address, # This must be the contract owner
        "nonce": nonce,
    })
    
    signed_txn = w3.eth.account.sign_transaction(transaction, private_key=deployer_account.key)
    tx_hash = w3.eth.send_raw_transaction(signed_txn.rawTransaction)
    
    print(f"   Transaction sent: {tx_hash.hex()}")
    tx_receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    
    if tx_receipt.status == 1:
        print(f"   ✅ Identity registered successfully for {user_address}.")
        # Parse event for confirmation
        for log in contract_instance.events.IdentityRegistered.get_logs(fromBlock=tx_receipt.blockNumber, toBlock=tx_receipt.blockNumber):
             if log.args.user == Web3.to_checksum_address(user_address):
                 print(f"   Event: IdentityRegistered for {log.args.user} with hash {log.args.identityHash.hex()}")
                 break
    else:
        print(f"   ❌ Failed to register identity for {user_address}. Transaction status: {tx_receipt.status}")
    
    return identity_hash

def check_identity_status(contract_instance, user_address: str):
    """Checks if an identity is registered for a user and retrieves its hash."""
    print(f"\n🔍 Checking identity registration status for {user_address}...")
    is_registered = contract_instance.functions.isIdentityRegistered(Web3.to_checksum_address(user_address)).call()
    stored_hash = contract_instance.functions.getIdentity(Web3.to_checksum_address(user_address)).call()
    
    print(f"   Is {user_address} registered? {is_registered}")
    if is_registered:
        print(f"   Stored identity hash: {stored_hash.hex()}")
    return is_registered, stored_hash

def verify_identity(contract_instance, verifier_account: LocalAccount, user_address: str, provided_identity_hash: bytes):
    """Verifies a provided identity hash against the stored one. Any account can be a verifier."""
    print(f"\n🕵️ Attempting to verify identity for {user_address} with provided hash {provided_identity_hash.hex()}...")
    
    nonce = w3.eth.get_transaction_count(verifier_account.address)
    
    # Build the transaction to call the verifyIdentity function
    transaction = contract_instance.functions.verifyIdentity(
        Web3.to_checksum_address(user_address),
        provided_identity_hash
    ).build_transaction({
        "chainId": w3.eth.chain_id,
        "gasPrice": w3.eth.gas_price,
        "from": verifier_account.address, # The account performing the verification
        "nonce": nonce,
    })
    
    signed_txn = w3.eth.account.sign_transaction(transaction, private_key=verifier_account.key)
    tx_hash = w3.eth.send_raw_transaction(signed_txn.rawTransaction)
    
    print(f"   Verification transaction sent by {verifier_account.address}: {tx_hash.hex()}")
    tx_receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    
    if tx_receipt.status == 1:
        print(f"   Verification transaction mined successfully.")
        is_valid = False
        # Check for the IdentityVerified event to confirm success
        for log in contract_instance.events.IdentityVerified.get_logs(fromBlock=tx_receipt.blockNumber, toBlock=tx_receipt.blockNumber):
            if log.args.user == Web3.to_checksum_address(user_address) and log.args.identityHash == provided_identity_hash:
                is_valid = True
                print(f"   Event: IdentityVerified for {log.args.user} by {log.args.verifier} with hash {log.args.identityHash.hex()}")
                break
        
        if is_valid:
            print(f"   ✅ Identity for {user_address} was successfully verified!")
        else:
            print(f"   ❌ Identity for {user_address} could NOT be verified (hash mismatch or not registered).")
        return is_valid
    else:
        print(f"   ❌ Verification transaction failed. Transaction status: {tx_receipt.status}")
        return False

def main():
    """Main function to run the identity verification system demo."""
    deployer_account = setup_web3_connection()

    # 1. Compile the contract
    abi, bytecode = compile_contract()

    # 2. Deploy the contract
    contract_instance = deploy_contract(abi, bytecode, deployer_account)

    # --- Demo User Data ---
    # These are example user addresses. In a real scenario, these would be actual user wallets.
    # For demonstration, we'll use a couple of addresses from Ganache's default accounts.
    # Replace these with actual addresses from your Ganache if you want to use specific ones.
    user1_address = "0x5B38Da6a701c568545dCfcB03FcB875f56beddC4" # Example address (from Ganache/Remix)
    user2_address = "0xAb8483F64d9C6d1EcF9b849Ae677dD3315835cb2" # Another example address
    unregistered_user_address = "0xCA35b7d915458EF540aDe6068dFe2F44E8fa733c" # Another example address

    # Identity data to be hashed (e.g., "John Doe, DOB 1990-01-01, ID: 12345")
    # This data would typically be provided off-chain and its hash stored.
    user1_identity_data = "John Doe, DOB 1990-01-01, ID: 12345"
    user2_identity_data = "Jane Smith, DOB 1985-05-15, ID: 67890"
    
    print("\n" + "="*70)
    print("--- Blockchain-Based Identity Verification Demo ---")
    print("="*70)

    # 3. Register identities (only the deployer_account can do this)
    print("\n--- Step 3: Registering Identities ---")
    user1_registered_hash = register_identity(contract_instance, deployer_account, user1_address, user1_identity_data)
    user2_registered_hash = register_identity(contract_instance, deployer_account, user2_address, user2_identity_data)

    # 4. Check identity status
    print("\n--- Step 4: Checking Identity Status ---")
    is_user1_registered, stored_user1_hash = check_identity_status(contract_instance, user1_address)
    is_user2_registered, stored_user2_hash = check_identity_status(contract_instance, user2_address)
    is_unregistered_user_registered, _ = check_identity_status(contract_instance, unregistered_user_address)
    
    # 5. Verify identities
    print("\n--- Step 5: Verifying Identities ---")
    
    print("\nScenario A: Attempting successful verification for User 1 (correct hash provided):")
    # Simulate a verifier (using deployer_account for simplicity) providing the correct hash
    verify_identity(contract_instance, deployer_account, user1_address, user1_registered_hash)

    print("\nScenario B: Attempting failed verification for User 1 (incorrect hash provided):")
    # Simulate a verifier providing an incorrect hash
    incorrect_hash = w3.keccak(text="John Doe, incorrect data provided by user")
    verify_identity(contract_instance, deployer_account, user1_address, incorrect_hash)

    print("\nScenario C: Attempting failed verification for an unregistered user:")
    # Simulate a verifier providing some hash for an unregistered user
    some_hash = w3.keccak(text="Some random data for an unregistered user")
    verify_identity(contract_instance, deployer_account, unregistered_user_address, some_hash)

    print("\n" + "="*70)
    print("--- Demo Complete ---")
    print("="*70)

if __name__ == "__main__":
    # Check if .env file exists. If not, create a template.
    if not os.path.exists(".env"):
        print("💡 Creating a '.env' file template for configuration.")
        print("   Please replace 'YOUR_GANACHE_PRIVATE_KEY' with a private key from your Ganache instance.")
        print("   You can find private keys in Ganache Desktop under 'Keys' or in the ganache-cli output.")
        with open(".env", "w") as f:
            f.write("WEB3_PROVIDER_URL=http://127.0.0.1:7545\n")
            f.write("PRIVATE_KEY=YOUR_GANACHE_PRIVATE_KEY\n")
        print("\n   '.env' file created. Please update it with your private key and then run the script again.")
    else:
        main()