# app.py
import os
from flask import Flask, request, redirect, url_for, flash, render_template, send_from_directory
from werkzeug.utils import secure_filename

# --- Configuration ---
# Folder to store uploaded images. This will be created in the project root.
UPLOAD_FOLDER = 'uploads'
# Allowed file extensions for security. Only images are permitted.
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
# A secret key is required for Flask's session management and flash messages.
# Change this to a strong, random string in a production environment!
app.config['SECRET_KEY'] = 'your_super_secret_key_change_this_for_production!'
# Max content length for uploads (e.g., 16 MB). Prevents large file attacks.
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024 # 16 Megabytes

# --- Helper Function: Check Allowed File Extensions ---
def allowed_file(filename):
    """
    Checks if the uploaded file has an allowed extension.
    It's crucial to check the extension on the server side.
    """
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- Routes ---

@app.route('/', methods=['GET'])
def upload_form():
    """
    Renders the HTML form for uploading an image.
    """
    return render_template('upload.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    """
    Handles the POST request for file upload.
    Performs security checks and saves the file.
    """
    # 1. Check if the POST request has the file part
    if 'file' not in request.files:
        flash('No file part', 'danger')
        return redirect(url_for('upload_form'))

    file = request.files['file']

    # 2. Check if a file was actually selected
    if file.filename == '':
        flash('No selected file', 'warning')
        return redirect(url_for('upload_form'))

    # 3. Check if the file is allowed and save it securely
    if file and allowed_file(file.filename):
        # Securely sanitize the filename to prevent path traversal attacks
        filename = secure_filename(file.filename)
        
        # Ensure the UPLOAD_FOLDER exists
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
        
        # Save the file to the designated upload folder
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        
        flash('File successfully uploaded!', 'success')
        # Redirect to the preview page for the uploaded file
        return redirect(url_for('uploaded_file', filename=filename))
    else:
        flash('Allowed image types are PNG, JPG, JPEG, GIF.', 'danger')
        return redirect(url_for('upload_form'))

@app.route('/preview/<filename>')
def uploaded_file(filename):
    """
    Renders the preview page, displaying the uploaded image.
    """
    # Pass the filename to the template for display
    return render_template('preview.html', filename=filename)

@app.route('/uploads/<filename>')
def serve_uploaded_file(filename):
    """
    Serves the static uploaded files from the UPLOAD_FOLDER.
    This route is used by the <img> tag in preview.html.
    """
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# --- Run the Application ---
if __name__ == '__main__':
    # In a production environment, set debug=False
    app.run(debug=True)