import datetime
import logging
from fastapi import FastAPI, HTTPException
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import create_all, Column, Integer, String, DateTime, Text, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

# --- Database Setup ---
DATABASE_URL = "sqlite:///./siemens_jobs.db"
Base = declarative_base()
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)

class JobLog(Base):
    __tablename__ = "job_logs"
    id = Column(Integer, primary_key=True, index=True)
    job_name = Column(String)
    status = Column(String) # SUCCESS or ERROR
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
    message = Column(Text)

Base.metadata.create_all(bind=engine)

# --- Scheduler Logic ---
scheduler = BackgroundScheduler()
scheduler.start()

app = FastAPI(title="Siemens Background Task Manager")

def run_task(job_name: str, command: str):
    """The actual function executed by the scheduler."""
    db = SessionLocal()
    start_time = datetime.datetime.now()
    try:
        # In a real scenario, you might use subprocess.run(command)
        print(f"🏗️ Executing Job: {job_name} (Cmd: {command})")
        
        # Simulate work
        log_entry = JobLog(
            job_name=job_name, 
            status="SUCCESS", 
            message=f"Executed command: {command}"
        )
    except Exception as e:
        log_entry = JobLog(
            job_name=job_name, 
            status="ERROR", 
            message=str(e)
        )
    finally:
        db.add(log_entry)
        db.commit()
        db.close()

# --- API Endpoints ---

@app.post("/jobs/submit")
async def submit_job(name: str, cron: str, cmd: str):
    """
    Submit a new recurring job.
    Example cron: '0 0 * * *' (Every midnight)
    """
    try:
        trigger = CronTrigger.from_crontab(cron)
        scheduler.add_job(
            run_task, 
            trigger, 
            args=[name, cmd], 
            id=name, 
            replace_existing=True
        )
        return {"message": f"Job '{name}' scheduled successfully with cron '{cron}'"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid cron syntax: {e}")

@app.get("/jobs/history")
async def get_history(limit: int = 20):
    """Retrieve the latest execution logs."""
    db = SessionLocal()
    logs = db.query(JobLog).order_by(JobLog.timestamp.desc()).limit(limit).all()
    db.close()
    return logs

@app.get("/jobs/active")
async def list_active_jobs():
    """List all currently scheduled jobs."""
    jobs = []
    for j in scheduler.get_jobs():
        jobs.append({
            "id": j.id,
            "next_run_time": str(j.next_run_time),
            "trigger": str(j.trigger)
        })
    return jobs

@app.delete("/jobs/{name}")
async def delete_job(name: str):
    """Remove a job from the scheduler."""
    try:
        scheduler.remove_job(name)
        return {"message": f"Job '{name}' deleted."}
    except:
        raise HTTPException(status_code=404, detail="Job not found")