# main.py
import os
import shutil
import tempfile
import pickle
import json
from datetime import datetime

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
from bson import ObjectId

# --- Configuration & Setup ---
load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "processing_db")
MONGO_COLLECTION_NAME = os.getenv("MONGO_COLLECTION_NAME", "processing_logs")
SHARED_RESULTS_DIR = os.getenv("SHARED_RESULTS_DIR", "./shared_results")

# Ensure shared results directory exists
os.makedirs(SHARED_RESULTS_DIR, exist_ok=True)
print(f"Shared results directory: {os.path.abspath(SHARED_RESULTS_DIR)}")

# MongoDB Client Initialization
mongo_client: MongoClient = None
db = None
collection = None

try:
    mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    # The ping command is cheap and does not require auth.
    mongo_client.admin.command('ping')
    db = mongo_client[MONGO_DB_NAME]
    collection = db[MONGO_COLLECTION_NAME]
    print("✅ Connected to MongoDB successfully!")
except (ConnectionFailure, ServerSelectionTimeoutError) as e:
    print(f"❌ Could not connect to MongoDB at {MONGO_URI}: {e}")
    print("   MongoDB logging will be unavailable. Please check your MONGO_URI and ensure MongoDB is running.")
except Exception as e:
    print(f"❌ An unexpected error occurred during MongoDB connection: {e}")
    print("   MongoDB logging will be unavailable.")

app = FastAPI(
    title="PKL Processor API",
    description="Uploads .pkl files, processes them using a user-defined function, stores results, and logs metadata. "
                "**WARNING: Deserializing .pkl files from untrusted sources is extremely dangerous.**"
)

# --- FastAPI Endpoint ---
@app.post("/upload-and-process/", summary="Uploads and processes a .pkl file")
async def upload_and_process(
    file: UploadFile = File(..., description="The .pkl file containing the object with a 'process(context)' method."),
    uploader_id: str = Form(..., description="Identifier for the user uploading the file."),
):
    """
    Accepts a .pkl file, deserializes it, invokes its `process(context)` method,
    stores the result, and logs metadata in MongoDB.

    **SECURITY WARNING**: Deserializing .pkl files from untrusted sources is
    **EXTREMELY DANGEROUS** as it can lead to arbitrary code execution.
    This endpoint is provided for demonstration purposes ONLY and should
    NOT be used in production without robust security measures, such as
    strict input validation, sandboxing, or replacing pickle with a safer
    serialization format (e.g., JSON, Protocol Buffers, YAML, custom format).
    """
    if not file.filename.endswith(".pkl"):
        raise HTTPException(status_code=400, detail="Only .pkl files are allowed.")

    temp_file_path = None
    log_id = None # To store MongoDB log ID if successful

    try:
        # 1. Save uploaded .pkl to a temporary location
        # Use NamedTemporaryFile to ensure unique filename and automatic cleanup
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pkl") as temp_file:
            temp_file.write(await file.read())
            temp_file_path = temp_file.name
        
        print(f"Temporary .pkl file saved to: {temp_file_path}")

        # 2. Deserialize the object (!!! CRITICAL SECURITY RISK !!!)
        deserialized_object = None
        with open(temp_file_path, "rb") as f:
            try:
                # This is the line that poses the security risk.
                # Only use with trusted files or in a secure sandbox.
                deserialized_object = pickle.load(f)
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Failed to deserialize .pkl file: {e}. Ensure it's a valid pickle object.")

        # 3. Validate the deserialized object for the 'process' method
        if not hasattr(deserialized_object, 'process') or not callable(getattr(deserialized_object, 'process')):
            raise HTTPException(status_code=400, detail="Deserialized object does not contain a callable 'process' method.")

        # 4. Prepare context for the process function
        current_time_utc = datetime.utcnow()
        context = {
            "uploader_id": uploader_id,
            "original_filename": file.filename,
            "upload_timestamp_utc": current_time_utc.isoformat(),
            "shared_results_dir": os.path.abspath(SHARED_RESULTS_DIR),
            # Add any other relevant context needed by your processing objects
        }

        # 5. Invoke obj.process(context)
        print(f"Invoking 'process' method on object from {file.filename}...")
        result_data = deserialized_object.process(context)
        print("Processing completed.")

        # 6. Save result to shared filesystem
        # Generate a unique result filename
        base_filename = os.path.basename(file.filename).replace('.pkl', '')
        result_filename_prefix = f"{current_time_utc.strftime('%Y%m%d_%H%M%S')}_{base_filename}"
        result_filepath = None
        
        # Determine how to save result_data based on its type
        if isinstance(result_data, str):
            result_filepath = os.path.join(SHARED_RESULTS_DIR, f"{result_filename_prefix}_result.txt")
            with open(result_filepath, "w", encoding="utf-8") as f:
                f.write(result_data)
        elif isinstance(result_data, bytes):
            result_filepath = os.path.join(SHARED_RESULTS_DIR, f"{result_filename_prefix}_result.bin")
            with open(result_filepath, "wb") as f:
                f.write(result_data)
        else:
            # Attempt to serialize to JSON if it's a Python object
            try:
                result_filepath = os.path.join(SHARED_RESULTS_DIR, f"{result_filename_prefix}_result.json")
                with open(result_filepath, "w", encoding="utf-8") as f:
                    json.dump(result_data, f, indent=2)
            except TypeError:
                # Fallback if not JSON serializable, try pickling the result (if safe/desired)
                # Or raise an error if only specific types are expected
                result_filepath = os.path.join(SHARED_RESULTS_DIR, f"{result_filename_prefix}_result_unserializable.pkl")
                with open(result_filepath, "wb") as f:
                    pickle.dump(result_data, f)
                print(f"Warning: Result data type {type(result_data)} was not str/bytes/JSON-serializable. Pickled it as a fallback.")
        
        if result_filepath:
            print(f"Result saved to: {os.path.abspath(result_filepath)}")
        else:
            raise HTTPException(status_code=500, detail="Failed to determine result file path after processing.")


        # 7. Record processing metadata in MongoDB
        if collection:
            log_entry = {
                "uploader": uploader_id,
                "original_filename": file.filename,
                "processed_at": current_time_utc, # Store as datetime object
                "result_path": os.path.abspath(result_filepath) if result_filepath else "N/A", # Store absolute path
                "status": "success",
                "message": "Processing completed successfully."
            }
            insert_result = collection.insert_one(log_entry)
            log_id = str(insert_result.inserted_id)
            print(f"Metadata logged to MongoDB with ID: {log_id}")
        else:
            print("MongoDB not connected, skipping metadata logging.")

        # 8. Return response
        return {
            "message": "File uploaded and processed successfully.",
            "uploader_id": uploader_id,
            "original_filename": file.filename,
            "result_path": os.path.abspath(result_filepath) if result_filepath else "N/A",
            "log_id": log_id
        }

    except HTTPException:
        # Re-raise FastAPI HTTPExceptions as they are already handled
        raise
    except Exception as e:
        # Catch any other unexpected errors during processing
        print(f"An unexpected error occurred during processing: {e}")
        import traceback
        traceback.print_exc() # Print full traceback for debugging

        # Log error to MongoDB as well, if connected
        if collection:
            error_log_entry = {
                "uploader": uploader_id,
                "original_filename": file.filename,
                "processed_at": datetime.utcnow(),
                "status": "failed",
                "error_message": str(e),
                "traceback": traceback.format_exc() # Include traceback for debugging
            }
            collection.insert_one(error_log_entry)
            print(f"Error logged to MongoDB.")
        
        raise HTTPException(status_code=500, detail=f"Internal server error during processing: {e}")
    finally:
        # Clean up temporary file
        if temp_file_path and os.path.exists(temp_file_path):
            os.remove(temp_file_path)
            print(f"Temporary file {temp_file_path} removed.")

