import os
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

def check_plagiarism(file_path_list):
    documents = []
    valid_files = []
    
    for file in file_path_list:
        try:
            with open(file, 'r', encoding='utf-8') as f:
                documents.append(f.read())
                valid_files.append(file)
        except Exception:
            continue

    if not documents:
        return []

    tfidf_vectorizer = TfidfVectorizer()
    sparse_matrix = tfidf_vectorizer.fit_transform(documents)
    doc_term_matrix = sparse_matrix.toarray()
    
    similarity_matrix = cosine_similarity(doc_term_matrix)
    
    results = []
    for i in range(len(valid_files)):
        for j in range(i + 1, len(valid_files)):
            score = similarity_matrix[i][j]
            results.append({
                "file_a": valid_files[i],
                "file_b": valid_files[j],
                "similarity_score": round(float(score), 4)
            })
            
    return sorted(results, key=lambda x: x["similarity_score"], reverse=True)

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        paths = sys.argv[1:]
        matches = check_plagiarism(paths)
        for match in matches:
            print(f"{match['file_a']} <-> {match['file_b']}: {match['similarity_score']}")