import os
import hashlib
import paramiko
import argparse
import stat
import logging
import tempfile
import shutil
from datetime import datetime, timezone

# --- Configuration and Setup ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- Helper Functions ---

def calculate_file_hash(filepath, hash_algo='sha256', chunk_size=8192):
    """Calculates the hash of a local file."""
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

def get_local_file_metadata(local_dir):
    """
    Recursively scans the local directory and returns a dictionary
    of file metadata (relative_path: {hash, mtime, size}).
    """
    local_files = {}
    for root, _, files in os.walk(local_dir):
        for filename in files:
            local_filepath = os.path.join(root, filename)
            relative_path = os.path.relpath(local_filepath, local_dir)
            try:
                file_stat = os.stat(local_filepath)
                local_files[relative_path] = {
                    'hash': calculate_file_hash(local_filepath),
                    'mtime': int(file_stat.st_mtime), # Unix timestamp
                    'size': file_stat.st_size,
                    'is_dir': False
                }
            except OSError as e:
                logger.warning(f"Could not get metadata for local file {local_filepath}: {e}")
    
    # Also include directories for potential creation on remote
    for root, dirs, _ in os.walk(local_dir):
        for dirname in dirs:
            local_dirpath = os.path.join(root, dirname)
            relative_path = os.path.relpath(local_dirpath, local_dir)
            local_files[relative_path] = {'is_dir': True}

    return local_files

def get_remote_file_metadata(sftp_client, remote_dir):
    """
    Recursively scans the remote directory via SFTP and returns a dictionary
    of file metadata (relative_path: {mtime, size}).
    """
    remote_files = {}
    
    def _walk_remote(current_remote_path):
        try:
            for entry in sftp_client.listdir_attr(current_remote_path):
                full_remote_path = os.path.join(current_remote_path, entry.filename)
                relative_path = os.path.relpath(full_remote_path, remote_dir)

                if stat.S_ISDIR(entry.st_mode):
                    remote_files[relative_path] = {'is_dir': True}
                    _walk_remote(full_remote_path)
                elif stat.S_ISREG(entry.st_mode):
                    remote_files[relative_path] = {
                        'mtime': int(entry.st_mtime),
                        'size': entry.st_size,
                        'is_dir': False
                    }
                else:
                    logger.debug(f"Skipping special file type on remote: {full_remote_path}")
        except FileNotFoundError:
            logger.debug(f"Remote directory {current_remote_path} not found.")
        except Exception as e:
            logger.error(f"Error listing remote directory {current_remote_path}: {e}")

    _walk_remote(remote_dir)
    return remote_files

