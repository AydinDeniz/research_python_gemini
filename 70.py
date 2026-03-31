from flask import Flask, render_template
from flask_socketio import SocketIO, emit

app = Flask(__name__)
app.config['SECRET_KEY'] = 'siemens_secret_key'
socketio = SocketIO(app, cors_allowed_origins="*")

# This represents our "Source of Truth" document
document_state = {
    "content": "Welcome to the Siemens Collaborative Editor...",
    "version": 0
}

@app.route('/')
def index():
    return render_template('index.html')

@socketio.on('edit')
def handle_edit(data):
    """
    Data contains: {index, char, type, user_version}
    In a full OT implementation, we would transform the index 
    based on the difference between user_version and current version.
    """
    global document_state
    
    index = data['index']
    char = data['char']
    change_type = data['type']
    
    # Simplified 'Server-Wins' Transformation Logic
    content_list = list(document_state['content'])
    
    if change_type == 'insert':
        content_list.insert(index, char)
    elif change_type == 'delete':
        if 0 <= index < len(content_list):
            content_list.pop(index)
            
    document_state['content'] = "".join(content_list)
    document_state['version'] += 1
    
    # Broadcast the change to all other connected clients
    emit('update', {
        'content': document_state['content'],
        'version': document_state['version'],
        'originator': data['user_id']
    }, broadcast=True, include_self=False)

@socketio.on('join')
def handle_join():
    # Send the current state to the newly joined user
    emit('init', document_state)

if __name__ == '__main__':
    socketio.run(app, debug=True)
<!DOCTYPE html>
<html>
<head>
    <title>Siemens CollabEdit</title>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.0.1/socket.io.js"></script>
    <style>
        body { font-family: 'Segoe UI', sans-serif; padding: 20px; background: #f0f4f5; }
        #editor { width: 100%; height: 300px; font-size: 16px; padding: 10px; border: 2px solid #005f6a; }
        .status { color: #005f6a; font-weight: bold; margin-bottom: 10px; }
    </style>
</head>
<body>
    <div class="status">🌐 Siemens Real-Time Collaboration Mode</div>
    <textarea id="editor" placeholder="Start typing..."></textarea>

    <script>
        const socket = io();
        const editor = document.getElementById('editor');
        const userId = Math.random().toString(36).substring(7);

        // Initialize document
        socket.emit('join');
        socket.on('init', (data) => {
            editor.value = data.content;
        });

        // Listen for updates from others
        socket.on('update', (data) => {
            const start = editor.selectionStart;
            const end = editor.selectionEnd;
            editor.value = data.content;
            // Restore cursor position
            editor.setSelectionRange(start, end);
        });

        // Capture local edits
        editor.addEventListener('input', (e) => {
            const data = {
                index: editor.selectionStart - 1,
                char: e.data,
                type: e.inputType === 'deleteContentBackward' ? 'delete' : 'insert',
                user_id: userId
            };
            socket.emit('edit', data);
        });
    </script>
</body>
</html>