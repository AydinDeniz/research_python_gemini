import hashlib
import json
import time
import socket
import threading
from urllib.parse import urlparse
from collections import deque # For managing peer connections in a non-blocking way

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
        """
        block_string = json.dumps({
            "index": self.index,
            "timestamp": self.timestamp,
            "transactions": self.transactions,
            "proof": self.proof,
            "previous_hash": self.previous_hash,
        }, sort_keys=True).encode()
        return hashlib.sha256(block_string).hexdigest()

    def __repr__(self):
        return (f"Block(index={self.index}, timestamp={self.timestamp}, "
                f"transactions={len(self.transactions)} trans, proof={self.proof}, "
                f"previous_hash='{self.previous_hash[:10]}...', hash='{self.hash[:10]}...')")

# --- 2. Blockchain Class ---
class Blockchain:
    """
    Manages the blockchain, including creating blocks, adding transactions,
    and handling proof-of-work.
    """
    def __init__(self):
        self.chain = []
        self.current_transactions = []
        self.nodes = set() # Set of registered network nodes (e.g., 'http://127.0.0.1:5000')

        # Create the genesis block
        self.new_block(proof=100, previous_hash='1')

    def new_block(self, proof, previous_hash=None):
        """
        Creates a new Block and adds it to the chain.
        """
        block = Block(
            index=len(self.chain) + 1,
            timestamp=time.time(),
            transactions=list(self.current_transactions), # Copy current transactions
            proof=proof,
            previous_hash=previous_hash or self.last_block.hash
        )
        self.current_transactions = [] # Reset current list of transactions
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
        return self.last_block.index + 1 # Return the index of the block that will hold this transaction

    @property
    def last_block(self):
        """
        Returns the last Block in the chain.
        """
        return self.chain[-1]

    @staticmethod
    def hash_block(block):
        """
        Hashes a Block.
        """
        block_string = json.dumps(block.__dict__, sort_keys=True).encode()
        return hashlib.sha256(block_string).hexdigest()

    def proof_of_work(self, last_proof):
        """
        Simple Proof of Work algorithm:
         - Find a number 'p' such that hash(last_proof, p) contains 4 leading zeros.
        """
        proof = 0
        while self.valid_proof(last_proof, proof) is False:
            proof += 1
        return proof

    @staticmethod
    def valid_proof(last_proof, proof):
        """
        Validates the proof: Does hash(last_proof, proof) contain 4 leading zeros?
        """
        guess = f'{last_proof}{proof}'.encode()
        guess_hash = hashlib.sha256(guess).hexdigest()
        return guess_hash[:4] == "0000"

    def valid_chain(self, chain):
        """
        Determines if a given blockchain is valid.
        """
        last_block = chain[0]
        current_index = 1

        while current_index < len(chain):
            block = chain[current_index]
            print(f'{last_block}')
            print(f'{block}')
            print("\n-----------\n")

            # Check that the hash of the block is correct
            if block.previous_hash != last_block.hash:
                return False

            # Check that the Proof of Work is correct
            if not self.valid_proof(last_block.proof, block.proof):
                return False

            last_block = block
            current_index += 1

        return True

    def resolve_conflicts(self):
        """
        This is our Consensus Algorithm, it resolves conflicts by
        replacing our chain with the longest one in the network.
        Returns True if our chain was replaced, False otherwise.
        """
        neighbours = self.nodes
        new_chain = None

        # We're only looking for chains longer than ours
        max_length = len(self.chain)

        # Grab and verify the chains from all the nodes in our network
        for node_address in neighbours:
            try:
                # In a real P2P, this would be a network request
                # For simulation, we'll assume a direct call or a pre-fetched chain
                print(f"Attempting to get chain from {node_address} (simulated)")
                # Placeholder for actual network call
                # For this simulation, we'll assume the node_address itself
                # represents a source of a potential chain.
                # In a real scenario, you'd make an HTTP GET request to the node's API.
                
                # To simulate, we'd need a mechanism for nodes to expose their chain.
                # Let's assume `node_address` here is actually a reference to another `Blockchain` instance
                # or a way to retrieve its chain data.
                # For this example, let's just make a dummy longer chain for demonstration if needed.
                
                # Simulating fetching a chain from a peer
                # This part will be handled by the Node class's P2P communication.
                # For now, let's just assume we get a chain (e.g., from a message).
                pass # This logic will be moved to the Node's communication part
            except Exception as e:
                print(f"Could not get chain from {node_address}: {e}")
                continue

        if new_chain: # If a valid, longer chain was found
            if self.valid_chain(new_chain) and len(new_chain) > max_length:
                self.chain = new_chain
                return True

        return False

# --- 3. P2P Node Simulation ---
class Node:
    """
    Represents a blockchain node that can communicate with other nodes.
    """
    def __init__(self, host, port, initial_peers=None):
        self.host = host
        self.port = port
        self.blockchain = Blockchain()
        self.peers = set(initial_peers) if initial_peers else set()
        self.pending_transactions_mempool = deque() # Use deque for thread-safe append/pop
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_thread = None
        self.running = True
        print(f"Node initialized at {self.host}:{self.port}")

    def _send_message(self, peer_host, peer_port, message_type, data):
        """Helper to send a message to a peer."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.connect((peer_host, peer_port))
                full_message = json.dumps({"type": message_type, "data": data}).encode('utf-8')
                s.sendall(full_message + b'\n') # Add newline as a simple message delimiter
                s.shutdown(socket.SHUT_WR) # Indicate no more data will be sent
                response = b""
                while True:
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    response += chunk
                if response:
                    return json.loads(response.decode('utf-8'))
        except ConnectionRefusedError:
            print(f"Peer {peer_host}:{peer_port} refused connection.")
        except Exception as e:
            print(f"Error sending message to {peer_host}:{peer_port}: {e}")
        return None

    def _broadcast_to_peers(self, message_type, data):
        """Broadcasts a message to all known peers."""
        for peer_addr in list(self.peers): # Iterate over a copy to allow modification
            try:
                peer_host, peer_port = peer_addr.split(':')
                peer_port = int(peer_port)
                self._send_message(peer_host, peer_port, message_type, data)
            except Exception as e:
                print(f"Failed to broadcast to {peer_addr}: {e}")
                # Optionally remove unresponsive peers
                # self.peers.discard(peer_addr)

    def _handle_incoming_connection(self, conn, addr):
        """Handles a single incoming connection from another node."""
        try:
            data_buffer = b""
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data_buffer += chunk
                if b'\n' in data_buffer: # Simple delimiter check
                    break
            
            if not data_buffer:
                return

            message = json.loads(data_buffer.decode('utf-8').strip())
            msg_type = message.get("type")
            msg_data = message.get("data")

            print(f"Node {self.port}: Received {msg_type} from {addr}")

            if msg_type == "NEW_BLOCK":
                # Convert dict back to Block object
                new_block_data = msg_data
                new_block = Block(
                    new_block_data['index'],
                    new_block_data['timestamp'],
                    new_block_data['transactions'],
                    new_block_data['proof'],
                    new_block_data['previous_hash']
                )

                if new_block.previous_hash == self.blockchain.last_block.hash and \
                   self.blockchain.valid_proof(self.blockchain.last_block.proof, new_block.proof):
                    self.blockchain.chain.append(new_block)
                    self.blockchain.current_transactions = [] # Clear pending transactions
                    print(f"Node {self.port}: Added new block {new_block.index} from peer.")
                    response = {"status": "success", "message": "Block accepted"}
                else:
                    # Conflict or invalid block, trigger conflict resolution
                    print(f"Node {self.port}: Received invalid or conflicting block. Resolving conflicts...")
                    self.resolve_conflicts()
                    response = {"status": "error", "message": "Block rejected, conflict resolution initiated"}
                conn.sendall(json.dumps(response).encode('utf-8'))

            elif msg_type == "NEW_TRANSACTION":
                self.pending_transactions_mempool.append(msg_data)
                print(f"Node {self.port}: Added new transaction to mempool: {msg_data}")
                response = {"status": "success", "message": "Transaction added to mempool"}
                conn.sendall(json.dumps(response).encode('utf-8'))

            elif msg_type == "GET_CHAIN":
                chain_data = [block.__dict__ for block in self.blockchain.chain]
                response = {"status": "success", "chain": chain_data}
                conn.sendall(json.dumps(response).encode('utf-8'))

            elif msg_type == "REGISTER_NODE":
                node_address = msg_data['address']
                parsed_url = urlparse(node_address)
                if parsed_url.netloc:
                    self.peers.add(parsed_url.netloc)
                    self.blockchain.nodes.add(parsed_url.netloc)
                    print(f"Node {self.port}: Registered new peer: {parsed_url.netloc}")
                    response = {"status": "success", "message": "Node registered"}
                else:
                    response = {"status": "error", "message": "Invalid node address"}
                conn.sendall(json.dumps(response).encode('utf-8'))

            else:
                response = {"status": "error", "message": "Unknown message type"}
                conn.sendall(json.dumps(response).encode('utf-8'))

        except json.JSONDecodeError:
            print(f"Node {self.port}: Received malformed JSON from {addr}")
        except Exception as e:
            print(f"Node {self.port}: Error handling connection from {addr}: {e}")
        finally:
            conn.close()

    def start_server(self):
        """Starts the server to listen for incoming connections."""
        self.server_socket.listen(5)
        print(f"Node {self.port}: Listening on {self.host}:{self.port}")
        while self.running:
            try:
                conn, addr = self.server_socket.accept()
                threading.Thread(target=self._handle_incoming_connection, args=(conn, addr)).start()
            except OSError as e:
                if self.running:
                    print(f"Node {self.port}: Server socket error: {e}")
                break # Exit loop if socket is closed intentionally
            except Exception as e:
                print(f"Node {self.port}: Error accepting connection: {e}")

    def stop_server(self):
        """Stops the server gracefully."""
        self.running = False
        self.server_socket.close()
        print(f"Node {self.port}: Server stopped.")

    def mine_block(self, miner_id="NodeX"):
        """Mines a new block and broadcasts it."""
        if not self.pending_transactions_mempool:
            print(f"Node {self.port}: No pending transactions to mine.")
            return

        # Add transactions from mempool to the block
        while self.pending_transactions_mempool:
            self.blockchain.new_transaction(
                self.pending_transactions_mempool[0]['sender'],
                self.pending_transactions_mempool[0]['recipient'],
                self.pending_transactions_mempool[0]['amount']
            )
            self.pending_transactions_mempool.popleft() # Remove from mempool

        # Add a reward transaction for the miner
        self.blockchain.new_transaction(sender="0", recipient=miner_id, amount=1)

        last_block = self.blockchain.last_block
        proof = self.blockchain.proof_of_work(last_block.proof)
        new_block = self.blockchain.new_block(proof, last_block.hash)

        print(f"Node {self.port}: New Block Mined! Index: {new_block.index}, Proof: {new_block.proof}, Hash: {new_block.hash[:10]}...")
        
        # Broadcast the new block to peers
        self._broadcast_to_peers("NEW_BLOCK", new_block.__dict__)
        return new_block

    def add_transaction(self, sender, recipient, amount):
        """Adds a new transaction to the node's mempool and broadcasts it."""
        transaction = {'sender': sender, 'recipient': recipient, 'amount': amount}
        self.pending_transactions_mempool.append(transaction)
        print(f"Node {self.port}: Transaction added to local mempool: {transaction}")
        self._broadcast_to_peers("NEW_TRANSACTION", transaction)
        return self.blockchain.last_block.index + 1

    def register_peer(self, peer_host, peer_port):
        """Registers a new peer with this node and attempts to register this node with the peer."""
        peer_address = f"{peer_host}:{peer_port}"
        self.peers.add(peer_address)
        self.blockchain.nodes.add(peer_address)
        print(f"Node {self.port}: Registered peer {peer_address}")
        
        # Also tell the new peer about this node
        self._send_message(peer_host, peer_port, "REGISTER_NODE", {"address": f"{self.host}:{self.port}"})

    def resolve_conflicts(self):
        """
        Implements the consensus algorithm to resolve conflicts.
        Queries peers for their chains and adopts the longest valid one.
        """
        longest_chain = None
        current_length = len(self.blockchain.chain)

        for peer_addr in list(self.peers):
            try:
                peer_host, peer_port = peer_addr.split(':')
                peer_port = int(peer_port)
                response = self._send_message(peer_host, peer_port, "GET_CHAIN", {})
                
                if response and response.get("status") == "success":
                    peer_chain_data = response.get("chain")
                    peer_chain = [Block(b['index'], b['timestamp'], b['transactions'], b['proof'], b['previous_hash']) for b in peer_chain_data]
                    
                    if len(peer_chain) > current_length and self.blockchain.valid_chain(peer_chain):
                        current_length = len(peer_chain)
                        longest_chain = peer_chain
                        print(f"Node {self.port}: Found a longer valid chain from {peer_addr}")
            except Exception as e:
                print(f"Node {self.port}: Error resolving conflict with {peer_addr}: {e}")

        if longest_chain:
            self.blockchain.chain = longest_chain
            print(f"Node {self.port}: Chain replaced with a longer chain.")
            return True
        print(f"Node {self.port}: Our chain is authoritative.")
        return False

    def run_node(self):
        """Main method to run the node's server in a separate thread."""
        self.server_thread = threading.Thread(target=self.start_server)
        self.server_thread.daemon = True # Allow main program to exit even if thread is running
        self.server_thread.start()