class SFTPSyncClient:
    """Manages SFTP connection and synchronization operations."""
    def __init__(self, hostname, port, username, password=None, key_filename=None):
        self.hostname = hostname
        self.port = port
        self.username = username
        self.password = password
        self.key_filename = key_filename
        self.transport = None
        self.sftp = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def connect(self):
        """Establishes an SFTP connection."""
        try:
            self.transport = paramiko.Transport((self.hostname, self.port))
            if self.key_filename:
                k = paramiko.RSAKey.from_private_key_file(self.key_filename)
                self.transport.connect(username=self.username, pkey=k)
            else:
                self.transport.connect(username=self.username, password=self.password)
            self.sftp = paramiko.SFTPClient.from_transport(self.transport)
            logger.info(f"Connected to SFTP server {self.hostname}:{self.port} as {self.username}")
        except paramiko.AuthenticationException:
            logger.error("Authentication failed. Check username, password, or key.")
            raise
        except paramiko.SSHException as e:
            logger.error(f"SSH connection failed: {e}")
            raise
        except Exception as e:
            logger.error(f"Could not establish SFTP connection: {e}")
            raise

    def close(self):
        """Closes the SFTP connection."""
        if self.sftp:
            self.sftp.close()
        if self.transport:
            self.transport.close()
        logger.info("SFTP connection closed.")

    def upload_file(self, local_filepath, remote_filepath, dry_run=False):
        """Uploads a file to the remote server."""
        if dry_run:
            logger.info(f"[DRY RUN] Would upload: {local_filepath} -> {remote_filepath}")
            return
        
        remote_dir = os.path.dirname(remote_filepath)
        try:
            self.sftp.stat(remote_dir)
        except FileNotFoundError:
            logger.info(f"Creating remote directory: {remote_dir}")
            self.sftp.mkdir(remote_dir) # Only creates one level, need to ensure parents exist
            # For multi-level mkdir:
            # self._sftp_mkdir_p(remote_dir)
        
        try:
            self.sftp.put(local_filepath, remote_filepath)
            logger.info(f"Uploaded: {local_filepath} -> {remote_filepath}")
            # Set remote mtime to match local for consistency
            local_mtime = int(os.stat(local_filepath).st_mtime)
            self.sftp.utime(remote_filepath, (local_mtime, local_mtime))
        except Exception as e:
            logger.error(f"Error uploading {local_filepath} to {remote_filepath}: {e}")

    def download_file(self, remote_filepath, local_filepath, dry_run=False):
        """Downloads a file from the remote server."""
        if dry_run:
            logger.info(f"[DRY RUN] Would download: {remote_filepath} -> {local_filepath}")
            return
        
        local_dir = os.path.dirname(local_filepath)
        os.makedirs(local_dir, exist_ok=True)
        
        try:
            self.sftp.get(remote_filepath, local_filepath)
            logger.info(f"Downloaded: {remote_filepath} -> {local_filepath}")
            # Set local mtime to match remote for consistency
            remote_mtime = int(self.sftp.stat(remote_filepath).st_mtime)
            os.utime(local_filepath, (remote_mtime, remote_mtime))
        except Exception as e:
            logger.error(f"Error downloading {remote_filepath} to {local_filepath}: {e}")

    def delete_remote_file(self, remote_filepath, dry_run=False):
        """Deletes a file on the remote server."""
        if dry_run:
            logger.info(f"[DRY RUN] Would delete remote file: {remote_filepath}")
            return
        try:
            self.sftp.remove(remote_filepath)
            logger.info(f"Deleted remote file: {remote_filepath}")
        except FileNotFoundError:
            logger.warning(f"Remote file not found during deletion attempt: {remote_filepath}")
        except Exception as e:
            logger.error(f"Error deleting remote file {remote_filepath}: {e}")

    def delete_remote_dir(self, remote_dirpath, dry_run=False):
        """Deletes an empty directory on the remote server."""
        if dry_run:
            logger.info(f"[DRY RUN] Would delete remote directory: {remote_dirpath}")
            return
        try:
            self.sftp.rmdir(remote_dirpath)
            logger.info(f"Deleted remote directory: {remote_dirpath}")
        except FileNotFoundError:
            logger.warning(f"Remote directory not found during deletion attempt: {remote_dirpath}")
        except Exception as e:
            logger.error(f"Error deleting remote directory {remote_dirpath}: {e}")

    def get_remote_file_hash(self, remote_filepath, hash_algo='sha256', chunk_size=8192):
        """
        Downloads a remote file to a temporary location, calculates its hash,
        and then deletes the temporary file.
        """
        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_filepath = temp_file.name
        
        try:
            self.sftp.get(remote_filepath, temp_filepath)
            file_hash = calculate_file_hash(temp_filepath, hash_algo, chunk_size)
            return file_hash
        except FileNotFoundError:
            logger.debug(f"Remote file not found for hashing: {remote_filepath}")
            return None
        except Exception as e:
            logger.error(f"Error getting hash for remote file {remote_filepath}: {e}")
            return None
        finally:
            if os.path.exists(temp_filepath):
                os.remove(temp_filepath)

    def _sftp_mkdir_p(self, remote_path):
        """Ensures all directories in a remote path exist."""
        dirs = []
        path = remote_path
        while path and path != '/' and not self._remote_path_exists(path):
            dirs.insert(0, path)
            path = os.path.dirname(path)
        
        for d in dirs:
            try:
                self.sftp.mkdir(d)
                logger.debug(f"Created remote directory: {d}")
            except Exception as e:
                logger.warning(f"Could not create remote directory {d}: {e}")

    def _remote_path_exists(self, path):
        """Checks if a path exists on the remote server."""
        try:
            self.sftp.stat(path)
            return True
        except FileNotFoundError:
            return False
        except Exception as e:
            logger.error(f"Error checking remote path existence {path}: {e}")
            return False

