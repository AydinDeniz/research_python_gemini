# app.py
import os
import uuid
from datetime import datetime, timedelta
from flask import Flask, request, redirect, url_for, flash, render_template, send_from_directory, abort
from werkzeug.utils import secure_filename

# --- Configuration ---
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif', 'zip', 'docx', 'xlsx', 'pptx'}
TEMP_URL_EXPIRATION_MINUTES = 10
MAX_DOWNLOADS_PER_LINK = 1

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['SECRET_KEY'] = 'your_super_secret_key_change_this_for_production!' # Required for flash messages
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024 # 16 MB max file size

# In-memory store for file metadata.
# In a production app, this would be a database (e.g., Redis, PostgreSQL)
# to persist data across app restarts and scale.
# Structure: {token: {"original_filename": str, "stored_filename": str,
#                      "upload_time": datetime, "expires_at": datetime,
#                      "download_count": int, "max_downloads": int}}
uploaded_files_metadata = {}

# --- Helper Function: Check Allowed File Extensions ---
def allowed_file(filename):
    """
    Checks if the uploaded file has an allowed extension.
    """
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- Routes ---

@app.route('/', methods=['GET'])
def upload_form():
    """
    Renders the HTML form for uploading a file.
    """
    return render_template('upload.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    """
    Handles the POST request for file upload.
    Performs security checks, saves the file, and generates a temporary URL.
    """
    if 'file' not in request.files:
        flash('No file part', 'danger')
        return redirect(url_for('upload_form'))

    file = request.files['file']

    if file.filename == '':
        flash('No selected file', 'warning')
        return redirect(url_for('upload_form'))

    if file and allowed_file(file.filename):
        original_filename = file.filename
        # Securely sanitize the filename to prevent path traversal attacks
        stored_filename = secure_filename(original_filename)
        
        # Ensure the UPLOAD_FOLDER exists
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
        
        # Generate a unique token for this download link
        token = uuid.uuid4().hex
        
        # Save the file to the designated upload folder
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], stored_filename)
        file.save(file_path)
        
        # Store metadata for the temporary link
        upload_time = datetime.utcnow()
        expires_at = upload_time + timedelta(minutes=TEMP_URL_EXPIRATION_MINUTES)
        
        uploaded_files_metadata[token] = {
            "original_filename": original_filename,
            "stored_filename": stored_filename,
            "upload_time": upload_time,
            "expires_at": expires_at,
            "download_count": 0,
            "max_downloads": MAX_DOWNLOADS_PER_LINK
        }
        
        flash('File successfully uploaded and temporary link generated!', 'success')
        return redirect(url_for('show_uploaded_link', token=token))
    else:
        flash(f'Allowed file types are: {", ".join(ALLOWED_EXTENSIONS)}', 'danger')
        return redirect(url_for('upload_form'))

@app.route('/uploaded/<token>')
def show_uploaded_link(token):
    """
    Displays the temporary download link to the user.
    """
    file_info = uploaded_files_metadata.get(token)
    if not file_info:
        abort(404, description="Link not found or already expired.")
    
    download_url = url_for('download_file', token=token, _external=True)
    return render_template('uploaded.html', download_url=download_url, file_info=file_info)

@app.route('/download/<token>')
def download_file(token):
    """
    Serves the file associated with the token, performing expiration checks.
    """
    file_info = uploaded_files_metadata.get(token)

    if not file_info:
        # Link not found, or possibly cleaned up by a background process (not implemented here)
        return render_template('error.html', message="Download link is invalid or has expired."), 404

    # Check for time expiration
    if datetime.utcnow() > file_info['expires_at']:
        # Remove from metadata to prevent further access
        uploaded_files_metadata.pop(token, None)
        return render_template('error.html', message="Download link has expired due to time limit."), 410 # 410 Gone

    # Check for download count expiration
    if file_info['download_count'] >= file_info['max_downloads']:
        # Remove from metadata to prevent further access
        uploaded_files_metadata.pop(token, None)
        return render_template('error.html', message="Download link has expired after one use."), 410 # 410 Gone

    # If valid, increment download count and serve the file
    file_info['download_count'] += 1
    
    # After one download, if max_downloads is 1, remove the link immediately.
    # This ensures the "after one download" rule is strictly enforced.
    if file_info['download_count'] >= file_info['max_downloads']:
        # Optionally, you could also delete the file from disk here if it's truly
        # a one-time use and no longer needed. For this demo, we'll just remove the metadata.
        # os.remove(os.path.join(app.config['UPLOAD_FOLDER'], file_info['stored_filename']))
        uploaded_files_metadata.pop(token, None)

    try:
        return send_from_directory(
            app.config['UPLOAD_FOLDER'],
            file_info['stored_filename'],
            as_attachment=True,
            download_name=file_info['original_filename'] # Use original name for download
        )
    except FileNotFoundError:
        # This should ideally not happen if file.save was successful
        return render_template('error.html', message="File not found on server."), 500

# --- Error Handlers ---
@app.errorhandler(404)
def page_not_found(e):
    return render_template('error.html', message="Page not found."), 404

@app.errorhandler(413) # Request Entity Too Large
def request_entity_too_large(e):
    flash(f"File too large. Max size is {app.config['MAX_CONTENT_LENGTH'] / (1024 * 1024)} MB.", 'danger')
    return redirect(url_for('upload_form'))

# --- Run the Application ---
if __name__ == '__main__':
    # Ensure the upload folder exists on startup
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    # In a production environment, set debug=False
    app.run(debug=True)