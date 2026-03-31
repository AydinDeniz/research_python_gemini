import os
from datetime import datetime, timedelta
from flask import Flask, render_template, redirect, url_for, request, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)

# --- Configuration ---
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'siemens-ultra-secret-key')
# Replace with your actual PostgreSQL credentials
app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://user:password@localhost/siemens_db'
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(minutes=15) # Session Expiry

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# --- Models ---

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    
class ActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    action = db.Column(db.String(200))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

# --- Helpers & Decorators ---

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            flash("Access denied: Administrator privileges required.", "danger")
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

def log_activity(action):
    if current_user.is_authenticated:
        new_log = ActivityLog(user_id=current_user.id, action=action)
        db.session.add(new_log)
        db.session.commit()

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- Routes ---

@app.before_request
def handle_session_expiry():
    session.permanent = True # Enable the 15-minute timeout
    app.permanent_session_lifetime = timedelta(minutes=15)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form['username']).first()
        if user and check_password_hash(user.password_hash, request.form['password']):
            login_user(user)
            log_activity("Logged in")
            return redirect(url_for('dashboard'))
        flash("Invalid credentials", "danger")
    return '''
        <form method="post">
            Username: <input name="username"><br>
            Password: <input type="password" name="password"><br>
            <button type="submit">Login</button>
        </form>
    '''

@app.route('/dashboard')
@login_required
def dashboard():
    return f"Hello {current_user.username}! <a href='/logout'>Logout</a>"

@app.route('/admin/logs')
@login_required
@admin_required
def view_logs():
    logs = ActivityLog.query.order_by(ActivityLog.timestamp.desc()).all()
    log_list = "".join([f"<li>{log.timestamp}: User {log.user_id} - {log.action}</li>" for log in logs])
    return f"<h1>Activity Logs</h1><ul>{log_list}</ul>"

@app.route('/admin/reset-password', methods=['POST'])
@login_required
@admin_required
def reset_password():
    target_username = request.form['username']
    new_pwd = request.form['new_password']
    user = User.query.filter_by(username=target_username).first()
    if user:
        user.password_hash = generate_password_hash(new_pwd)
        db.session.commit()
        log_activity(f"Reset password for user: {target_username}")
        return f"Password for {target_username} updated."
    return "User not found."

@app.route('/logout')
@login_required
def logout():
    log_activity("Logged out")
    logout_user()
    return redirect(url_for('login'))

if __name__ == '__main__':
    with app.app_context():
        db.create_all() # Initialize DB tables
    app.run(debug=True)