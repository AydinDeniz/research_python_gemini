# models.py
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationship to ActivityLog
    activities = db.relationship('ActivityLog', backref='user', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<User {self.username}>'

class ActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    action = db.Column(db.String(255), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<ActivityLog {self.user.username} - {self.action} at {self.timestamp}>'
# forms.py
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, BooleanField
from wtforms.validators import DataRequired, Length, EqualTo, ValidationError
from models import User

class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=2, max=80)])
    password = PasswordField('Password', validators=[DataRequired()])
    remember_me = BooleanField('Remember Me')
    submit = SubmitField('Login')

class RegisterForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=2, max=80)])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField('Confirm Password', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('Register')

    def validate_username(self, username):
        user = User.query.filter_by(username=username.data).first()
        if user:
            raise ValidationError('That username is already taken. Please choose a different one.')

class ResetPasswordForm(FlaskForm):
    new_password = PasswordField('New Password', validators=[DataRequired(), Length(min=6)])
    confirm_new_password = PasswordField('Confirm New Password', validators=[DataRequired(), EqualTo('new_password')])
    submit = SubmitField('Reset Password')
# create_db.py
from app import app, db # Import app and db from your Flask app
from models import User, ActivityLog # Import your models

with app.app_context():
    db.create_all()
    print("Database tables created!")

    # Optional: Create an admin user if one doesn't exist
    if not User.query.filter_by(username='admin').first():
        admin_user = User(username='admin', is_admin=True)
        admin_user.set_password('adminpassword') # CHANGE THIS IN PRODUCTION!
        db.session.add(admin_user)
        db.session.commit()
        print("Default admin user 'admin' with password 'adminpassword' created.")
        print("Please change the admin password immediately after first login!")
    else:
        print("Admin user already exists.")
# app.py
import time
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, render_template, redirect, url_for, flash, request, session, abort
from flask_login import LoginManager, login_user, logout_user, current_user, login_required
from flask_sqlalchemy import SQLAlchemy

from config import Config
from models import db, User, ActivityLog # Import db and models from models.py
from forms import LoginForm, RegisterForm, ResetPasswordForm

# --- Flask App Initialization ---
app = Flask(__name__)
app.config.from_object(Config)

# --- Initialize Extensions ---
db.init_app(app) # Initialize SQLAlchemy with the app
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login' # Redirect to login page if not logged in
login_manager.login_message_category = 'info'
login_manager.login_message = 'Please log in to access this page.'

# --- User Loader for Flask-Login ---
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- Helper Function for Activity Logging ---
def log_activity(user_id, action):
    with app.app_context(): # Ensure we have an app context for DB operations
        activity = ActivityLog(user_id=user_id, action=action)
        db.session.add(activity)
        db.session.commit()

# --- Custom Decorator for Admin Access ---
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            flash('Access denied: Administrators only.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# --- Session Inactivity Middleware ---
@app.before_request
def before_request():
    session.permanent = True # Make session permanent, subject to LIFETIME
    app.permanent_session_lifetime = timedelta(seconds=app.config['PERMANENT_SESSION_LIFETIME'])

    if current_user.is_authenticated:
        # Check for inactivity
        last_activity = session.get('last_activity')
        if last_activity:
            elapsed = time.time() - last_activity
            if elapsed > app.config['SESSION_INACTIVITY_TIMEOUT']:
                logout_user()
                flash('You have been logged out due to inactivity.', 'info')
                return redirect(url_for('login'))
        
        # Update last activity timestamp
        session['last_activity'] = time.time()
    else:
        # Clear last_activity if not logged in
        if 'last_activity' in session:
            session.pop('last_activity')


# --- Routes ---

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('profile'))
    form = RegisterForm()
    if form.validate_on_submit():
        user = User(username=form.username.data)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash('Your account has been created! You can now log in.', 'success')
        log_activity(user.id, 'Registered new account')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('profile'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember_me.data)
            flash(f'Welcome, {user.username}!', 'success')
            log_activity(user.id, 'Logged in')
            # Redirect to the page user was trying to access, or to profile
            next_page = request.args.get('next')
            return redirect(next_page or url_for('profile'))
        else:
            flash('Login Unsuccessful. Please check username and password', 'danger')
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    log_activity(current_user.id, 'Logged out')
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html', user=current_user)

# --- Admin Routes ---

@app.route('/admin')
@admin_required
def admin_dashboard():
    return render_template('admin_dashboard.html')

@app.route('/admin/users')
@admin_required
def admin_users():
    users = User.query.all()
    return render_template('admin_users.html', users=users)

@app.route('/admin/reset_password/<int:user_id>', methods=['GET', 'POST'])
@admin_required
def admin_reset_password(user_id):
    user_to_reset = User.query.get_or_404(user_id)
    form = ResetPasswordForm()
    if form.validate_on_submit():
        user_to_reset.set_password(form.new_password.data)
        db.session.commit()
        flash(f'Password for user {user_to_reset.username} has been reset.', 'success')
        log_activity(current_user.id, f'Reset password for user {user_to_reset.username} (ID: {user_to_reset.id})')
        return redirect(url_for('admin_users'))
    return render_template('admin_reset_password.html', form=form, user=user_to_reset)

@app.route('/admin/activity_logs')
@admin_required
def admin_activity_logs():
    # Order by timestamp descending for most recent logs first
    logs = ActivityLog.query.order_by(ActivityLog.timestamp.desc()).all()
    return render_template('admin_activity_logs.html', logs=logs)

# --- Run the App ---
if __name__ == '__main__':
    # Ensure the app context is pushed before running the app
    # This is important for extensions like Flask-SQLAlchemy to work correctly
    with app.app_context():
        # You might want to run create_db.py separately or integrate it here
        # db.create_all() # Uncomment if you want to create tables on app start (not recommended for prod)
        pass # For this example, we assume create_db.py has been run.
    app.run(debug=True) # debug=True for development, set to False in production