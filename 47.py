# app.py
import os
import uuid
import json
import subprocess
from datetime import datetime
from flask import Flask, request, jsonify, render_template_string

# --- Configuration ---
UPLOAD_DIR = 'code_snippets' # Directory to temporarily store worker input
RESULTS_DIR = 'task_results' # Directory to store worker output
WORKER_SCRIPT = 'worker.py'  # Name of the worker script
DEFAULT_TIME_LIMIT = 10      # Default time limit in seconds
DEFAULT_MEMORY_LIMIT = 256   # Default memory limit in MB

app = Flask(__name__)

# Ensure directories exist
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(RESULTS_DIR, exist_ok=True)

# In-memory storage for task metadata (NOT persistent across app restarts)
# In a real app, use Redis or a database.
tasks = {} # task_id -> {status, code, time_limit, memory_limit, stdout, stderr, result, error, start_time, end_time}

# --- Routes ---

@app.route('/')
def index():
    """
    Provides a simple HTML interface for submitting code and checking status.
    """
    return render_template_string("""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Code Execution Service</title>
        <style>
            body { font-family: sans-serif; margin: 20px; background-color: #f4f4f4; }
            .container { max-width: 800px; margin: auto; background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
            textarea { width: 100%; height: 150px; margin-bottom: 10px; padding: 10px; border: 1px solid #ddd; border-radius: 4px; }
            input[type="number"] { width: 100px; padding: 8px; border: 1px solid #ddd; border-radius: 4px; }
            button { padding: 10px 15px; background-color: #007bff; color: white; border: none; border-radius: 4px; cursor: pointer; }
            button:hover { background-color: #0056b3; }
            pre { background-color: #eee; padding: 10px; border-radius: 4px; overflow-x: auto; }
            .task-status { margin-top: 20px; padding: 15px; border: 1px solid #ccc; border-radius: 4px; background-color: #e9e9e9; }
            .success { color: green; } .error { color: red; } .timeout { color: orange; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>Code Execution Service</h1>
            <p>Submit Python code snippets for background execution with time and memory limits.</p>

            <h2>Submit Code</h2>
            <form id="submitForm">
                <label for="code">Python Code:</label><br>
                <textarea id="code" name="code">print("Hello from the worker!")
result = 10 + 20</textarea><br>
                <label for="time_limit">Time Limit (seconds):</label>
                <input type="number" id="time_limit" name="time_limit" value="{{ DEFAULT_TIME_LIMIT }}"><br><br>
                <label for="memory_limit">Memory Limit (MB):</label>
                <input type="number" id="memory_limit" name="memory_limit" value="{{ DEFAULT_MEMORY_LIMIT }}"><br><br>
                <button type="submit">Submit Code</button>
            </form>

            <h2 style="margin-top: 30px;">Task Status</h2>
            <p>Enter Task ID to check status:</p>
            <input type="text" id="taskIdInput" placeholder="Enter Task ID" style="width: 300px; padding: 8px; border: 1px solid #ddd; border-radius: 4px;">
            <button onclick="checkStatus()">Check Status</button>
            <div id="statusOutput" class="task-status" style="display: none;"></div>
        </div>

        <script>
            document.getElementById('submitForm').addEventListener('submit', async function(event) {
                event.preventDefault();
                const code = document.getElementById('code').value;
                const time_limit = parseInt(document.getElementById('time_limit').value);
                const memory_limit = parseInt(document.getElementById('memory_limit').value);

                const response = await fetch('/submit', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ code, time_limit, memory_limit })
                });
                const data = await response.json();
                alert('Task Submitted! Task ID: ' + data.task_id + '\\nStatus: ' + data.status);
                document.getElementById('taskIdInput').value = data.task_id;
                checkStatus();
            });

            async function checkStatus() {
                const taskId = document.getElementById('taskIdInput').value;
                if (!taskId) {
                    alert('Please enter a Task ID.');
                    return;
                }

                const response = await fetch('/status/' + taskId);
                const data = await response.json();
                const statusOutput = document.getElementById('statusOutput');
                statusOutput.style.display = 'block';
                statusOutput.innerHTML = '<h3>Task ID: ' + taskId + '</h3>';
                
                let statusClass = '';
                if (data.status === 'COMPLETED') statusClass = 'success';
                else if (data.status === 'ERROR' || data.status.includes('FAILED')) statusClass = 'error';
                else if (data.status === 'TIMEOUT' || data.status === 'MEMORY_LIMIT_EXCEEDED') statusClass = 'timeout';

                statusOutput.innerHTML += '<p>Status: <strong class="' + statusClass + '">' + data.status + '</strong></p>';
                if (data.error) {
                    statusOutput.innerHTML += '<p>Error: <pre class="error">' + data.error + '</pre></p>';
                }
                if (data.stdout) {
                    statusOutput.innerHTML += '<p>Stdout: <pre>' + data.stdout + '</pre></p>';
                }
                if (data.stderr) {
                    statusOutput.innerHTML += '<p>Stderr: <pre class="error">' + data.stderr + '</pre></p>';
                }
                if (data.result !== undefined && data.result !== null) {
                    statusOutput.innerHTML += '<p>Result: <pre>' + JSON.stringify(data.result, null, 2) + '</pre></p>';
                }
                statusOutput.innerHTML += '<p>Start Time: ' + (data.start_time || 'N/A') + '</p>';
                statusOutput.innerHTML += '<p>End Time: ' + (data.end_time || 'N/A') + '</p>';
                statusOutput.innerHTML += '<p>Time Limit: ' + (data.time_limit || 'N/A') + 's</p>';
                statusOutput.innerHTML += '<p>Memory Limit: ' + (data.memory_limit || 'N/A') + 'MB</p>';
            }
        </script>
    </body>
    </html>
    """, DEFAULT_TIME_LIMIT=DEFAULT_TIME_LIMIT, DEFAULT_MEMORY_LIMIT=DEFAULT_MEMORY_LIMIT)

