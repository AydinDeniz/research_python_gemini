import hashlib
import json
import time
import socket
import threading
from urllib.parse import urlparse
from collections import deque # For managing peer connections in a non-blocking way
import sys # For sys.exit in case of critical errors or controlled shutdown

# --- 1. Block Class ---
class Block:
    """
    Represents a single block in the blockchain.
    """
    def __init__(self, index, timestamp, transactions, proof, previous_hash):
        self.index = index
        self.timestamp = timestamp
        self.transactions = transactions
        self.proof = proof
        self.previous_hash = previous_hash
        self.hash = self.compute_hash()

    def compute_hash(self):
        """
        Computes the SHA-256 hash of the block's contents.
        Transactions are sorted to ensure a consistent hash.
        """
        # Sorting transactions is crucial for deterministic block hashing across nodes.
        # In a real blockchain, transactions would have unique IDs and be sorted by those.
        sorted_transactions = sorted(self.transactions, key=lambda x: json.dumps(x, sort_keys=True))

        block_string = json.dumps({
            "index": self.index,
            "timestamp": self.timestamp,
            "transactions": sorted_transactions,
            "proof": self.proof,
            "previous_hash": self.previous_hash,
        }, sort_keys=True).encode()
        return hashlib.sha256(block_string).hexdigest()

    def __repr__(self):
        """String representation of a Block for easy debugging."""
        return (f"Block(index={self.index}, timestamp={self.timestamp:.2f}, "
                f"transactions={len(self.transactions)} trans, proof={self.proof}, "
                f"previous_hash='{self.previous_hash[:10]}...', hash='{self.hash[:10]}...')")

    def to_dict(self):
        """Converts the block to a dictionary for JSON serialization."""
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "transactions": self.transactions,
            "proof": self.proof,
            "previous_hash": self.previous_hash,
            "hash": self.hash # Include the computed hash
        }

    @staticmethod
    def from_dict(block_dict):
        """Creates a Block object from a dictionary."""
        # Note: The hash is recomputed during init, so we don't pass it directly
        return Block(
            block_dict['index'],
            block_dict['timestamp'],
            block_dict['transactions'],
            block_dict['proof'],
            block_dict['previous_hash']
        )

