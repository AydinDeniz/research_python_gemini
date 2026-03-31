import sys
import uuid
import requests
import subprocess
import datetime
import uvicorn
import typer
from typing import List, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from elasticsearch import Elasticsearch
from apscheduler.schedulers.background import BackgroundScheduler

app = FastAPI()
cli = typer.Typer()
es = Elasticsearch("http://localhost:9200")
scheduler = BackgroundScheduler()
scheduler.start()

INDEX_NAME = "script_execution_logs"

class ScriptTask(BaseModel):
    url: str
    args: List[str] = []
    schedule_cron: Optional[str] = None

def run_and_log(url: str, args: List[str]):
    exec_id = str(uuid.uuid4())
    start_time = datetime.datetime.utcnow()
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        script_content = response.text
        
        process = subprocess.run(
            [sys.executable, "-c", script_content] + args,
            capture_output=True,
            text=True
        )
        
        log_entry = {
            "execution_id": exec_id,
            "url": url,
            "args": args,
            "stdout": process.stdout,
            "stderr": process.stderr,
            "exit_code": process.returncode,
            "timestamp": start_time,
            "duration_seconds": (datetime.datetime.utcnow() - start_time).total_seconds()
        }
    except Exception as e:
        log_entry = {
            "execution_id": exec_id,
            "url": url,
            "args": args,
            "error": str(e),
            "exit_code": -1,
            "timestamp": start_time
        }

    es.index(index=INDEX_NAME, document=log_entry)
    return log_entry

@app.post("/execute")
async def execute_now(task: ScriptTask):
    return run_and_log(task.url, task.args)

@app.post("/schedule")
async def schedule_task(task: ScriptTask):
    if not task.schedule_cron:
        raise HTTPException(status_code=400, detail="schedule_cron is required")
    
    job_id = str(uuid.uuid4())
    cron_parts = task.schedule_cron.split()
    if len(cron_parts) != 5:
        raise HTTPException(status_code=400, detail="Invalid cron format")

    scheduler.add_job(
        run_and_log,
        'cron',
        args=[task.url, task.args],
        id=job_id,
        minute=cron_parts[0],
        hour=cron_parts[1],
        day=cron_parts[2],
        month=cron_parts[3],
        day_of_week=cron_parts[4]
    )
    return {"job_id": job_id, "status": "scheduled"}

@app.get("/logs")
async def get_logs(url: Optional[str] = None, exit_code: Optional[int] = None):
    query = {"bool": {"must": []}}
    if url:
        query["bool"]["must"].append({"term": {"url.keyword": url}})
    if exit_code is not None:
        query["bool"]["must"].append({"term": {"exit_code": exit_code}})
    
    if not query["bool"]["must"]:
        query = {"match_all": {}}
        
    res = es.search(index=INDEX_NAME, query=query, sort=[{"timestamp": "desc"}])
    return [hit["_source"] for hit in res["hits"]["hits"]]

@app.post("/rerun/{execution_id}")
async def rerun(execution_id: str):
    res = es.search(index=INDEX_NAME, query={"term": {"execution_id.keyword": execution_id}})
    hits = res["hits"]["hits"]
    if not hits:
        raise HTTPException(status_code=404, detail="Execution log not found")
    
    source = hits[0]["_source"]
    return run_and_log(source["url"], source["args"])

@cli.command()
def serve(port: int = 8000):
    uvicorn.run(app, host="0.0.0.0", port=port)

@cli.command()
def run(url: str, args: List[str] = typer.Argument(None)):
    result = run_and_log(url, args or [])
    typer.echo(f"Execution ID: {result['execution_id']}")
    typer.echo(f"Exit Code: {result['exit_code']}")
    typer.echo(f"Output: {result.get('stdout', '')}")

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ["serve", "run"]:
        cli()
    else:
        uvicorn.run(app, host="0.0.0.0", port=8000)