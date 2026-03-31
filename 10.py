import hashlib
import json
import time
import socket
import threading
from urllib.parse import urlparse
from collections import deque # For managing peer connections in a non-blocking way
import sys # For sys.exit in case of critical errors or controlled shutdown
from flask import Flask, request, jsonify, g
import sqlite3
import os
import re # For regex to extract path variable names

# --- Configuration File and Database Settings ---
CONFIG_FILE = 'api_config.json'
DATABASE_FILE = 'dynamic_api.db' # SQLite database file

# --- 1. Database Manager Functions ---
def get_db_connection():
    """
    Establishes a connection to the SQLite database.
    Uses Flask's `g` object to store the connection for the current request context.
    """
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE_FILE)
        g.db.row_factory = sqlite3.Row # Allows accessing columns by name (e.g., row['id'])
    return g.db

def close_db_connection(e=None):
    """
    Closes the database connection at the end of a request.
    Registered as a teardown function for the Flask app context.
    """
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db(config):
    """
    Initializes the database schema based on the API configuration.
    It creates a table for each unique 'model' found in the config.
    Each table will have 'id', 'name', and a 'data' (JSON string) column.
    """
    conn = sqlite3.connect(DATABASE_FILE) # Use a direct connection for init
    cursor = conn.cursor()

    # Collect unique model names from the configuration
    models = set()
    for endpoint in config:
        models.add(endpoint['model'])

    for model_name in models:
        try:
            # Create table with a primary key, a 'name' field, and a generic 'data' field
            # The 'data' field will store other JSON attributes not explicitly mapped to columns.
            cursor.execute(f"""
                CREATE TABLE IF NOT EXISTS {model_name} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    data TEXT
                )
            """)
            print(f"Database: Created table '{model_name}' if it didn't exist.")
        except sqlite3.OperationalError as e:
            print(f"Database Error: Could not create table '{model_name}': {e}")
    conn.commit()
    conn.close() # Close the direct connection after initialization

# --- CRUD Operations (Database Interactions) ---
def create_record(model_name, data):
    """Inserts a new record into the specified model's table."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        name = data.get('name')
        if not name:
            return None, "The 'name' field is required for new records."
        
        # Store all other fields as a JSON string in the 'data' column
        other_data = {k: v for k, v in data.items() if k != 'name'}
        data_json = json.dumps(other_data)

        cursor.execute(f"INSERT INTO {model_name} (name, data) VALUES (?, ?)", (name, data_json))
        conn.commit()
        return cursor.lastrowid, None # Return the ID of the newly created record
    except sqlite3.Error as e:
        return None, str(e)

def get_all_records(model_name):
    """Retrieves all records from the specified model's table."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(f"SELECT * FROM {model_name}")
    records = []
    for row in cursor.fetchall():
        record = dict(row)
        # Merge the JSON string from 'data' column back into the record dictionary
        if 'data' in record and record['data']:
            try:
                record.update(json.loads(record['data']))
            except json.JSONDecodeError:
                print(f"Warning: Malformed JSON in 'data' column for record ID {record['id']} in table {model_name}")
        del record['data'] # Remove the raw JSON string
        records.append(record)
    return records

def get_record_by_id(model_name, record_id):
    """Retrieves a single record by its ID from the specified model's table."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(f"SELECT * FROM {model_name} WHERE id = ?", (record_id,))
    row = cursor.fetchone()
    if row:
        record = dict(row)
        if 'data' in record and record['data']:
            try:
                record.update(json.loads(record['data']))
            except json.JSONDecodeError:
                print(f"Warning: Malformed JSON in 'data' column for record ID {record['id']} in table {model_name}")
        del record['data']
        return record
    return None

def update_record(model_name, record_id, data):
    """Updates an existing record in the specified model's table."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        existing_record = get_record_by_id(model_name, record_id)
        if not existing_record:
            return False, "Record not found."

        update_fields = []
        update_values = []
        
        # Update 'name' field if provided in the incoming data
        if 'name' in data:
            update_fields.append("name = ?")
            update_values.append(data['name'])
            del data['name'] # Remove 'name' from data to be stored in 'data' column

        # Merge existing 'data' JSON with new incoming data
        existing_other_data = json.loads(existing_record.get('data', '{}'))
        existing_other_data.update(data) # New data overwrites old data
        
        update_fields.append("data = ?")
        update_values.append(json.dumps(existing_other_data))

        if not update_fields: # No actual fields to update (e.g., empty data payload)
            return False, "No valid fields provided for update."

        update_values.append(record_id) # Add record_id for the WHERE clause
        
        cursor.execute(f"UPDATE {model_name} SET {', '.join(update_fields)} WHERE id = ?", tuple(update_values))
        conn.commit()
        return cursor.rowcount > 0, None # True if a row was updated
    except sqlite3.Error as e:
        return False, str(e)

