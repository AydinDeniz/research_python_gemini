import os
import hashlib
import json
import time
import threading
import queue
import pandas as pd
import shutil
import logging
from concurrent.futures import ThreadPoolExecutor

# --- Configuration ---
INPUT_FOLDER = "input_csv"
ARCHIVE_FOLDER = "archive_csv"
ERROR_FOLDER = "error_csv"
STATE_FILE = "processed_files_state.json"
NUM_WORKERS = 3  # Number of concurrent worker threads
SCAN_INTERVAL_SECONDS = 5  # How often the input folder is scanned

# --- Logging Setup ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(threadName)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- Directory Setup ---
def setup_directories():
    """Ensures necessary directories exist."""
    os.makedirs(INPUT_FOLDER, exist_ok=True)
    os.makedirs(ARCHIVE_FOLDER, exist_ok=True)
    os.makedirs(ERROR_FOLDER, exist_ok=True)
    logger.info("Required directories checked/created.")

# --- File Hashing ---
def calculate_file_hash(filepath, hash_algo='sha256', chunk_size=8192):
    """Calculates the SHA256 hash of a file's content."""
    hasher = hashlib.new(hash_algo)
    try:
        with open(filepath, 'rb') as f:
            while chunk := f.read(chunk_size):
                hasher.update(chunk)
        return hasher.hexdigest()
    except FileNotFoundError:
        logger.error(f"File not found for hashing: {filepath}")
        return None
    except Exception as e:
        logger.error(f"Error calculating hash for {filepath}: {e}")
        return None

# --- State Management ---
class StateManager:
    """
    Manages the persistent state of processed file hashes.
    Ensures that files are not re-processed if their content hasn't changed.
    """
    def __init__(self, state_file_path):
        self.state_file_path = state_file_path
        self.processed_hashes = set()
        self._lock = threading.Lock() # Protects access to processed_hashes and state file
        self.load_state()

    def load_state(self):
        """Loads processed hashes from the state file on initialization."""
        if os.path.exists(self.state_file_path):
            try:
                with open(self.state_file_path, 'r') as f:
                    data = json.load(f)
                    self.processed_hashes = set(data.get("hashes", []))
                logger.info(f"Loaded {len(self.processed_hashes)} processed file hashes from state.")
            except json.JSONDecodeError:
                logger.warning(f"State file '{self.state_file_path}' is corrupted. Starting with empty state.")
                self.processed_hashes = set()
            except Exception as e:
                logger.error(f"Error loading state from '{self.state_file_path}': {e}")
                self.processed_hashes = set()
        else:
            logger.info("No state file found. Starting with empty state.")

    def save_state(self):
        """Saves the current set of processed hashes to the state file."""
        with self._lock:
            try:
                with open(self.state_file_path, 'w') as f:
                    json.dump({"hashes": list(self.processed_hashes)}, f, indent=4)
                logger.debug("State saved successfully.")
            except Exception as e:
                logger.error(f"Error saving state to '{self.state_file_path}': {e}")

    def add_processed_file(self, file_hash):
        """Adds a file hash to the processed set and triggers a state save."""
        with self._lock:
            self.processed_hashes.add(file_hash)
            self.save_state()

    def is_processed(self, file_hash):
        """Checks if a file hash has already been marked as processed."""
        with self._lock:
            return file_hash in self.processed_hashes

# --- CSV Processing Logic ---
class CSVProcessor:
    """
    Handles the actual business logic for processing CSV files.
    This class can be extended with more complex data analysis.
    """
    def __init__(self):
        pass # No state needed for processor itself in this example

    def process_csv(self, filepath):
        """
        Reads a CSV file, performs a dummy analysis (e.g., row count, column sum),
        and returns a summary.
        """
        logger.info(f"Starting processing for: {os.path.basename(filepath)}")
        try:
            # Simulate some work being done
            time.sleep(1.5) 

            df = pd.read_csv(filepath)
            num_rows = len(df)
            num_cols = len(df.columns)
            
            # Example: Sum a numeric column if it exists and is named 'value' or 'amount'
            total_sum = 0
            if 'value' in df.columns and pd.api.types.is_numeric_dtype(df['value']):
                total_sum = df['value'].sum()
            elif 'amount' in df.columns and pd.api.types.is_numeric_dtype(df['amount']):
                 total_sum = df['amount'].sum()

            logger.info(f"Finished processing {os.path.basename(filepath)}: {num_rows} rows, {num_cols} columns. Sum of 'value'/'amount': {total_sum:.2f}")
            return {"status": "success", "rows": num_rows, "cols": num_cols, "sum": total_sum}

        except pd.errors.EmptyDataError:
            logger.error(f"CSV file '{os.path.basename(filepath)}' is empty. Moving to error folder.")
            raise ValueError("Empty CSV file")
        except pd.errors.ParserError as e:
            logger.error(f"Failed to parse CSV file '{os.path.basename(filepath)}': {e}. Moving to error folder.")
            raise ValueError(f"Malformed CSV file: {e}")
        except Exception as e:
            logger.error(f"An unexpected error occurred while processing '{os.path.basename(filepath)}': {e}", exc_info=True)
            raise

