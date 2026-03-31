import io
import re
import fitz  # PyMuPDF
import docx
import spacy
from fastapi import FastAPI, UploadFile, File, HTTPException
from pydantic import BaseModel
from typing import List, Optional

app = FastAPI(title="Siemens Resume Intelligence API")

# Load NLP model
nlp = spacy.load("en_core_web_sm")

# --- Data Models ---
class ResumeSummary(BaseModel):
    filename: str
    email: Optional[str]
    skills: List[str]
    education: List[str]
    word_count: int
    skill_density: float

# --- Helper Functions ---
def extract_text_from_pdf(file_bytes):
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    text = ""
    for page in doc:
        text += page.get_text()
    return text

def extract_text_from_docx(file_bytes):
    doc = docx.Document(io.BytesIO(file_bytes))
    return "\n".join([para.text for para in doc.paragraphs])

def parse_resume_logic(text):
    doc = nlp(text)
    
    # 1. Simple Email Extraction using Regex
    email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+', text)
    email = email_match.group(0) if email_match else None

    # 2. Skill Extraction (Using a predefined list for demonstration)
    # In a real scenario, you'd use a larger dictionary or a trained NER model
    skill_bank = ["Python", "Java", "C++", "Docker", "Kubernetes", "AWS", "SAP", "Project Management", "Agile"]
    found_skills = [skill for skill in skill_bank if skill.lower() in text.lower()]

    # 3. Education Extraction (Looking for keywords)
    edu_keywords = ["Bachelor", "Master", "PhD", "University", "B.S.", "M.S.", "Degree"]
    education = []
    for sent in doc.sents:
        if any(kw in sent.text for kw in edu_keywords):
            education.append(sent.text.strip())

    # 4. Metrics
    word_count = len(text.split())
    density = (len(found_skills) / word_count * 100) if word_count > 0 else 0

    return {
        "email": email,
        "skills": list(set(found_skills)),
        "education": education[:3], # Limit to top 3 findings
        "word_count": word_count,
        "skill_density": round(density, 2)
    }

# --- API Endpoints ---
@app.post("/parse-resume/", response_model=ResumeSummary)
async def parse_resume(file: UploadFile = File(...)):
    content = await file.read()
    
    if file.filename.endswith(".pdf"):
        text = extract_text_from_pdf(content)
    elif file.filename.endswith(".docx"):
        text = extract_text_from_docx(content)
    else:
        raise HTTPException(status_code=400, detail="Unsupported file format. Please upload PDF or DOCX.")

    parsed_data = parse_resume_logic(text)
    
    return ResumeSummary(
        filename=file.filename,
        **parsed_data
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)