def delete_record(model_name, record_id):
    """Deletes a record by its ID from the specified model's table."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(f"DELETE FROM {model_name} WHERE id = ?", (record_id,))
        conn.commit()
        return cursor.rowcount > 0, None # True if a row was deleted
    except sqlite3.Error as e:
        return False, str(e)

# --- 2. Flask Application Setup ---
app = Flask(__name__)
app.teardown_appcontext(close_db_connection) # Register function to close DB connection

def load_api_config(file_path):
    """Loads the API configuration from a JSON file."""
    if not os.path.exists(file_path):
        print(f"Error: Configuration file '{file_path}' not found. Please create it.")
        sys.exit(1)
    with open(file_path, 'r') as f:
        return json.load(f)

def generate_api_routes(app, config):
    """
    Dynamically generates Flask routes based on the loaded configuration.
    It creates a generic handler function and maps it to various paths and methods.
    """
    for endpoint_config in config:
        path = endpoint_config['path']
        model_name = endpoint_config['model']
        methods = endpoint_config['methods']
        
        # Determine the name of the ID parameter in the path, if any (e.g., 'user_id' from '/users/<int:user_id>')
        id_param_name = None
        match = re.search(r'<[^:]+:([^>]+)>', path)
        if match:
            id_param_name = match.group(1)

        # Create a unique endpoint name for Flask's internal routing
        # This is important to avoid "AssertionError: View function mapping is overwriting an existing endpoint"
        endpoint_name = f"{model_name}_{path.replace('/', '_').replace('<', '').replace('>', '').replace(':', '')}_{'_'.join(methods).lower()}"
        
        # Define the core handler logic that performs CRUD operations
        def generic_resource_handler(model=model_name, id_param_name_closure=id_param_name, **kwargs):
            # Extract the actual ID value from Flask's keyword arguments if it exists in the path
            record_id = kwargs.get(id_param_name_closure) if id_param_name_closure else None

            if request.method == 'GET':
                if record_id is None:
                    # GET /model (get all records)
                    records = get_all_records(model)
                    return jsonify(records), 200
                else:
                    # GET /model/<id> (get single record)
                    record = get_record_by_id(model, record_id)
                    if record:
                        return jsonify(record), 200
                    else:
                        return jsonify({"message": f"{model.capitalize()} with ID {record_id} not found"}), 404

            elif request.method == 'POST':
                if record_id is not None:
                    return jsonify({"message": "Cannot POST to a specific ID endpoint. Use /model instead."}), 405
                data = request.get_json()
                if not data:
                    return jsonify({"message": "Request body must be valid JSON"}), 400
                new_id, error = create_record(model, data)
                if new_id:
                    data['id'] = new_id # Add the new ID to the response
                    return jsonify(data), 201
                else:
                    return jsonify({"message": f"Failed to create {model}: {error}"}), 400

            elif request.method == 'PUT':
                if record_id is None:
                    return jsonify({"message": "PUT requires a specific ID (e.g., /model/123)"}), 405
                data = request.get_json()
                if not data:
                    return jsonify({"message": "Request body must be valid JSON"}), 400
                
                updated, error = update_record(model, record_id, data)
                if updated:
                    # Fetch the updated record to return its current state
                    updated_record = get_record_by_id(model, record_id)
                    return jsonify(updated_record), 200
                elif error == "Record not found.":
                    return jsonify({"message": f"{model.capitalize()} with ID {record_id} not found"}), 404
                else:
                    return jsonify({"message": f"Failed to update {model.capitalize()} with ID {record_id}: {error}"}), 400

            elif request.method == 'DELETE':
                if record_id is None:
                    return jsonify({"message": "DELETE requires a specific ID (e.g., /model/123)"}), 405
                deleted, error = delete_record(model, record_id)
                if deleted:
                    return '', 204 # No content for successful deletion
                elif error == "Record not found.":
                    return jsonify({"message": f"{model.capitalize()} with ID {record_id} not found"}), 404
                else:
                    return jsonify({"message": f"Failed to delete {model.capitalize()} with ID {record_id}: {error}"}), 400
            
            return jsonify({"message": "Method Not Allowed"}), 405

        # Add the URL rule to the Flask application
        app.add_url_rule(
            path,
            endpoint=endpoint_name, # Unique endpoint name
            view_func=generic_resource_handler,
            methods=methods
        )
        print(f"Registered route: {path} (Model: '{model_name}', Methods: {', '.join(methods)})")

# --- Main Execution Block ---
if __name__ == '__main__':
    print("Starting Dynamic API Builder...")
    
    # 1. Load API configuration from JSON file
    api_config = load_api_config(CONFIG_FILE)

    # 2. Initialize the SQLite database based on the loaded config
    init_db(api_config)

    # 3. Dynamically generate and register API routes with Flask
    print("\nGenerating API routes:")
    generate_api_routes(app, api_config)

    print("\nDynamic API generated successfully!")
    print(f"Database file: {DATABASE_FILE}")
    print("\nTo test your API, run this script and then use a tool like curl or Postman.")
    print("Example commands below.")

    # 4. Run the Flask application
    # For development, debug=True is useful. In production, use a WSGI server (e.g., Gunicorn).
    app.run(debug=True, port=5000)