# --- Worker Queue System ---
class WorkerQueueSystem:
    """
    Orchestrates the folder monitoring, task queuing, and multi-threaded processing.
    """
    def __init__(self):
        self.processing_queue = queue.Queue()
        self.state_manager = StateManager(STATE_FILE)
        self.csv_processor = CSVProcessor()
        self.monitor_thread = None
        self.executor = None
        self._running = True # Flag to control main loops and threads

    def _monitor_folder(self):
        """
        Periodically scans the input folder for new CSV files.
        Adds new, unprocessed files to the processing queue.
        """
        while self._running:
            logger.debug(f"Scanning '{INPUT_FOLDER}' for new CSV files...")
            try:
                for filename in os.listdir(INPUT_FOLDER):
                    if filename.endswith(".csv"):
                        filepath = os.path.join(INPUT_FOLDER, filename)
                        file_hash = calculate_file_hash(filepath)

                        if file_hash and not self.state_manager.is_processed(file_hash):
                            logger.info(f"New CSV file detected: {filename}. Adding to queue.")
                            self.processing_queue.put((filepath, file_hash))
                        elif file_hash:
                            logger.debug(f"File {filename} (hash: {file_hash}) already processed or in queue. Skipping.")
                        else:
                            logger.warning(f"Could not calculate hash for {filename}. Skipping.")
            except Exception as e:
                logger.error(f"Error during folder monitoring: {e}", exc_info=True)
            
            # Wait for the next scan interval, but check _running flag periodically
            for _ in range(SCAN_INTERVAL_SECONDS):
                if not self._running:
                    break
                time.sleep(1)

    def _worker_task(self, filepath, file_hash):
        """
        The main task executed by each worker thread.
        Processes the CSV, updates state, and moves the file.
        """
        try:
            self.csv_processor.process_csv(filepath)
            self.state_manager.add_processed_file(file_hash) # Mark as processed
            
            # Move to archive after successful processing
            archive_path = os.path.join(ARCHIVE_FOLDER, os.path.basename(filepath))
            shutil.move(filepath, archive_path)
            logger.info(f"Successfully archived '{os.path.basename(filepath)}' to '{ARCHIVE_FOLDER}'")

        except Exception as e:
            logger.error(f"Failed to process '{os.path.basename(filepath)}': {e}")
            
            # Move to error folder for manual inspection.
            # DO NOT add hash to state, so it can be re-processed if fixed.
            error_path = os.path.join(ERROR_FOLDER, os.path.basename(filepath))
            try:
                shutil.move(filepath, error_path)
                logger.warning(f"Moved '{os.path.basename(filepath)}' to '{ERROR_FOLDER}' for error handling.")
            except Exception as move_e:
                logger.error(f"Could not move '{filepath}' to '{error_path}': {move_e}")
        finally:
            self.processing_queue.task_done() # Signal that a queue task is complete

    def start(self):
        """Starts the folder monitor thread and initializes the worker thread pool."""
        logger.info(f"Starting worker queue system with {NUM_WORKERS} workers.")
        
        self.executor = ThreadPoolExecutor(max_workers=NUM_WORKERS, thread_name_prefix="CSVWorker")
        
        self.monitor_thread = threading.Thread(target=self._monitor_folder, name="FolderMonitor", daemon=True)
        self.monitor_thread.start()

        # Main loop to pull tasks from the queue and submit them to the thread pool
        while self._running:
            try:
                # Use a timeout to allow the main loop to periodically check self._running
                filepath, file_hash = self.processing_queue.get(timeout=1) 
                self.executor.submit(self._worker_task, filepath, file_hash)
            except queue.Empty:
                # No items in queue, just continue and check _running flag
                continue
            except Exception as e:
                logger.critical(f"Unhandled exception in main queue loop: {e}", exc_info=True)
                self._running = False # Stop the main loop on critical error

    def stop(self):
        """Gracefully stops the worker queue system."""
        logger.info("Initiating graceful shutdown...")
        self._running = False # Signal all loops and threads to stop

        # Wait for the monitor thread to finish its current scan and exit its loop
        if self.monitor_thread and self.monitor_thread.is_alive():
            logger.info("Waiting for folder monitor to stop...")
            self.monitor_thread.join(timeout=SCAN_INTERVAL_SECONDS * 2) # Give it time to finish
            if self.monitor_thread.is_alive():
                logger.warning("Folder monitor thread did not shut down gracefully. It might be stuck.")

        # Wait for all tasks currently in the queue to be processed
        if not self.processing_queue.empty():
            logger.info(f"Waiting for {self.processing_queue.qsize()} tasks in queue to complete...")
            self.processing_queue.join()
            logger.info("All queued tasks processed.")

        # Shutdown the thread pool and wait for all active workers to finish
        if self.executor:
            logger.info("Shutting down worker pool...")
            self.executor.shutdown(wait=True)
            logger.info("Worker pool shut down.")
        
        self.state_manager.save_state() # Ensure final state is saved
        logger.info("Worker queue system stopped.")

# --- Main Execution ---
if __name__ == "__main__":
    setup_directories() # Create input, archive, error folders
    worker_system = WorkerQueueSystem()

    # Handle graceful shutdown on Ctrl+C (KeyboardInterrupt)
    try:
        worker_system.start()
    except KeyboardInterrupt:
        logger.info("Ctrl+C detected. Preparing for shutdown...")
    except Exception as e:
        logger.critical(f"An unexpected critical error occurred: {e}", exc_info=True)
    finally:
        worker_system.stop() # Ensure stop is called even if an error occurs

    logger.info("Application finished.")