import os
import re
import PyPDF2
import spacy
import nltk
from nltk.corpus import stopwords
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import pandas as pd
import numpy as np

# --- 1. Configuration and Setup ---
# Load spaCy English model
try:
    nlp = spacy.load("en_core_web_sm")
    print("✅ spaCy 'en_core_web_sm' model loaded successfully.")
except OSError:
    print("❌ spaCy model 'en_core_web_sm' not found. Please run: python -m spacy download en_core_web_sm")
    exit()

# Download NLTK stopwords if not already downloaded
try:
    nltk.data.find('corpora/stopwords')
except nltk.downloader.DownloadError:
    print("Downloading NLTK stopwords...")
    nltk.download('stopwords')
    print("✅ NLTK stopwords downloaded.")

STOPWORDS = set(stopwords.words('english'))

# Define a list of common technical skills for matching
# In a real system, this would be much more extensive and potentially dynamic.
SKILL_SET = [
    "python", "java", "c++", "javascript", "react", "angular", "vue.js",
    "html", "css", "sql", "nosql", "mongodb", "mysql", "postgresql",
    "aws", "azure", "gcp", "docker", "kubernetes", "git", "jenkins",
    "agile", "scrum", "data science", "machine learning", "deep learning",
    "tensorflow", "pytorch", "scikit-learn", "nlp", "computer vision",
    "rest api", "microservices", "frontend", "backend", "fullstack",
    "cloud computing", "devops", "linux", "bash", "excel", "tableau",
    "power bi", "communication", "teamwork", "problem-solving", "leadership"
]

# --- 2. Helper Functions for Text Processing ---

def extract_text_from_pdf(pdf_path):
    """
    Extracts text from a PDF file.
    Note: This is a basic extractor. More complex PDFs (scanned, image-based)
    might require OCR (Optical Character Recognition) tools.
    """
    text = ""
    try:
        with open(pdf_path, 'rb') as file:
            reader = PyPDF2.PdfReader(file)
            for page_num in range(len(reader.pages)):
                page = reader.pages[page_num]
                text += page.extract_text() + "\n"
    except Exception as e:
        print(f"Error extracting text from {pdf_path}: {e}")
        text = "" # Return empty string on error
    return text

def preprocess_text(text):
    """
    Cleans and tokenizes text for NLP processing.
    """
    text = text.lower() # Convert to lowercase
    text = re.sub(r'[^a-zA-Z0-9\s]', '', text) # Remove punctuation
    tokens = [word for word in text.split() if word not in STOPWORDS] # Remove stopwords
    return " ".join(tokens)

def extract_skills(text, skill_set):
    """
    Extracts skills from text by matching against a predefined skill set.
    """
    found_skills = set()
    doc = nlp(text.lower())
    for skill in skill_set:
        # Check for exact skill match or variations
        if skill in doc.text:
            found_skills.add(skill)
        # More advanced: use spaCy's matcher for multi-word skills or fuzzy matching
        # For this example, simple substring check is sufficient.
    return list(found_skills)

def extract_education(text):
    """
    Extracts education details using spaCy's NER and simple regex patterns.
    This is a simplified approach and can be greatly improved.
    """
    education = []
    doc = nlp(text)

    # Look for common degree patterns
    degree_patterns = [
        r"(b\.s\.|bachelor of science|bachelor's degree)",
        r"(m\.s\.|master of science|master's degree)",
        r"(ph\.d\.|doctor of philosophy)",
        r"(b\.a\.|bachelor of arts)",
        r"(m\.a\.|master of arts)"
    ]
    
    # Look for organizations (often universities) and dates
    for ent in doc.ents:
        if ent.label_ == "ORG" and len(ent.text.split()) > 1: # Likely a university
            education.append(ent.text)
        elif ent.label_ == "DATE" and re.search(r'\d{4}', ent.text): # Graduation year
            education.append(ent.text)
    
    # Add degrees found by regex
    for pattern in degree_patterns:
        matches = re.findall(pattern, text.lower())
        for match in matches:
            if isinstance(match, tuple): # If pattern has groups
                education.append(match[0])
            else:
                education.append(match)

    return list(set(education)) # Return unique education items

# --- 3. Resume and Job Description Processing Classes ---

class DocumentProcessor:
    """Base class for processing resumes and job descriptions."""
    def __init__(self, text):
        self.raw_text = text
        self.preprocessed_text = preprocess_text(text)
        self.skills = extract_skills(self.preprocessed_text, SKILL_SET)
        self.education = extract_education(self.raw_text)

class Resume(DocumentProcessor):
    """Represents a candidate's resume."""
    def __init__(self, resume_id, text):
        super().__init__(text)
        self.resume_id = resume_id

class JobDescription(DocumentProcessor):
    """Represents the job description."""
    def __init__(self, text):
        super().__init__(text)

# --- 4. Similarity Matching and Ranking ---