# --- 2. Blockchain Class ---
class Blockchain:
    """
    Manages the blockchain, including creating blocks, adding transactions,
    and handling proof-of-work.
    """
    def __init__(self):
        self.chain = []
        self.current_transactions = [] # Transactions waiting to be included in the next block
        self.nodes = set() # Set of registered network node addresses (e.g., '127.0.0.1:5000')

        # Create the genesis block (the first block in the chain)
        self.new_block(proof=100, previous_hash='1')
        print("Genesis Block created.")

    def new_block(self, proof, previous_hash=None):
        """
        Creates a new Block and adds it to the chain.
        """
        block = Block(
            index=len(self.chain) + 1,
            timestamp=time.time(),
            transactions=list(self.current_transactions), # Take a copy of current transactions
            proof=proof,
            previous_hash=previous_hash or self.last_block.hash # Link to the previous block
        )
        self.current_transactions = [] # Reset transactions after they're added to a block
        self.chain.append(block)
        return block

    def new_transaction(self, sender, recipient, amount):
        """
        Adds a new transaction to the list of transactions that will be
        included in the next mined Block.
        """
        self.current_transactions.append({
            'sender': sender,
            'recipient': recipient,
            'amount': amount,
        })
        # Return the index of the block that will hold this transaction
        return self.last_block.index + 1

    @property
    def last_block(self):
        """
        Returns the last Block in the chain.
        """
        return self.chain[-1]

    def proof_of_work(self, last_proof):
        """
        Simple Proof of Work algorithm:
         - Find a number 'p' such that hash(last_proof, p) contains 4 leading zeros.
         - This simulates the computational effort required to mine a block.
        """
        proof = 0
        while self.valid_proof(last_proof, proof) is False:
            proof += 1
        return proof

    @staticmethod
    def valid_proof(last_proof, proof):
        """
        Validates the proof: Does hash(last_proof, proof) contain 4 leading zeros?
        The 'difficulty' is determined by the number of leading zeros required.
        """
        guess = f'{last_proof}{proof}'.encode()
        guess_hash = hashlib.sha256(guess).hexdigest()
        return guess_hash[:4] == "0000" # Difficulty: 4 leading zeros

    def valid_chain(self, chain):
        """
        Determines if a given blockchain is valid by checking each block's integrity.
        """
        if not chain: # An empty chain is not valid (genesis block is always present)
            return False

        last_block_obj = chain[0]
        current_index = 1

        while current_index < len(chain):
            block_obj = chain[current_index]
            # print(f'Validating block {block_obj.index}...') # Uncomment for detailed validation logs

            # 1. Check that the previous_hash link is correct
            if block_obj.previous_hash != last_block_obj.hash:
                print(f"Chain invalid: Block {block_obj.index} previous_hash mismatch.")
                return False

            # 2. Check that the Proof of Work is correct for this block
            # The proof of work for block N is based on the proof of block N-1
            if not self.valid_proof(last_block_obj.proof, block_obj.proof):
                print(f"Chain invalid: Block {block_obj.index} PoW invalid.")
                return False
            
            # 3. Recompute the current block's hash to ensure its integrity
            if block_obj.hash != block_obj.compute_hash():
                print(f"Chain invalid: Block {block_obj.index} hash mismatch after recomputation.")
                return False

            last_block_obj = block_obj
            current_index += 1

        return True

    def resolve_conflicts(self, get_chain_func):
        """
        This is our Consensus Algorithm, it resolves conflicts by
        replacing our chain with the longest valid one in the network.
        `get_chain_func` is a callback provided by the Node to fetch a chain from a peer.
        Returns True if our chain was replaced, False otherwise.
        """
        neighbours = list(self.nodes) # Convert set to list for iteration
        new_chain = None

        # We're only looking for chains longer than ours
        max_length = len(self.chain)

        print(f"Resolving conflicts. Current chain length: {max_length}")

        # Grab and verify the chains from all the nodes in our network
        for node_address in neighbours:
            try:
                print(f"Querying chain from peer: {node_address}")
                # Use the provided callback to get the chain (as dicts) from the peer
                peer_chain_data = get_chain_func(node_address)
                
                if peer_chain_data:
                    # Convert dicts back to Block objects for validation
                    peer_chain = [Block.from_dict(b) for b in peer_chain_data]
                    
                    if len(peer_chain) > max_length and self.valid_chain(peer_chain):
                        max_length = len(peer_chain)
                        new_chain = peer_chain
                        print(f"Found a longer and valid chain from {node_address} (length: {max_length})")
                else:
                    print(f"Could not retrieve chain from {node_address}")

            except Exception as e:
                print(f"Error resolving conflict with {node_address}: {e}")
                continue

        if new_chain: # If a valid, longer chain was found
            self.chain = new_chain
            print(f"Our chain was replaced by a longer one (new length: {len(self.chain)}).")
            return True
        
        print("Our chain is authoritative (no longer valid chain found).")
        return False