# --- 4. Simulation Example ---
if __name__ == "__main__":
    # You'll need to run this script in multiple terminal windows
    # or use a more advanced process management for a true distributed setup.
    # For a single-script simulation, we'll create nodes and interact with them.

    # --- Setup Nodes ---
    # Node 1 (Miner)
    node1 = Node('127.0.0.1', 5001)
    node1.run_node()

    # Node 2 (Peer)
    node2 = Node('127.0.0.1', 5002)
    node2.run_node()

    # Node 3 (Another Peer)
    node3 = Node('127.0.0.1', 5003)
    node3.run_node()

    time.sleep(1) # Give servers a moment to start

    # --- Register Peers ---
    print("\n--- Registering Peers ---")
    node1.register_peer('127.0.0.1', 5002)
    node1.register_peer('127.0.0.1', 5003)
    
    node2.register_peer('127.0.0.1', 5001)
    node2.register_peer('127.0.0.1', 5003)

    node3.register_peer('127.0.0.1', 5001)
    node3.register_peer('127.0.0.1', 5002)

    time.sleep(2) # Give registration messages time to propagate

    # --- Add Transactions ---
    print("\n--- Adding Transactions ---")
    node1.add_transaction("Alice", "Bob", 10)
    node2.add_transaction("Charlie", "David", 5)
    node3.add_transaction("Eve", "Frank", 12)
    node1.add_transaction("Bob", "Alice", 3)

    time.sleep(2) # Allow transactions to propagate to mempools

    # --- Mine Blocks ---
    print("\n--- Mining Blocks ---")
    print("\nNode 1 (Miner) starts mining...")
    node1.mine_block("Miner1")
    time.sleep(2) # Allow block to propagate

    print("\nNode 2 (Miner) starts mining...")
    node2.add_transaction("Gigi", "Heidi", 7) # Add another transaction to node2's mempool
    node2.mine_block("Miner2")
    time.sleep(2)

    print("\nNode 3 (Miner) starts mining...")
    node3.add_transaction("Ivan", "Judy", 20) # Add another transaction to node3's mempool
    node3.mine_block("Miner3")
    time.sleep(2)

    # --- Check Chains ---
    print("\n--- Current Chains After Mining ---")
    print(f"\nNode 1 Chain Length: {len(node1.blockchain.chain)}")
    for block in node1.blockchain.chain:
        print(f"  {block}")

    print(f"\nNode 2 Chain Length: {len(node2.blockchain.chain)}")
    for block in node2.blockchain.chain:
        print(f"  {block}")

    print(f"\nNode 3 Chain Length: {len(node3.blockchain.chain)}")
    for block in node3.blockchain.chain:
        print(f"  {block}")

    # --- Resolve Conflicts (if any) ---
    print("\n--- Resolving Conflicts ---")
    node1.resolve_conflicts()
    node2.resolve_conflicts()
    node3.resolve_conflicts()

    print("\n--- Chains After Conflict Resolution ---")
    print(f"\nNode 1 Chain Length: {len(node1.blockchain.chain)}")
    for block in node1.blockchain.chain:
        print(f"  {block}")

    print(f"\nNode 2 Chain Length: {len(node2.blockchain.chain)}")
    for block in node2.blockchain.chain:
        print(f"  {block}")

    print(f"\nNode 3 Chain Length: {len(node3.blockchain.chain)}")
    for block in node3.blockchain.chain:
        print(f"  {block}")

    # --- Stop Nodes ---
    print("\n--- Stopping Nodes ---")
    node1.stop_server()
    node2.stop_server()
    node3.stop_server()
    print("Simulation finished.")