class ResumeMatcher:
    """Handles matching resumes against a job description."""
    def __init__(self, job_description):
        self.job_description = job_description
        self.vectorizer = TfidfVectorizer()
        self.jd_vector = self.vectorizer.fit_transform([job_description.preprocessed_text])

    def calculate_skill_match_score(self, resume_skills):
        """Calculates a score based on matching skills."""
        jd_skills_set = set(self.job_description.skills)
        resume_skills_set = set(resume_skills)
        
        if not jd_skills_set:
            return 0.0 # No skills required in JD, so no skill match score

        common_skills = jd_skills_set.intersection(resume_skills_set)
        # Score is ratio of common skills to required skills in JD
        score = len(common_skills) / len(jd_skills_set)
        return score

    def calculate_content_similarity(self, resume_text):
        """Calculates cosine similarity of preprocessed text content."""
        resume_vector = self.vectorizer.transform([resume_text])
        similarity = cosine_similarity(self.jd_vector, resume_vector)[0][0]
        return similarity

    def rank_candidates(self, resumes, skill_weight=0.6, content_weight=0.4):
        """
        Ranks resumes based on a weighted combination of skill match and content similarity.
        """
        results = []
        for resume in resumes:
            skill_score = self.calculate_skill_match_score(resume.skills)
            content_similarity = self.calculate_content_similarity(resume.preprocessed_text)
            
            # Combine scores with weights
            overall_score = (skill_weight * skill_score) + (content_weight * content_similarity)
            
            results.append({
                "Resume ID": resume.resume_id,
                "Skills Matched": len(set(resume.skills).intersection(set(self.job_description.skills))),
                "Total JD Skills": len(self.job_description.skills),
                "Skill Match Score": f"{skill_score:.2f}",
                "Content Similarity": f"{content_similarity:.2f}",
                "Overall Score": f"{overall_score:.2f}",
                "Extracted Skills": resume.skills,
                "Extracted Education": resume.education
            })
        
        # Sort by overall score in descending order
        ranked_results = sorted(results, key=lambda x: float(x["Overall Score"]), reverse=True)
        return ranked_results

# --- 5. Main Execution Logic ---
if __name__ == "__main__":
    print("🚀 Starting AI-Powered Resume Screener! 🚀")
    print("------------------------------------------\n")

    # --- Dummy Job Description ---
    job_description_text = """
    We are looking for a highly skilled Software Engineer with 5+ years of experience
    in Python and Java development. The ideal candidate will have strong knowledge of
    data structures, algorithms, and object-oriented programming. Experience with
    cloud platforms like AWS or Azure is a plus. Must be proficient in SQL databases
    (PostgreSQL preferred) and Git for version control. Familiarity with Agile
    methodologies and REST APIs is required. Excellent problem-solving and
    communication skills are essential. A Bachelor's degree in Computer Science
    or a related field is mandatory.
    """
    print("--- Job Description ---")
    print(job_description_text[:200] + "...\n")

    jd = JobDescription(job_description_text)
    print(f"JD Extracted Skills: {jd.skills}")
    print(f"JD Extracted Education: {jd.education}\n")

    # --- Dummy Resumes (replace with actual PDF extraction in a real scenario) ---
    # For demonstration, we'll use strings.
    # In a real application, you'd iterate through PDF files in a directory:
    # resume_texts = {}
    # for filename in os.listdir("resumes_folder"):
    #     if filename.endswith(".pdf"):
    #         resume_id = os.path.splitext(filename)[0]
    #         resume_texts[resume_id] = extract_text_from_pdf(os.path.join("resumes_folder", filename))

    resume_texts_data = {
        "candidate_A": """
        John Doe
        Software Engineer with 6 years of experience in Python, Java, and C++.
        Strong background in data science and machine learning using TensorFlow and scikit-learn.
        Proficient in SQL and PostgreSQL. Experience with AWS cloud services.
        Led a team using Agile methodologies. Excellent problem-solving skills.
        Education: B.S. in Computer Science from University of Example, 2015.
        """,
        "candidate_B": """
        Jane Smith
        Fullstack Developer with 3 years of experience.
        Skilled in JavaScript, React, Node.js, and MongoDB.
        Familiar with Git and basic Linux commands. Good communication skills.
        Education: Master of Science in Software Engineering from Tech Institute, 2020.
        """,
        "candidate_C": """
        Peter Jones
        Data Analyst with 8 years of experience.
        Expert in Excel, Tableau, and Power BI. Experience with SQL queries.
        Good at teamwork and data visualization.
        Education: B.A. in Economics from State University, 2012.
        """,
        "candidate_D": """
        Alice Williams
        Senior Java Developer, 7 years experience.
        Extensive experience with Java, Spring Boot, microservices, and REST APIs.
        Proficient in Azure and Docker. Uses Git daily.
        Education: B.S. in Computer Engineering, 2014.
        """
    }

    resumes = []
    print("--- Processing Resumes ---")
    for r_id, text in resume_texts_data.items():
        resume = Resume(r_id, text)
        resumes.append(resume)
        print(f"Resume {r_id}: Skills={resume.skills}, Education={resume.education}")
    print("-" * 30 + "\n")

    # --- Match and Rank ---
    matcher = ResumeMatcher(jd)
    ranked_candidates = matcher.rank_candidates(resumes)

    print("--- Candidate Ranking Results ---")
    print("---------------------------------\n")

    # Display results in a structured way (e.g., using pandas for a nice table)
    results_df = pd.DataFrame(ranked_candidates)
    
    # Reorder columns for better readability
    display_columns = [
        "Resume ID", "Overall Score", "Skill Match Score", "Content Similarity",
        "Skills Matched", "Total JD Skills", "Extracted Skills", "Extracted Education"
    ]
    
    # Convert scores to float for proper sorting if they were strings
    results_df["Overall Score"] = results_df["Overall Score"].astype(float)
    results_df["Skill Match Score"] = results_df["Skill Match Score"].astype(float)
    results_df["Content Similarity"] = results_df["Content Similarity"].astype(float)

    # Sort again just in case (DataFrame sort is more robust)
    results_df = results_df.sort_values(by="Overall Score", ascending=False)

    print(results_df[display_columns].to_string(index=False))
    
    print("\n------------------------------------------")
    print("✨ Resume screening complete! ✨")
    print("This system provides a preliminary ranking. Human review is always essential!")
    print("------------------------------------------")