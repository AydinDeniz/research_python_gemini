import pandas as pd
from fastapi import FastAPI, BackgroundTasks
from surprise import SVD, Dataset, Reader, accuracy
from surprise.model_selection import train_test_split
import threading
import time

app = FastAPI(title="Siemens Movie Recommender")

# --- Global State ---
# In production, use Redis or a Database. 
# Here we use global variables for simplicity.
model = None
movie_titles = {}
data_df = None
is_training = False

def load_initial_data():
    global movie_titles, data_df
    print("📥 Loading MovieLens dataset...")
    # Using a subset of MovieLens for speed
    ratings_url = "https://files.grouplens.org/datasets/movielens/ml-latest-small/ratings.csv"
    movies_url = "https://files.grouplens.org/datasets/movielens/ml-latest-small/movies.csv"
    
    data_df = pd.read_csv(ratings_url)
    movies_df = pd.read_csv(movies_url)
    
    movie_titles = dict(zip(movies_df['movieId'], movies_df['title']))
    print(f"✅ Loaded {len(data_df)} ratings.")

def train_model_logic():
    global model, is_training, data_df
    is_training = True
    print("🧠 Training Collaborative Filtering model (SVD)...")
    
    # Prepare data for Surprise
    reader = Reader(rating_scale=(0.5, 5.0))
    dataset = Dataset.load_from_df(data_df[['userId', 'movieId', 'rating']], reader)
    trainset = dataset.build_full_trainset()
    
    # Initialize and train SVD
    algo = SVD()
    algo.fit(trainset)
    
    # Update global model atomically
    model = algo
    is_training = False
    print("✨ Model training complete!")

@app.on_event("startup")
async def startup_event():
    load_initial_data()
    train_model_logic()

# --- Endpoints ---

@app.get("/")
def read_root():
    return {"status": "Online", "training": is_training}

@app.get("/recommend/{user_id}")
async def get_recommendations(user_id: int, n: int = 5):
    if model is None:
        return {"error": "Model is still warming up. Please try again in a moment."}
    
    # Get all movie IDs the user hasn't rated yet
    rated_movies = data_df[data_df['userId'] == user_id]['movieId'].tolist()
    all_movies = list(movie_titles.keys())
    unrated_movies = [m for m in all_movies if m not in rated_movies]
    
    # Predict ratings for all unrated movies
    predictions = [model.predict(user_id, m_id) for m_id in unrated_movies]
    
    # Sort by estimated rating and take top N
    predictions.sort(key=lambda x: x.est, reverse=True)
    top_n = predictions[:n]
    
    results = [
        {"movie_id": p.iid, "title": movie_titles[p.iid], "estimated_rating": round(p.est, 2)}
        for p in top_n
    ]
    
    return {"user_id": user_id, "recommendations": results}

@app.post("/retrain")
async def trigger_retrain(background_tasks: BackgroundTasks):
    if is_training:
        return {"message": "Training already in progress."}
    background_tasks.add_task(train_model_logic)
    return {"message": "Retraining started in the background."}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)