# --- 3. P2P Node Simulation ---
class Node:
    """
    Represents a blockchain node that can communicate with other nodes.
    """
    def __init__(self, host, port, initial_peers=None):
        self.host = host
        self.port = port
        self.address = f"{host}:{port}" # Unique identifier for this node
        self.blockchain = Blockchain()
        self.peers = set(initial_peers) if initial_peers else set() # Addresses of known peers
        self.pending_transactions_mempool = deque() # Use deque for thread-safe append/pop of transactions
        
        # Setup socket server for incoming connections
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        
        self.server_thread = None
        self.running = True # Flag to control server thread lifecycle
        self.lock = threading.Lock() # Lock for critical sections (e.g., updating blockchain, mempool)
        print(f"Node initialized at {self.address}")

    def _send_message(self, peer_host, peer_port, message_type, data):
        """Helper to send a JSON message to a peer and receive a JSON response."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(5) # Set a timeout for connection and data transfer
                s.connect((peer_host, peer_port))
                full_message = json.dumps({"type": message_type, "data": data}).encode('utf-8')
                s.sendall(full_message + b'\n') # Add newline as a simple message delimiter
                
                # Receive response
                response_buffer = b""
                while True:
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    response_buffer += chunk
                    if b'\n' in response_buffer: # Assuming response also ends with newline
                        break
                
                if response_buffer:
                    return json.loads(response_buffer.decode('utf-8').strip())
        except (ConnectionRefusedError, socket.timeout):
            print(f"Node {self.port}: Peer {peer_host}:{peer_port} is unresponsive or refused connection.")
        except json.JSONDecodeError:
            print(f"Node {self.port}: Malformed JSON response from {peer_host}:{peer_port}.")
        except Exception as e:
            print(f"Node {self.port}: Error sending/receiving message to {peer_host}:{peer_port}: {e}")
        return None

    def _broadcast_to_peers(self, message_type, data, exclude_peer=None):
        """Broadcasts a message to all known peers, excluding a specific one if needed."""
        for peer_addr in list(self.peers): # Iterate over a copy to allow modification if needed
            if peer_addr == exclude_peer:
                continue
            try:
                peer_host, peer_port = peer_addr.split(':')
                peer_port = int(peer_port)
                self._send_message(peer_host, peer_port, message_type, data)
            except Exception as e:
                print(f"Node {self.port}: Failed to broadcast to {peer_addr}: {e}")
                # In a real system, you might remove unresponsive peers here.

    def _handle_incoming_connection(self, conn, addr):
        """Handles a single incoming connection from another node."""
        peer_address_str = f"{addr[0]}:{addr[1]}"
        try:
            conn.settimeout(10) # Timeout for receiving data from this connection
            data_buffer = b""
            while True:
                chunk = conn.recv(44096) # Increased buffer size for potentially large chain data
                if not chunk:
                    break
                data_buffer += chunk
                if b'\n' in data_buffer: # Simple message delimiter
                    break
            
            if not data_buffer:
                return

            message = json.loads(data_buffer.decode('utf-8').strip())
            msg_type = message.get("type")
            msg_data = message.get("data")

            print(f"Node {self.port}: Received '{msg_type}' from {peer_address_str}")

            response_payload = {"status": "error", "message": "Unhandled message type"}

            with self.lock: # Protect shared blockchain and mempool resources during updates
                if msg_type == "NEW_BLOCK":
                    new_block_dict = msg_data
                    new_block = Block.from_dict(new_block_dict)

                    # Basic validation before considering adding the block
                    if new_block.index == self.blockchain.last_block.index + 1 and \
                       new_block.previous_hash == self.blockchain.last_block.hash and \
                       self.blockchain.valid_proof(self.blockchain.last_block.proof, new_block.proof) and \
                       new_block.hash == new_block.compute_hash(): # Re-verify hash integrity
                        
                        self.blockchain.chain.append(new_block)
                        # Remove transactions from mempool that are now included in the new block
                        transactions_in_block = {json.dumps(t, sort_keys=True) for t in new_block.transactions}
                        new_mempool = deque()
                        while self.pending_transactions_mempool:
                            tx = self.pending_transactions_mempool.popleft()
                            if json.dumps(tx, sort_keys=True) not in transactions_in_block:
                                new_mempool.append(tx)
                        self.pending_transactions_mempool = new_mempool

                        print(f"Node {self.port}: Added new block {new_block.index} from peer {peer_address_str}.")
                        response_payload = {"status": "success", "message": "Block accepted"}
                        # Rebroadcast this new block to other peers to help propagate it
                        self._broadcast_to_peers("NEW_BLOCK", new_block.to_dict(), exclude_peer=peer_address_str)
                    else:
                        # If the block is invalid or causes a conflict (e.g., different chain length)
                        print(f"Node {self.port}: Received invalid or conflicting block {new_block.index} from {peer_address_str}. Initiating conflict resolution...")
                        self.resolve_conflicts() # Try to sync with the longest valid chain
                        response_payload = {"status": "error", "message": "Block rejected, conflict resolution initiated"}

                elif msg_type == "NEW_TRANSACTION":
                    # Check if transaction already exists in mempool or in current_transactions
                    tx_json = json.dumps(msg_data, sort_keys=True)
                    mempool_tx_jsons = {json.dumps(t, sort_keys=True) for t in self.pending_transactions_mempool}
                    current_tx_jsons = {json.dumps(t, sort_keys=True) for t in self.blockchain.current_transactions}

                    if tx_json not in mempool_tx_jsons and tx_json not in current_tx_jsons:
                        self.pending_transactions_mempool.append(msg_data)
                        print(f"Node {self.port}: Added new transaction to mempool: {msg_data}")
                        response_payload = {"status": "success", "message": "Transaction added to mempool"}
                        # Rebroadcast to other peers if it's new to us
                        self._broadcast_to_peers("NEW_TRANSACTION", msg_data, exclude_peer=peer_address_str)
                    else:
                        print(f"Node {self.port}: Received duplicate transaction: {msg_data}")
                        response_payload = {"status": "info", "message": "Transaction already in mempool"}

                elif msg_type == "GET_CHAIN":
                    # A peer requested our chain, send it as a list of block dictionaries
                    chain_data = [block.to_dict() for block in self.blockchain.chain]
                    response_payload = {"status": "success", "chain": chain_data}

                elif msg_type == "REGISTER_NODE":
                    node_address = msg_data.get('address')
                    if node_address and node_address != self.address: # Don't register self as a peer
                        self.peers.add(node_address)
                        self.blockchain.nodes.add(node_address) # Keep blockchain's node list in sync
                        print(f"Node {self.port}: Registered new peer: {node_address}")
                        response_payload = {"status": "success", "message": "Node registered"}
                    else:
                        response_payload = {"status": "error", "message": "Invalid or self node address"}

                elif msg_type == "GET_PEERS":
                    # A peer requested our list of known peers
                    response_payload = {"status": "success", "peers": list(self.peers)}

                else:
                    print(f"Node {self.port}: Unknown message type '{msg_type}' from {peer_address_str}")

            conn.sendall(json.dumps(response_payload).encode('utf-8') + b'\n')

        except json.JSONDecodeError:
            print(f"Node {self.port}: Received malformed JSON from {peer_address_str}")
        except socket.timeout:
            print(f"Node {self.port}: Connection timeout with {peer_address_str}.")
        except Exception as e:
            print(f"Node {self.port}: Error handling connection from {peer_address_str}: {e}")
        finally:
            conn.close()

    def start_server(self):
        """Starts the server to listen for incoming connections in a loop."""
        self.server_socket.listen(5) # Allow up to 5 pending connections
        print(f"Node {self.port}: Listening on {self.host}:{self.port}")
        while self.running:
            try:
                conn, addr = self.server_socket.accept()
                # Handle each incoming connection in a new thread
                threading.Thread(target=self._handle_incoming_connection, args=(conn, addr)).start()
            except OSError as e:
                if self.running: # Only print error if server wasn't intentionally stopped
                    print(f"Node {self.port}: Server socket error: {e}")
                break # Exit loop if socket is closed (e.g., during shutdown)
            except Exception as e:
                print(f"Node {self.port}: Error accepting connection: {e}")

    def stop_server(self):
        """Stops the server gracefully."""
        self.running = False
        try:
            # Attempt to unblock accept() call and close socket
            self.server_socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass # Socket might already be closed or not connected
        self.server_socket.close()
        print(f"Node {self.port}: Server stopped.")
        if self.server_thread and self.server_thread.is_alive():
            self.server_thread.join(timeout=1) # Give the thread a moment to finish
            if self.server_thread.is_alive():
                print(f"Node {self.port}: Server thread did not terminate gracefully.")

    def mine_block(self, miner_id="anonymous_miner"):
        """Mines a new block, adds a reward, and broadcasts it to peers."""
        with self.lock: # Ensure exclusive access during the mining process
            if not self.pending_transactions_mempool and not self.blockchain.current_transactions:
                print(f"Node {self.port}: No pending transactions to mine.")
                return None

            # Move transactions from mempool to current_transactions for the new block
            while self.pending_transactions_mempool:
                tx = self.pending_transactions_mempool.popleft()
                self.blockchain.new_transaction(tx['sender'], tx['recipient'], tx['amount'])

            # Add a reward transaction for the miner
            self.blockchain.new_transaction(sender="0", recipient=miner_id, amount=1)

            last_block = self.blockchain.last_block
            proof = self.blockchain.proof_of_work(last_block.proof)
            new_block = self.blockchain.new_block(proof, last_block.hash)

            print(f"Node {self.port}: New Block Mined! Index: {new_block.index}, Proof: {new_block.proof}, Hash: {new_block.hash[:10]}...")
            
            # Broadcast the new block to all known peers
            self._broadcast_to_peers("NEW_BLOCK", new_block.to_dict())
            return new_block

    def add_transaction(self, sender, recipient, amount):
        """Adds a new transaction to the node's mempool and broadcasts it."""
        transaction = {'sender': sender, 'recipient': recipient, 'amount': amount}
        with self.lock:
            # Check for duplicates before adding to mempool
            tx_json = json.dumps(transaction, sort_keys=True)
            mempool_tx_jsons = {json.dumps(t, sort_keys=True) for t in self.pending_transactions_mempool}
            current_tx_jsons = {json.dumps(t, sort_keys=True) for t in self.blockchain.current_transactions}
            if tx_json not in mempool_tx_jsons and tx_json not in current_tx_jsons:
                self.pending_transactions_mempool.append(transaction)
                print(f"Node {self.port}: Transaction added to local mempool: {transaction}")
                self._broadcast_to_peers("NEW_TRANSACTION", transaction) # Broadcast to peers
                return self.blockchain.last_block.index + 1
            else:
                print(f"Node {self.port}: Duplicate transaction not added: {transaction}")
                return None

    def register_peer(self, peer_host, peer_port):
        """Registers a new peer with this node and attempts to register this node with the peer."""
        peer_address = f"{peer_host}:{peer_port}"
        if peer_address == self.address:
            print(f"Node {self.port}: Cannot register self as a peer.")
            return

        with self.lock:
            if peer_address not in self.peers:
                self.peers.add(peer_address)
                self.blockchain.nodes.add(peer_address) # Keep blockchain's node list in sync
                print(f"Node {self.port}: Added peer {peer_address} to local list.")
                
                # Also tell the new peer about this node so it can register us back
                response = self._send_message(peer_host, peer_port, "REGISTER_NODE", {"address": self.address})
                if response and response.get("status") == "success":
                    print(f"Node {self.port}: Successfully registered with peer {peer_address}.")
                else:
                    print(f"Node {self.port}: Failed to register with peer {peer_address}.")
            else:
                print(f"Node {self.port}: Peer {peer_address} already registered.")

    def _get_chain_from_peer(self, peer_address):
        """Helper function for resolve_conflicts to fetch chain from a specific peer."""
        peer_host, peer_port = peer_address.split(':')
        peer_port = int(peer_port)
        response = self._send_message(peer_host, peer_port, "GET_CHAIN", {})
        if response and response.get("status") == "success":
            return response.get("chain")
        return None

    def resolve_conflicts(self):
        """
        Implements the consensus algorithm to resolve conflicts.
        Queries peers for their chains and adopts the longest valid one.
        """
        with self.lock: # Ensure exclusive access during conflict resolution
            return self.blockchain.resolve_conflicts(self._get_chain_from_peer)

    def run_node(self):
        """Starts the node's server in a separate daemon thread."""
        self.server_thread = threading.Thread(target=self.start_server)
        self.server_thread.daemon = True # Allows main program to exit even if thread is running
        self.server_thread.start()