@app.route('/submit', methods=['POST'])
def submit_code():
    """
    Receives code snippet, creates a task, and spawns a worker process.
    """
    data = request.get_json()
    if not data or 'code' not in data:
        return jsonify({"error": "Missing 'code' in request body"}), 400

    code = data['code']
    time_limit = data.get('time_limit', DEFAULT_TIME_LIMIT)
    memory_limit = data.get('memory_limit', DEFAULT_MEMORY_LIMIT)

    task_id = str(uuid.uuid4())
    
    # Store initial task details (will be updated by worker)
    tasks[task_id] = {
        'status': 'PENDING',
        'code': code,
        'time_limit': time_limit,
        'memory_limit': memory_limit,
        'stdout': '',
        'stderr': '',
        'result': None,
        'error': None,
        'start_time': datetime.now().isoformat(),
        'end_time': None
    }

    # Write the task details to a file for the worker process to read
    task_input_file_path = os.path.join(UPLOAD_DIR, f'{task_id}.json')
    with open(task_input_file_path, 'w') as f:
        json.dump(tasks[task_id], f)

    # Start the worker process in the background
    try:
        # Pass task_id, input file path, and results directory to the worker
        subprocess.Popen(
            ['python', WORKER_SCRIPT, task_id, task_input_file_path, RESULTS_DIR],
            # Detach the child process's stdout/stderr from the parent's
            # This prevents worker output from mixing with Flask's console output.
            # For debugging, you might temporarily remove these.
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True # Close file descriptors in child process
        )
        tasks[task_id]['status'] = 'QUEUED' # Update status after successful Popen
    except Exception as e:
        tasks[task_id]['status'] = 'FAILED_TO_START_WORKER'
        tasks[task_id]['error'] = str(e)
        app.logger.error(f"Failed to start worker for task {task_id}: {e}")
        return jsonify({"task_id": task_id, "status": "FAILED_TO_START_WORKER", "error": str(e)}), 500

    return jsonify({"task_id": task_id, "status": "QUEUED"}), 202 # 202 Accepted

