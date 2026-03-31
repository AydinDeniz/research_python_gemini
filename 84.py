from sqlalchemy import Column, Integer, String, Float, Text, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

DATABASE_URL = "postgresql://user:password@localhost/transcript_db"

Base = declarative_base()

class TranscriptEntry(Base):
    __tablename__ = "transcripts"
    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String)
    speaker = Column(String)
    start_time = Column(Float)
    end_time = Column(Float)
    text = Column(Text)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(bind=engine)
import os
import torch
import whisper
from fastapi import FastAPI, UploadFile, File, Depends
from sqlalchemy.orm import Session
from pyannote.audio import Pipeline
from models import SessionLocal, TranscriptEntry

app = FastAPI(title="Siemens Audio Intelligence Service")

# --- Initialize Models ---
# Note: Pyannote requires a Hugging Face token
HF_TOKEN = "YOUR_HUGGING_FACE_TOKEN"
diarization_pipeline = Pipeline.from_pretrained(
    "pyannote/speaker-diarization-3.1", 
    use_auth_token=HF_TOKEN
)

# Load Whisper model (base is fast, large-v3 is most accurate)
whisper_model = whisper.load_model("base")

# Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.post("/process-audio/")
async def process_audio(file: UploadFile = File(...), db: Session = Depends(get_db)):
    # 1. Save uploaded file temporarily
    temp_path = f"temp_{file.filename}"
    with open(temp_path, "wb") as buffer:
        buffer.write(await file.read())

    try:
        # 2. Perform Speaker Diarization
        # This identifies 'who' speaks 'when'
        diarization = diarization_pipeline(temp_path)
        
        # 3. Transcribe with Whisper
        # We transcribe the whole file first for context/efficiency
        result = whisper_model.transcribe(temp_path, verbose=False)
        segments = result['segments']

        # 4. Align Whisper segments with Pyannote speakers
        # Simple alignment: assign speaker based on the start time of the segment
        final_entries = []
        for seg in segments:
            start = seg['start']
            end = seg['end']
            text = seg['text'].strip()
            
            # Find which speaker was active at this 'start' time
            current_speaker = "Unknown"
            for turn, _, speaker in diarization.itertracks(yield_label=True):
                if turn.start <= start <= turn.end:
                    current_speaker = speaker
                    break
            
            db_entry = TranscriptEntry(
                filename=file.filename,
                speaker=current_speaker,
                start_time=start,
                end_time=end,
                text=text
            )
            db.add(db_entry)
            final_entries.append({
                "speaker": current_speaker,
                "start": start,
                "end": end,
                "text": text
            })

        db.commit()
        return {"filename": file.filename, "transcript": final_entries}

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)