# --- Root Endpoint (Optional) ---
@app.get("/")
async def root():
    return {"message": "Welcome to the PKL Processor API! Use the /upload-and-process endpoint."}

# create_test_pkl.py
import pickle
from datetime import datetime

class MyDataProcessor:
    """
    An example class that will be serialized and uploaded.
    It must contain a 'process' method that accepts a 'context' dictionary.
    """
    def __init__(self, processing_version: str, config_param: int):
        self.processing_version = processing_version
        self.config_param = config_param
        self.creation_timestamp = datetime.now().isoformat()

    def process(self, context: dict):
        """
        This method will be invoked by the FastAPI endpoint.
        It performs some transformation and returns a result.
        """
        print(f"\n--- Inside MyDataProcessor.process() ---")
        print(f"Processor Version: {self.processing_version}")
        print(f"Config Parameter: {self.config_param}")
        print(f"Object created at: {self.creation_timestamp}")
        print(f"Context from API: {context}")

        uploader = context.get("uploader_id", "anonymous")
        original_file = context.get("original_filename", "unknown.pkl")
        
        # Simulate some data transformation
        transformed_data = {
            "processed_by": f"MyDataProcessor v{self.processing_version}",
            "input_file": original_file,
            "uploaded_by": uploader,
            "config_used": {"param": self.config_param, "multiplier": self.config_param * 10},
            "timestamp_utc": datetime.utcnow().isoformat(),
            "message": f"Data processed successfully with parameter {self.config_param}!"
        }
        
        print(f"Generated result: {transformed_data}")
        print(f"--- End MyDataProcessor.process() ---\n")
        
        return transformed_data # This will be saved as JSON

# --- Create and save the .pkl file ---
if __name__ == "__main__":
    # Create an instance of our processor
    processor_instance = MyDataProcessor(processing_version="1.0.0", config_param=42)

    # Serialize the instance to a .pkl file
    pkl_filename = "my_processor_v1.pkl"
    with open(pkl_filename, "wb") as f:
        pickle.dump(processor_instance, f)

    print(f"Successfully created '{pkl_filename}' containing a MyDataProcessor instance.")

    # You can create another one with different parameters if you like
    another_processor = MyDataProcessor(processing_version="1.1.0", config_param=100)
    with open("my_processor_v2.pkl", "wb") as f:
        pickle.dump(another_processor, f)
    print(f"Successfully created 'my_processor_v2.pkl'.")

    # Example of a malformed object (missing 'process' method)
    class BadObject:
        def __init__(self):
            self.data = "I don't have a process method!"
    
    with open("bad_object.pkl", "wb") as f:
        pickle.dump(BadObject(), f)
    print(f"Successfully created 'bad_object.pkl' (for testing error handling).")