@app.route('/status/<task_id>', methods=['GET'])
def get_task_status(task_id):
    """
    Retrieves the status and results of a submitted task.
    """
    task_info = tasks.get(task_id)
    if not task_info:
        return jsonify({"error": "Task not found"}), 404

    # Try to load the latest results from the worker's output file
    result_file_path = os.path.join(RESULTS_DIR, f'{task_id}.json')
    if os.path.exists(result_file_path):
        try:
            with open(result_file_path, 'r') as f:
                worker_result = json.load(f)
                # Update our in-memory task info with the worker's final status
                task_info.update(worker_result)
        except json.JSONDecodeError:
            task_info['status'] = 'RESULT_FILE_CORRUPTED'
            task_info['error'] = 'Worker result file is corrupted or incomplete.'
        except Exception as e:
            task_info['status'] = 'RESULT_READ_ERROR'
            task_info['error'] = f'Error reading worker result: {e}'
    
    # Return a copy to prevent external modification of the internal state
    return jsonify(task_info.copy())
# worker.py
import sys
import os
import json
import io
import resource # Unix-specific
import signal   # Unix-specific
import time
from datetime import datetime

# --- Configuration for Worker ---
# Restricted environment for exec()
# This dictionary defines what built-in functions and modules are available to user code.
# It's crucial for security to keep this as minimal and safe as possible.
RESTRICTED_GLOBALS = {
    '__builtins__': {
        'print': print, # Allow printing to stdout
        'len': len,
        'range': range,
        'int': int,
        'float': float,
        'str': str,
        'list': list,
        'dict': dict,
        'tuple': tuple,
        'set': set,
        'sum': sum,
        'max': max,
        'min': min,
        'abs': abs,
        'round': round,
        'all': all,
        'any': any,
        'bool': bool,
        'complex': complex,
        'divmod': divmod,
        'enumerate': enumerate,
        'filter': filter,
        'frozenset': frozenset,
        # 'getattr': getattr, # Potentially dangerous, consider if truly needed
        # 'hasattr': hasattr, # Potentially dangerous, consider if truly needed
        'hex': hex,
        'id': id,
        # 'input': input, # Dangerous for automated workers, could block indefinitely
        'isinstance': isinstance,
        'issubclass': issubclass,
        'iter': iter,
        'map': map,
        'next': next,
        'oct': oct,
        'ord': ord,
        'pow': pow,
        'repr': repr,
        'reversed': reversed,
        # 'setattr': setattr, # Dangerous
        'slice': slice,
        'sorted': sorted,
        'type': type,
        'zip': zip,
        # Potentially unsafe built-ins often excluded:
        # 'eval', 'exec', 'compile', 'open', '__import__', 'globals', 'locals', 'dir', 'help',
        # 'memoryview', 'property', 'super', 'vars', 'exit', 'quit'
    },
    'math': __import__('math'), # Allow the math module
    # Common data analysis modules
    'numpy': __import__('numpy'),
    'pandas': __import__('pandas'),
    'datetime': __import__('datetime'),
    'time': __import__('time'), # Allow time.sleep etc.
    # Add other safe modules as needed for "data analysis"
}

# --- Signal Handler for Time Limit (Unix-specific) ---
class TimeoutException(Exception):
    pass

def timeout_handler(signum, frame):
    """
    Raises a TimeoutException when a SIGALRM signal is received.
    """
    raise TimeoutException("Execution timed out")

