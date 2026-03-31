import os
from celery import Celery
from moviepy.editor import VideoFileClip
from pygifsicle import optimize

# Initialize Celery
celery_app = Celery('tasks', broker='redis://localhost:6379/0', backend='redis://localhost:6379/0')

@celery_app.task(bind=True)
def convert_video_to_gif(self, input_path, output_path):
    self.update_state(state='PROGRESS', meta={'percent': 10})
    
    # 1. Load video and convert to GIF
    clip = VideoFileClip(input_path).resize(width=480) # Resize to keep it manageable
    
    # We use a temporary unoptimized path
    temp_gif = output_path.replace(".gif", "_temp.gif")
    clip.write_gif(temp_gif, fps=10, logger=None)
    
    self.update_state(state='PROGRESS', meta={'percent': 60})
    
    # 2. Optimize using Gifsicle
    optimize(temp_gif, output_path)
    
    # 3. Cleanup
    os.remove(temp_gif)
    os.remove(input_path)
    
    return {"status": "Completed", "result_url": f"/download/{os.path.basename(output_path)}"}
import os
import uuid
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from tasks import celery_app, convert_video_to_gif

app = FastAPI(title="Siemens Video2GIF Service")

UPLOAD_DIR = "uploads"
OUTPUT_DIR = "outputs"
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

@app.post("/upload/")
async def upload_video(file: UploadFile = File(...)):
    file_id = str(uuid.uuid4())
    input_path = os.path.join(UPLOAD_DIR, f"{file_id}_{file.filename}")
    output_filename = f"{file_id}.gif"
    output_path = os.path.join(OUTPUT_DIR, output_filename)

    with open(input_path, "wb") as buffer:
        buffer.write(await file.read())

    # Trigger background task
    task = convert_video_to_gif.delay(input_path, output_path)
    
    return {"task_id": task.id, "message": "Processing started"}

@app.get("/status/{task_id}")
async def get_status(task_id: str):
    task_result = celery_app.AsyncResult(task_id)
    
    if task_result.state == 'PENDING':
        response = {"state": task_result.state, "progress": 0}
    elif task_result.state == 'PROGRESS':
        response = {"state": task_result.state, "progress": task_result.info.get('percent')}
    elif task_result.state == 'SUCCESS':
        response = {"state": task_result.state, "progress": 100, "result": task_result.result}
    else:
        response = {"state": task_result.state, "error": str(task_result.info)}
        
    return response

@app.get("/download/{filename}")
async def download_gif(filename: str):
    path = os.path.join(OUTPUT_DIR, filename)
    if os.path.exists(path):
        return FileResponse(path, media_type="image/gif")
    raise HTTPException(status_code=404, detail="File not found")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)