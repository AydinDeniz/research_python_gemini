import os
import hashlib
import boto3
from boto3.s3.transfer import TransferConfig
from tqdm import tqdm
import argparse

class SiemensCloudSync:
    def __init__(self, bucket_name):
        self.s3 = boto3.client('s3')
        self.bucket = bucket_name
        # Configure chunked upload: 8MB chunks, 10 threads
        self.config = TransferConfig(
            multipart_threshold=1024 * 25, # 25MB
            multipart_chunksize=1024 * 8,   # 8MB
            max_concurrency=10,
            use_threads=True
        )

    def get_local_md5(self, file_path):
        """Calculate MD5 hash of a local file in chunks to save memory."""
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()

    def get_s3_metadata(self, object_key):
        """Retrieve the ETag (hash) and size from S3."""
        try:
            response = self.s3.head_object(Bucket=self.bucket, Key=object_key)
            # S3 ETags are often MD5 hashes wrapped in quotes
            return response['ETag'].strip('"'), response['ContentLength']
        except:
            return None, None

    def sync_file(self, local_path, remote_key):
        local_size = os.path.getsize(local_path)
        local_hash = self.get_local_md5(local_path)
        
        remote_hash, remote_size = self.get_s3_metadata(remote_key)

        # Check if file already exists and is identical
        if local_hash == remote_hash and local_size == remote_size:
            print(f"✅ {local_path} is already up to date.")
            return

        print(f"🚀 Uploading {local_path} ({local_size / 1e6:.2f} MB)...")
        
        # Progress bar setup
        progress = tqdm(total=local_size, unit='B', unit_scale=True, desc=remote_key)

        def upload_progress(chunk):
            progress.update(chunk)

        try:
            self.s3.upload_file(
                local_path, self.bucket, remote_key,
                Config=self.config,
                Callback=upload_progress
            )
            progress.close()
            print(f"✨ Successfully synced to s3://{self.bucket}/{remote_key}")
        except Exception as e:
            progress.close()
            print(f"❌ Error syncing file: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Siemens High-Speed Cloud Sync")
    parser.add_argument("file", help="Local file path")
    parser.add_argument("bucket", help="Target S3 bucket name")
    parser.add_argument("--key", help="Remote object key (optional)")
    
    args = parser.parse_args()
    remote_key = args.key if args.key else os.path.basename(args.file)
    
    syncer = SiemensCloudSync(args.bucket)
    syncer.sync_file(args.file, remote_key)