# --- Main Worker Logic ---
def execute_code_snippet(task_id, task_input_file_path, results_dir):
    """
    Executes the user's code snippet with specified limits and captures output.
    """
    task_data = {}
    try:
        # Load task data from the input file
        with open(task_input_file_path, 'r') as f:
            task_data = json.load(f)

        code = task_data['code']
        time_limit = task_data['time_limit']
        memory_limit_mb = task_data['memory_limit']

        # --- Apply Resource Limits (Unix-specific) ---
        try:
            # Set memory limit (RLIMIT_AS for virtual memory, in bytes)
            # This limits the total address space the process can use.
            # Convert MB to bytes.
            mem_limit_bytes = memory_limit_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (mem_limit_bytes, mem_limit_bytes))
        except Exception as e:
            sys.stderr.write(f"Warning: Could not set memory limit (Unix-specific feature or insufficient permissions): {e}\n")
            # Continue without memory limit if it fails

        try:
            # Set time limit using signal (SIGALRM)
            signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(time_limit) # Set alarm for time_limit seconds
        except Exception as e:
            sys.stderr.write(f"Warning: Could not set time limit (Unix-specific feature): {e}\n")
            # Continue without time limit if it fails

        # --- Capture stdout and stderr ---
        old_stdout = sys.stdout
        old_stderr = sys.stderr
        redirected_stdout = io.StringIO()
        redirected_stderr = io.StringIO()
        sys.stdout = redirected_stdout
        sys.stderr = redirected_stderr

        execution_result = None
        execution_error = None
        status = 'COMPLETED'

        try:
            # --- Execute the user's code ---
            # Use the RESTRICTED_GLOBALS for the global scope.
            # Use an empty dictionary for the local scope to prevent unintended variable access.
            # Any variables defined by the user's code will be in `exec_locals`.
            exec_locals = {}
            exec(code, RESTRICTED_GLOBALS, exec_locals)
            
            # If the user's code explicitly sets a 'result' variable, capture it.
            execution_result = exec_locals.get('result')

        except TimeoutException:
            status = 'TIMEOUT'
            execution_error = f"Execution exceeded time limit of {time_limit} seconds."
        except MemoryError:
            status = 'MEMORY_LIMIT_EXCEEDED'
            execution_error = f"Execution exceeded memory limit of {memory_limit_mb} MB."
        except Exception as e:
            status = 'ERROR'
            execution_error = f"An error occurred during execution: {type(e).__name__}: {e}"
        finally:
            # --- Clean up and restore ---
            signal.alarm(0) # Disable the alarm
            sys.stdout = old_stdout # Restore stdout
            sys.stderr = old_stderr # Restore stderr

        # Prepare results to be saved
        task_data['status'] = status
        task_data['stdout'] = redirected_stdout.getvalue()
        task_data['stderr'] = redirected_stderr.getvalue()
        task_data['result'] = execution_result
        task_data['error'] = execution_error
        task_data['end_time'] = datetime.now().isoformat()

    except Exception as e:
        # Catch any errors during worker setup or result saving process itself
        task_data['status'] = 'WORKER_INTERNAL_ERROR'
        task_data['error'] = f"Worker internal error before execution: {type(e).__name__}: {e}"
        task_data['end_time'] = datetime.now().isoformat()
        sys.stderr.write(f"Worker internal error for task {task_id}: {e}\n")
    finally:
        # --- Save final results to a file ---
        result_output_file_path = os.path.join(results_dir, f'{task_id}.json')
        with open(result_output_file_path, 'w') as f:
            json.dump(task_data, f, indent=4)
        
        # Clean up the temporary task input file
        if os.path.exists(task_input_file_path):
            os.remove(task_input_file_path)

if __name__ == '__main__':
    # Worker script expects task_id, input file path, and results directory as arguments
    if len(sys.argv) != 4:
        sys.stderr.write("Usage: python worker.py <task_id> <task_input_file_path> <results_dir>\n")
        sys.exit(1)

    task_id = sys.argv[1]
    task_input_file_path = sys.argv[2]
    results_dir = sys.argv[3]
    execute_code_snippet(task_id, task_input_file_path, results_dir)
if __name__ == '__main__':
    app.run(debug=True, port=5000)