import pandas as pd
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

# --- 1. Data: Our Movie Ratings ---
data = {
    'user_id': ['A', 'A', 'A', 'B', 'B', 'B', 'C', 'C', 'C', 'D', 'D', 'E', 'E'],
    'item_id': ['Movie1', 'Movie2', 'Movie3', 'Movie1', 'Movie2', 'Movie4', 'Movie2', 'Movie3', 'Movie5', 'Movie1', 'Movie4', 'Movie2', 'Movie5'],
    'rating': [5, 4, 1, 4, 5, 3, 3, 4, 5, 3, 4, 4, 3]
}
df = pd.DataFrame(data)

print("Original DataFrame:")
print(df)

# --- 2. Preprocessing with Pandas: The User-Item Matrix ---
user_item_matrix = df.pivot_table(index='item_id', columns='user_id', values='rating')

print("\nUser-Item Matrix:")
print(user_item_matrix)

# --- 3. Computing Similarity Scores: Cosine Similarity ---
user_item_matrix_filled = user_item_matrix.fillna(0)

item_similarity_matrix = cosine_similarity(user_item_matrix_filled)

item_similarity_df = pd.DataFrame(item_similarity_matrix, index=user_item_matrix.index, columns=user_item_matrix.index)

print("\nItem-Item Similarity Matrix:")
print(item_similarity_df)

# --- 4. Generating Recommendations ---
def recommend_items(user_id, user_item_matrix, item_similarity_df, k=3):
    """
    Generates movie recommendations for a given user based on item-item collaborative filtering.
    """
    user_ratings = user_item_matrix.loc[:, user_id].dropna()
    
    if user_ratings.empty:
        print(f"User {user_id} has not rated any items. Cannot generate recommendations.")
        return pd.Series()

    recommended_scores = {}

    for item_id, rating in user_ratings.items():
        # Get similar items for the current rated movie, excluding the movie itself
        similar_items = item_similarity_df[item_id].drop(item_id, errors='ignore')
        
        # Filter out items the user has already rated
        similar_items = similar_items[~similar_items.index.isin(user_ratings.index)]
        
        # For each similar item, calculate a weighted score
        for sim_item, similarity_score in similar_items.items():
            if sim_item not in recommended_scores:
                recommended_scores[sim_item] = 0
            # Weight the similarity by the user's rating for the original item
            recommended_scores[sim_item] += similarity_score * rating

    recommendations = pd.Series(recommended_scores).sort_values(ascending=False)
    
    # Filter out items that have a score of 0 or less (meaning no real similarity or negative influence)
    recommendations = recommendations[recommendations > 0]

    return recommendations.head(k)

# Example recommendations for User 'A'
user_to_recommend_a = 'A'
recommendations_for_user_a = recommend_items(user_to_recommend_a, user_item_matrix, item_similarity_df, k=2)

print(f"\nTop 2 recommendations for User {user_to_recommend_a}:")
print(recommendations_for_user_a)

# Example recommendations for User 'C'
user_to_recommend_c = 'C'
recommendations_for_user_c = recommend_items(user_to_recommend_c, user_item_matrix, item_similarity_df, k=2)

print(f"\nTop 2 recommendations for User {user_to_recommend_c}:")
print(recommendations_for_user_c)

# --- 5. Evaluation: Precision@K ---

def calculate_precision_at_k(recommendations, actual_relevant_items, k):
    """
    Calculates Precision@K for a single user.

    Args:
        recommendations (pd.Series): Top K recommended items (index are item_ids).
        actual_relevant_items (list): List of item_ids the user actually liked/rated in the test set.
        k (int): The number of top recommendations considered.

    Returns:
        float: Precision@K score.
    """
    if recommendations.empty or k == 0:
        return 0.0
        
    # Get the top K recommended items
    recommended_items_list = recommendations.index.tolist()[:k]
    
    # Count how many of the recommended items are in the actual relevant items
    hits = len(set(recommended_items_list) & set(actual_relevant_items))
    
    return hits / k

# --- Conceptual Demonstration of Precision@K ---
# To evaluate, we need to simulate a train/test split.
# Let's assume we want to evaluate recommendations for User 'C'.
# We'll "hide" one of User C's ratings (e.g., Movie5) and see if the system recommends it.

# 1. Create a modified user-item matrix for training (User C's Movie5 rating is removed)
user_c_original_ratings = df[df['user_id'] == 'C']
user_c_test_item = 'Movie5'
user_c_train_df = df[(df['user_id'] != 'C') | (df['item_id'] != user_c_test_item)]

# Rebuild user-item matrix for training
user_item_matrix_train = user_c_train_df.pivot_table(index='item_id', columns='user_id', values='rating')
user_item_matrix_train_filled = user_item_matrix_train.fillna(0)

# Re-calculate item similarity based on training data
item_similarity_matrix_train = cosine_similarity(user_item_matrix_train_filled)
item_similarity_df_train = pd.DataFrame(item_similarity_matrix_train, 
                                        index=user_item_matrix_train.index, 
                                        columns=user_item_matrix_train.index)

# 2. Generate recommendations for User 'C' using the training data
recommendations_for_user_c_eval = recommend_items('C', user_item_matrix_train, item_similarity_df_train, k=2)

print(f"\nRecommendations for User C (after hiding Movie5 for evaluation, k=2):\n{recommendations_for_user_c_eval}")

# 3. Define the actual relevant items from the "test set" (the hidden item)
actual_relevant_items_c_test = [user_c_test_item] # User C actually liked Movie5

# 4. Calculate Precision@K
precision_c_at_2 = calculate_precision_at_k(recommendations_for_user_c_eval, actual_relevant_items_c_test, k=2)

print(f"Actual relevant items for User C in test set: {actual_relevant_items_c_test}")
print(f"Precision@2 for User C: {precision_c_at_2:.2f}")

# --- Mean Average Precision (MAP) Concept ---
# MAP is a more complex metric that averages Average Precision (AP) across all users.
# AP considers the order of relevant items in the recommendations.
# For a small dataset, a full MAP implementation is extensive, but conceptually:
# 1. For each user, perform a train/test split (e.g., hide one or more ratings).
# 2. Generate recommendations for that user.
# 3. Calculate Average Precision (AP) for that user:
#    AP = sum(Precision@k for each relevant item found at position k) / (total number of relevant items)
# 4. MAP is the average of all users' AP scores.
# This requires a more robust loop over users and dynamic train/test splits.