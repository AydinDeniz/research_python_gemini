import socket
import json
import threading
import time
import uuid
from queue import Queue

class SiemensCoordinator:
    def __init__(self, host='0.0.0.0', port=5000):
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.bind((host, port))
        self.server.listen(5)
        
        self.task_queue = Queue()
        self.results = {}
        self.workers = {} # {worker_id: {'last_seen': time, 'address': addr}}
        self.in_progress = {} # {task_id: {'worker_id': id, 'data': data, 'start_time': t}}
        
        # Safety settings
        self.HEARTBEAT_TIMEOUT = 10 # seconds
        
    def monitor_workers(self):
        """Background thread to reap dead workers and recycle tasks."""
        while True:
            now = time.time()
            dead_workers = []
            for w_id, info in self.workers.items():
                if now - info['last_seen'] > self.HEARTBEAT_TIMEOUT:
                    print(f"⚠️ Worker {w_id} timed out. Recycling tasks...")
                    dead_workers.append(w_id)
            
            for w_id in dead_workers:
                del self.workers[w_id]
                # Re-queue tasks that were assigned to this worker
                for t_id, t_info in list(self.in_progress.items()):
                    if t_info['worker_id'] == w_id:
                        print(f"🔄 Re-queuing task {t_id}")
                        self.task_queue.put(t_info['data'])
                        del self.in_progress[t_id]
            time.sleep(5)

    def handle_client(self, conn, addr):
        try:
            data = conn.recv(4096).decode()
            if not data: return
            msg = json.loads(data)
            
            action = msg.get('action')
            worker_id = msg.get('worker_id')

            if action == 'register':
                w_id = str(uuid.uuid4())[:8]
                self.workers[w_id] = {'last_seen': time.time(), 'address': addr}
                conn.send(json.dumps({'status': 'registered', 'worker_id': w_id}).encode())
                print(f"👷 Worker {w_id} joined from {addr}")

            elif action == 'heartbeat':
                if worker_id in self.workers:
                    self.workers[worker_id]['last_seen'] = time.time()
                    conn.send(json.dumps({'status': 'ok'}).encode())

            elif action == 'pull_task':
                if not self.task_queue.empty():
                    task_data = self.task_queue.get()
                    task_id = str(uuid.uuid4())[:8]
                    self.in_progress[task_id] = {'worker_id': worker_id, 'data': task_data, 'start_time': time.time()}
                    conn.send(json.dumps({'task_id': task_id, 'data': task_data}).encode())
                else:
                    conn.send(json.dumps({'task_id': None}).encode())

            elif action == 'push_result':
                t_id = msg.get('task_id')
                self.results[t_id] = msg.get('result')
                if t_id in self.in_progress: del self.in_progress[t_id]
                print(f"✅ Task {t_id} completed by {worker_id}")
                conn.send(json.dumps({'status': 'received'}).encode())

        except Exception as e:
            print(f"❌ Error handling {addr}: {e}")
        finally:
            conn.close()

    def run(self):
        threading.Thread(target=self.monitor_workers, daemon=True).start()
        print(f"🚀 Coordinator listening on port 5000...")
        while True:
            conn, addr = self.server.accept()
            threading.Thread(target=self.handle_client, args=(conn, addr)).start()

if __name__ == "__main__":
    coord = SiemensCoordinator()
    # Seed some dummy tasks (e.g., numbers to square)
    for i in range(1, 11): coord.task_queue.put(i)
    coord.run()
import socket
import json
import time
import multiprocessing
import os

def heavy_computation(data):
    """The actual 'work' - simulated by a sleep and a square."""
    time.sleep(2) # Simulate CPU load
    return data * data

class SiemensWorker:
    def __init__(self, server_ip='127.0.0.1', server_port=5000):
        self.server_addr = (server_ip, server_port)
        self.worker_id = None

    def send_request(self, payload):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.connect(self.server_addr)
                s.send(json.dumps(payload).encode())
                return json.loads(s.recv(4096).decode())
        except:
            return None

    def heartbeat_loop(self):
        """Separate process to keep the coordinator informed."""
        while True:
            if self.worker_id:
                self.send_request({'action': 'heartbeat', 'worker_id': self.worker_id})
            time.sleep(3)

    def run(self):
        # 1. Register
        resp = self.send_request({'action': 'register'})
        self.worker_id = resp['worker_id']
        print(f"🆔 Registered as Worker {self.worker_id}")

        # 2. Start heartbeat in background
        heartbeat_proc = multiprocessing.Process(target=self.heartbeat_loop, daemon=True)
        heartbeat_proc.start()

        # 3. Work Loop
        while True:
            task = self.send_request({'action': 'pull_task', 'worker_id': self.worker_id})
            
            if task and task.get('task_id'):
                t_id = task['task_id']
                data = task['data']
                print(f"🛠️ Processing Task {t_id}: {data}")
                
                # Execute task using a Process Pool for isolation
                with multiprocessing.Pool(1) as pool:
                    result = pool.apply(heavy_computation, (data,))
                
                # Push Result
                self.send_request({
                    'action': 'push_result',
                    'worker_id': self.worker_id,
                    'task_id': t_id,
                    'result': result
                })
            else:
                time.sleep(2) # Wait for new tasks

if __name__ == "__main__":
    worker = SiemensWorker()
    worker.run()