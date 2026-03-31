import subprocess
import os
import sys
import logging
from datetime import datetime

# --- Configuration ---
LOG_FILE = "execution_log.txt"
COMMAND_FILE = "commands.txt"

# Setup Siemens-standard logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("SiemensAutomator")

def run_commands(file_path):
    if not os.path.exists(file_path):
        logger.error(f"Command file '{file_path}' not found.")
        return

    logger.info(f"--- Starting Execution Sequence: {file_path} ---")

    with open(file_path, 'r') as f:
        commands = [line.strip() for line in f if line.strip() and not line.startswith('#')]

    for cmd in commands:
        logger.info(f"Executing: {cmd}")
        
        try:
            # shell=True allows us to use shell features like pipes and environment variables
            # text=True returns stdout/stderr as strings instead of bytes
            result = subprocess.run(
                cmd, 
                shell=True, 
                capture_output=True, 
                text=True, 
                check=False # We handle the error manually to ensure we don't stop
            )

            if result.returncode == 0:
                logger.info(f"SUCCESS | Output: {result.stdout.strip()}")
            else:
                logger.warning(f"FAILED | Return Code: {result.returncode}")
                logger.warning(f"Error Details: {result.stderr.strip()}")
                logger.info("Skipping to next command...")

        except Exception as e:
            logger.error(f"CRITICAL ERROR executing '{cmd}': {str(e)}")
            continue

    logger.info("--- Execution Sequence Complete ---")

if __name__ == "__main__":
    # You can pass a custom file as an argument or use the default
    target_file = sys.argv[1] if len(sys.argv) > 1 else COMMAND_FILE
    run_commands(target_file)