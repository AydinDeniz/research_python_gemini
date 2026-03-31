from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class Job(db.Model):
    __tablename__ = 'jobs'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(50), nullable=False)
    script_name = db.Column(db.String(255))
    status = db.Column(db.String(20), default='PENDING') # PENDING, RUNNING, SUCCESS, FAILED
    stdout = db.Column(db.Text)
    stderr = db.Column(db.Text)
    exit_code = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    finished_at = db.Column(db.DateTime)
    
import os
import subprocess
import shutil
from celery import Celery
from models import db, Job
from datetime import datetime

celery_app = Celery('tasks', broker='redis://localhost:6379/0')

@celery_app.task(bind=True)
def execute_python_script(self, job_id, script_path, env_vars):
    # 1. Setup working directory
    job = Job.query.get(job_id)
    work_dir = f"./workdirs/job_{job_id}"
    os.makedirs(work_dir, exist_ok=True)
    
    # Move script to workdir
    script_dest = os.path.join(work_dir, "task.py")
    shutil.move(script_path, script_dest)
    
    job.status = 'RUNNING'
    db.session.commit()

    try:
        # 2. Execute with isolation
        result = subprocess.run(
            ["python3", "task.py"],
            cwd=work_dir,
            env={**os.environ, **env_vars},
            capture_output=True,
            text=True,
            timeout=300 # 5-minute safety timeout
        )
        
        # 3. Capture Results
        job.stdout = result.stdout
        job.stderr = result.stderr
        job.exit_code = result.returncode
        job.status = 'SUCCESS' if result.returncode == 0 else 'FAILED'
        
    except subprocess.TimeoutExpired as e:
        job.status = 'FAILED'
        job.stderr = "Job timed out after 300 seconds."
    except Exception as e:
        job.status = 'FAILED'
        job.stderr = str(e)
    finally:
        job.finished_at = datetime.utcnow()
        db.session.commit()
        # Optional: Cleanup work_dir or keep for artifacts
from flask import Flask, request, jsonify
from flask_httpauth import HTTPTokenAuth
from models import db, Job
from tasks import execute_python_script
import os

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://user:pass@localhost/siemens_jobs'
db.init_app(app)

auth = HTTPTokenAuth(scheme='Bearer')
tokens = {"siemens-internal-key": "engineer_alpha"}

@auth.verify_token
def verify_token(token):
    return tokens.get(token)

@app.post("/jobs/submit")
@auth.login_required
def submit_job():
    if 'script' not in request.files:
        return jsonify({"error": "No script uploaded"}), 400
    
    file = request.files['script']
    user_id = auth.current_user()
    
    # Create DB entry
    new_job = Job(user_id=user_id, script_name=file.filename)
    db.session.add(new_job)
    db.session.commit()
    
    # Save file temporarily
    temp_path = f"/tmp/{new_job.id}_{file.filename}"
    file.save(temp_path)
    
    # Enqueue task
    env_vars = request.form.get('env', {}) # Expecting JSON string
    execute_python_script.delay(new_job.id, temp_path, env_vars)
    
    return jsonify({"job_id": new_job.id, "status": "Enqueued"}), 202

@app.get("/jobs/<int:job_id>")
@auth.login_required
def get_job_status(job_id):
    job = Job.query.get_or_404(job_id)
    return jsonify({
        "id": job.id,
        "status": job.status,
        "exit_code": job.exit_code,
        "stdout": job.stdout,
        "stderr": job.stderr
    })

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)