def synchronize_folders(sftp_client, local_dir, remote_dir, dry_run=False, delete_orphans=False):
    """
    Synchronizes files and directories between local and remote folders.
    """
    logger.info(f"Starting synchronization: Local='{local_dir}' <-> Remote='{remote_dir}' (Dry Run: {dry_run})")

    local_files_meta = get_local_file_metadata(local_dir)
    remote_files_meta = get_remote_file_metadata(sftp_client, remote_dir)

    all_relative_paths = sorted(list(set(local_files_meta.keys()) | set(remote_files_meta.keys())))

    actions_taken = 0
    
    # Process files and directories
    for rel_path in all_relative_paths:
        local_info = local_files_meta.get(rel_path)
        remote_info = remote_files_meta.get(rel_path)

        local_filepath = os.path.join(local_dir, rel_path)
        remote_filepath = os.path.join(remote_dir, rel_path)

        # Handle directories first (create if missing)
        if local_info and local_info.get('is_dir') and not remote_info:
            if not dry_run:
                try:
                    sftp_client.sftp.mkdir(remote_filepath)
                    logger.info(f"Created remote directory: {remote_filepath}")
                    actions_taken += 1
                except Exception as e:
                    logger.error(f"Failed to create remote directory {remote_filepath}: {e}")
            else:
                logger.info(f"[DRY RUN] Would create remote directory: {remote_filepath}")
        elif remote_info and remote_info.get('is_dir') and not local_info:
            if not dry_run:
                try:
                    os.makedirs(local_filepath, exist_ok=True)
                    logger.info(f"Created local directory: {local_filepath}")
                    actions_taken += 1
                except Exception as e:
                    logger.error(f"Failed to create local directory {local_filepath}: {e}")
            else:
                logger.info(f"[DRY RUN] Would create local directory: {local_filepath}")
        
        # Skip directory entries for file processing
        if (local_info and local_info.get('is_dir')) or (remote_info and remote_info.get('is_dir')):
            continue

        # File exists locally but not remotely
        if local_info and not remote_info:
            sftp_client.upload_file(local_filepath, remote_filepath, dry_run)
            actions_taken += 1
        
        # File exists remotely but not locally
        elif remote_info and not local_info:
            if delete_orphans:
                sftp_client.delete_remote_file(remote_filepath, dry_run)
                actions_taken += 1
            else:
                sftp_client.download_file(remote_filepath, local_filepath, dry_run)
                actions_taken += 1
        
        # File exists on both sides
        elif local_info and remote_info:
            # Check if local file's hash is valid
            if local_info['hash'] is None:
                logger.warning(f"Skipping {rel_path}: Local file hash could not be calculated.")
                continue

            # Optimization: If mtime and size are identical, assume files are the same.
            # This avoids downloading remote file for hash calculation in most cases.
            if local_info['mtime'] == remote_info['mtime'] and local_info['size'] == remote_info['size']:
                logger.debug(f"Skipping {rel_path}: mtime and size are identical.")
                continue
            
            # If mtime or size differ, we need to compare hashes for definitive content check
            remote_hash = sftp_client.get_remote_file_hash(remote_filepath)

            if remote_hash is None:
                logger.warning(f"Skipping {rel_path}: Remote file hash could not be calculated. (Remote path: {remote_filepath})")
                continue

            if local_info['hash'] == remote_hash:
                logger.debug(f"Skipping {rel_path}: Hashes are identical.")
            else:
                # Hashes differ, content has changed. Decide based on mtime.
                if local_info['mtime'] > remote_info['mtime']:
                    sftp_client.upload_file(local_filepath, remote_filepath, dry_run)
                    actions_taken += 1
                elif remote_info['mtime'] > local_info['mtime']:
                    sftp_client.download_file(remote_filepath, local_filepath, dry_run)
                    actions_taken += 1
                else:
                    # mtime are equal but hashes differ - true conflict!
                    logger.warning(f"Conflict detected for {rel_path}: mtime identical but hashes differ. Skipping.")
    
    # Handle orphaned remote directories if delete_orphans is enabled
    if delete_orphans:
        for rel_path, remote_info in remote_files_meta.items():
            if remote_info.get('is_dir') and rel_path not in local_files_meta:
                # Ensure directory is empty before attempting to delete
                try:
                    if not sftp_client.sftp.listdir(os.path.join(remote_dir, rel_path)):
                        sftp_client.delete_remote_dir(os.path.join(remote_dir, rel_path), dry_run)
                        actions_taken += 1
                    else:
                        logger.warning(f"Skipping deletion of non-empty remote directory: {os.path.join(remote_dir, rel_path)}")
                except Exception as e:
                    logger.error(f"Error checking remote directory {os.path.join(remote_dir, rel_path)} for deletion: {e}")

    logger.info(f"Synchronization complete. Total actions: {actions_taken}")
    if dry_run:
        logger.info("This was a DRY RUN. No files were actually modified.")


def main():
    parser = argparse.ArgumentParser(
        description="Synchronize files between a local folder and a remote SFTP server.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument('local_path', help="Path to the local directory.")
    parser.add_argument('remote_path', help="Path to the remote directory on the SFTP server.")
    parser.add_argument('--host', required=True, help="SFTP server hostname or IP address.")
    parser.add_argument('--port', type=int, default=22, help="SFTP server port (default: 22).")
    parser.add_argument('--username', required=True, help="SFTP username.")
    parser.add_argument('--password', help="SFTP password (not recommended for automation, use --key_file).")
    parser.add_argument('--key_file', help="Path to SSH private key file (e.g., ~/.ssh/id_rsa).")
    parser.add_argument('--dry-run', action='store_true',
                        help="Perform a dry run: show what would happen without making changes.")
    parser.add_argument('--delete', action='store_true',
                        help="Enable deletion of orphaned files/directories on the remote server "
                             "if they don't exist locally. USE WITH CAUTION!")
    
    args = parser.parse_args()

    if not os.path.isdir(args.local_path):
        logger.error(f"Local path '{args.local_path}' is not a valid directory.")
        return

    if not args.password and not args.key_file:
        parser.error("Either --password or --key_file must be provided for authentication.")

    if args.password and args.key_file:
        parser.error("Cannot use both --password and --key_file. Choose one.")

    if args.delete:
        logger.warning("!!! --delete flag is enabled. Files/directories on the remote server "
                       "that do not exist locally WILL BE DELETED. Proceed with caution. !!!")
        input("Press Enter to continue or Ctrl+C to abort.")

    try:
        with SFTPSyncClient(
            hostname=args.host,
            port=args.port,
            username=args.username,
            password=args.password,
            key_filename=args.key_file
        ) as client:
            synchronize_folders(client, args.local_path, args.remote_path, args.dry_run, args.delete)
    except Exception as e:
        logger.critical(f"An unrecoverable error occurred: {e}")

if __name__ == '__main__':
    main()