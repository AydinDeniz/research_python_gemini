import os
import time
import fitz  # PyMuPDF
from docx import Document
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional
from fastapi import FastAPI, Query
from pydantic import BaseModel

app = FastAPI(title="Siemens DocMeta Scanner")

# --- Models ---
class DocMetadata(BaseModel):
    filename: str
    title: Optional[str] = "Unknown"
    author: Optional[str] = "Unknown"
    created_at: Optional[str] = "Unknown"
    file_size_kb: float

# --- Extraction Logic ---
def extract_metadata(filepath: str) -> Optional[DocMetadata]:
    """Extracts metadata based on file extension."""
    try:
        ext = os.path.splitext(filepath)[1].lower()
        stats = os.stat(filepath)
        size_kb = round(stats.st_size / 1024, 2)
        
        title, author, created = "Unknown", "Unknown", "Unknown"

        if ext == ".pdf":
            with fitz.open(filepath) as doc:
                meta = doc.metadata
                title = meta.get("title") or os.path.basename(filepath)
                author = meta.get("author") or "Siemens Author"
                created = meta.get("creationDate") or "Unknown"
        
        elif ext == ".docx":
            doc = Document(filepath)
            prop = doc.core_properties
            title = prop.title or os.path.basename(filepath)
            author = prop.author or "Siemens Author"
            created = str(prop.created) if prop.created else "Unknown"
        
        else:
            return None # Skip unsupported types

        return DocMetadata(
            filename=os.path.basename(filepath),
            title=title,
            author=author,
            created_at=created,
            file_size_kb=size_kb
        )
    except Exception as e:
        print(f"❌ Error processing {filepath}: {e}")
        return None

# --- In-Memory Store ---
# In a production Siemens app, you'd use PostgreSQL or Elasticsearch!
document_index: List[DocMetadata] = []

@app.on_event("startup")
def scan_directory():
    """Scans the 'documents' folder on startup using threads."""
    doc_path = "./documents"
    if not os.path.exists(doc_path):
        os.makedirs(doc_path)
        print(f"📁 Created {doc_path} folder. Add some PDFs/DOCX files!")
        return

    files = [os.path.join(doc_path, f) for f in os.listdir(doc_path) 
             if f.endswith(('.pdf', '.docx'))]
    
    print(f"🚀 Starting concurrent scan of {len(files)} files...")
    start_time = time.time()

    # Using ThreadPoolExecutor for I/O bound tasks
    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(executor.map(extract_metadata, files))
    
    # Filter out None results and update index
    global document_index
    document_index = [r for r in results if r is not None]
    
    end_time = time.time()
    print(f"✅ Scan complete in {round(end_time - start_time, 2)}s")

# --- API Endpoints ---

@app.get("/documents", response_model=List[DocMetadata])
def get_documents(
    skip: int = 0, 
    limit: int = 10, 
    author: Optional[str] = None,
    title_query: Optional[str] = None
):
    """
    Returns paginated and filtered document metadata.
    Example: /documents?limit=5&author=Siemens
    """
    filtered_list = document_index

    if author:
        filtered_list = [d for d in filtered_list if author.lower() in d.author.lower()]
    
    if title_query:
        filtered_list = [d for d in filtered_list if title_query.lower() in d.title.lower()]

    # Apply Pagination
    return filtered_list[skip : skip + limit]

@app.get("/stats")
def get_stats():
    """Returns basic stats about the indexed documents."""
    total_size = sum(d.file_size_kb for d in document_index)
    return {
        "total_documents": len(document_index),
        "total_size_mb": round(total_size / 1024, 2),
        "last_scan": datetime.now().isoformat()
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)