# --- 4. Simulation Example ---
if __name__ == "__main__":
    # To see the full distributed effect, you'd typically run this script
    # in multiple terminal windows, each with a different port.
    # For this single-script simulation, we'll create multiple Node objects
    # and interact with them sequentially, but their servers run concurrently.

    # --- Setup Nodes ---
    # Create three nodes, each running on a different port on localhost
    node1 = Node('127.0.0.1', 5001)
    node1.run_node()

    node2 = Node('127.0.0.1', 5002)
    node2.run_node()

    node3 = Node('127.0.0.1', 5003)
    node3.run_node()

    time.sleep(1) # Give the node servers a moment to start up

    # --- Register Peers ---
    print("\n--- Registering Peers ---")
    # Each node needs to know about other nodes in the network
    node1.register_peer('127.0.0.1', 5002)
    node1.register_peer('127.0.0.1', 5003)
    
    node2.register_peer('127.0.0.1', 5001)
    node2.register_peer('127.0.0.1', 5003)

    node3.register_peer('127.0.0.1', 5001)
    node3.register_peer('127.0.0.1', 5002)

    time.sleep(2) # Allow registration messages to propagate across the network

    # --- Add Transactions ---
    print("\n--- Adding Transactions ---")
    # Transactions are added to a node's mempool and broadcast to peers
    node1.add_transaction("Alice", "Bob", 10)
    node2.add_transaction("Charlie", "David", 5)
    node3.add_transaction("Eve", "Frank", 12)
    node1.add_transaction("Bob", "Alice", 3)
    node2.add_transaction("Alice", "Charlie", 2) # Another transaction

    time.sleep(2) # Allow transactions to propagate to all mempools

    # --- Mine Blocks ---
    print("\n--- Mining Blocks ---")
    # Different nodes mine blocks, competing to find the next proof-of-work
    print("\nNode 1 (Miner) starts mining...")
    node1.mine_block("Miner1")
    time.sleep(2) # Allow the newly mined block to propagate

    print("\nNode 2 (Miner) starts mining...")
    # Add another transaction to node2's mempool before mining to ensure it has something
    node2.add_transaction("Gigi", "Heidi", 7) 
    node2.mine_block("Miner2")
    time.sleep(2)

    print("\nNode 3 (Miner) starts mining...")
    # Add another transaction to node3's mempool before mining
    node3.add_transaction("Ivan", "Judy", 20) 
    node3.mine_block("Miner3")
    time.sleep(2)

    # --- Check Chains ---
    print("\n--- Current Chains After Mining ---")
    # Observe the state of each node's blockchain
    print(f"\nNode 1 Chain Length: {len(node1.blockchain.chain)}")
    for block in node1.blockchain.chain:
        print(f"  {block}")

    print(f"\nNode 2 Chain Length: {len(node2.blockchain.chain)}")
    for block in node2.blockchain.chain:
        print(f"  {block}")

    print(f"\nNode 3 Chain Length: {len(node3.blockchain.chain)}")
    for block in node3.blockchain.chain:
        print(f"  {block}")

    # --- Resolve Conflicts (Consensus) ---
    # This step is crucial to synchronize chains if different nodes mined at similar times
    # or if one node missed a block. Each node will try to adopt the longest valid chain.
    print("\n--- Resolving Conflicts ---")
    node1.resolve_conflicts()
    node2.resolve_conflicts()
    node3.resolve_conflicts()

    print("\n--- Chains After Conflict Resolution ---")
    # After conflict resolution, all chains should ideally be consistent
    print(f"\nNode 1 Chain Length: {len(node1.blockchain.chain)}")
    for block in node1.blockchain.chain:
        print(f"  {block}")

    print(f"\nNode 2 Chain Length: {len(node2.blockchain.chain)}")
    for block in node2.blockchain.chain:
        print(f"  {block}")

    print(f"\nNode 3 Chain Length: {len(node3.blockchain.chain)}")
    for block in node3.blockchain.chain:
        print(f"  {block}")

    # --- Final check: all chains should be the same length and content ---
    print("\n--- Final Chain Comparison ---")
    chain1_hashes = [b.hash for b in node1.blockchain.chain]
    chain2_hashes = [b.hash for b in node2.blockchain.chain]
    chain3_hashes = [b.hash for b in node3.blockchain.chain]

    if chain1_hashes == chain2_hashes == chain3_hashes:
        print("All node chains are synchronized and identical! The blockchain is consistent.")
    else:
        print("Chains are NOT fully synchronized. There might be lingering conflicts or timing issues.")
        print(f"Node 1 hashes: {chain1_hashes}")
        print(f"Node 2 hashes: {chain2_hashes}")
        print(f"Node 3 hashes: {chain3_hashes}")


    # --- Stop Nodes ---
    print("\n--- Stopping Nodes ---")
    node1.stop_server()
    node2.stop_server()
    node3.stop_server()
    print("Simulation finished. You can now analyze the output logs.")