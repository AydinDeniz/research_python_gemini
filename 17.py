import pandas as pd
import joblib
from sklearn import datasets
from sklearn.model_selection import train_test_split, GridSearchCV
from sklearn.preprocessing import StandardScaler
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
import numpy as np
import os

# --- 1. Configuration and Setup ---
MODEL_FILENAME = 'automl_best_model.pkl' # File to save the best model
RANDOM_STATE = 42 # For reproducibility

print("🌟 Welcome to the Automated Machine Learning Pipeline! 🌟")
print("This script will demonstrate an end-to-end AutoML process using scikit-learn.")
print("---------------------------------------------------------------------------\n")

# --- 2. Load and Prepare Dataset ---
def load_data():
    """
    Loads a sample dataset (Wine dataset) and splits it into training and testing sets.
    """
    print("--- 2. Loading and Splitting Data ---")
    # Using the Wine dataset for a multi-class classification example
    wine = datasets.load_wine()
    X = pd.DataFrame(wine.data, columns=wine.feature_names)
    y = wine.target

    print(f"Dataset loaded: {len(X)} samples, {len(X.columns)} features.")
    print(f"Target classes: {np.unique(y)}")

    # Split data into training and testing sets
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=RANDOM_STATE, stratify=y)
    
    print(f"Training set size: {len(X_train)} samples")
    print(f"Test set size: {len(X_test)} samples")
    print("Data splitting complete.\n")
    return X_train, X_test, y_train, y_test, wine.feature_names, wine.target_names

# --- 3. Define the AutoML Pipeline ---
def define_pipeline():
    """
    Creates a scikit-learn pipeline with preprocessing, feature selection, and a classifier.
    """
    print("--- 3. Defining the AutoML Pipeline ---")
    # The pipeline chains together multiple steps:
    # 1. 'scaler': Standardizes features (mean=0, variance=1).
    # 2. 'selector': Selects the top 'k' features based on a scoring function.
    # 3. 'classifier': A RandomForestClassifier for the classification task.
    pipeline = Pipeline([
        ('scaler', StandardScaler()),
        ('selector', SelectKBest(score_func=f_classif)), # f_classif for classification tasks with continuous features
        ('classifier', RandomForestClassifier(random_state=RANDOM_STATE))
    ])
    print("Pipeline created: StandardScaler -> SelectKBest -> RandomForestClassifier.\n")
    return pipeline

# --- 4. Define Hyperparameter Grid for Tuning ---
def define_param_grid(X_train_features):
    """
    Defines the hyperparameter search space for GridSearchCV.
    """
    print("--- 4. Defining Hyperparameter Search Space ---")
    # We define a dictionary where keys are pipeline step names + '__' + hyperparameter name
    # and values are lists of possible values to try.
    param_grid = {
        # Options for 'scaler' step:
        # We can try with and without scaling. 'passthrough' means no transformation.
        # Note: SelectKBest (f_classif) is generally robust to scaling, but it's good practice.
        'scaler': [StandardScaler(), 'passthrough'], 
        
        # Options for 'selector' (SelectKBest) step:
        # 'k': Number of features to select. Try 5, 10, or 'all' (use all features).
        # 'score_func': The scoring function to use. f_classif is suitable for classification.
        'selector__k': [min(5, X_train_features), min(8, X_train_features), 'all'], # Ensure k doesn't exceed total features
        # 'selector__score_func': [f_classif], # Sticking to f_classif for this dataset
        
        # Options for 'classifier' (RandomForestClassifier) step:
        'classifier__n_estimators': [50, 100, 200], # Number of trees in the forest
        'classifier__max_depth': [None, 5, 10],     # Maximum depth of the tree (None means unlimited)
        'classifier__min_samples_split': [2, 5],    # Minimum number of samples required to split an internal node
        'classifier__min_samples_leaf': [1, 2]      # Minimum number of samples required to be at a leaf node
    }
    print("Hyperparameter grid defined for StandardScaler, SelectKBest, and RandomForestClassifier.\n")
    return param_grid

# --- 5. Automate Training and Tuning with GridSearchCV ---
def train_automl_model(pipeline, param_grid, X_train, y_train):
    """
    Uses GridSearchCV to exhaustively search for the best hyperparameters.
    """
    print("--- 5. Automating Training and Hyperparameter Tuning (GridSearchCV) ---")
    print("This step will train multiple models with different hyperparameter combinations.")
    print("It might take some time depending on the dataset size and grid complexity.\n")

    # GridSearchCV performs an exhaustive search over specified parameter values for an estimator.
    # cv=5: 5-fold cross-validation.
    # scoring='accuracy': The metric to optimize.
    # n_jobs=-1: Use all available CPU cores for parallel processing.
    # verbose=1: Print progress messages.
    grid_search = GridSearchCV(pipeline, param_grid, cv=5, scoring='accuracy', verbose=1, n_jobs=-1)
    
    # Fit GridSearchCV to the training data. This will run all combinations.
    grid_search.fit(X_train, y_train)
    
    print("\nGridSearchCV complete!")
    print(f"Best cross-validation accuracy: {grid_search.best_score_:.4f}")
    print(f"Best parameters found: {grid_search.best_params_}\n")
    
    return grid_search.best_estimator_

# --- 6. Evaluate the Best Model ---
def evaluate_model(best_model, X_test, y_test, target_names):
    """
    Evaluates the performance of the best model on the test set.
    """
    print("--- 6. Evaluating the Best Model on Test Data ---")
    y_pred = best_model.predict(X_test)
    
    accuracy = accuracy_score(y_test, y_pred)
    print(f"Test Accuracy: {accuracy:.4f}")
    
    print("\nClassification Report:")
    print(classification_report(y_test, y_pred, target_names=target_names))
    
    print("\nConfusion Matrix:")
    print(confusion_matrix(y_test, y_pred))
    print("Model evaluation complete.\n")

# --- 7. Save and Load the Best Model ---
def save_and_load_model(best_model):
    """
    Saves the trained model to disk and demonstrates loading it back.
    """
    print("--- 7. Saving and Loading the Best Model ---")
    
    # Save the best model
    try:
        joblib.dump(best_model, MODEL_FILENAME)
        print(f"Best model saved to '{MODEL_FILENAME}'")
    except Exception as e:
        print(f"Error saving model: {e}")
        return None

    # Load the model back
    try:
        loaded_model = joblib.load(MODEL_FILENAME)
        print(f"Model successfully loaded from '{MODEL_FILENAME}'")
        return loaded_model
    except Exception as e:
        print(f"Error loading model: {e}")
        return None

# --- Main Execution Block ---
if __name__ == "__main__":
    # 1. Load and prepare data
    X_train, X_test, y_train, y_test, feature_names, target_names = load_data()

    # 2. Define the AutoML pipeline
    pipeline = define_pipeline()

    # 3. Define hyperparameter grid
    param_grid = define_param_grid(X_train.shape[1])

    # 4. Train and tune the model using GridSearchCV
    best_model = train_automl_model(pipeline, param_grid, X_train, y_train)

    # 5. Evaluate the best model
    if best_model:
        evaluate_model(best_model, X_test, y_test, target_names)

        # 6. Save and load the best model
        loaded_model = save_and_load_model(best_model)

        # 7. Demonstrate inference with the loaded model
        if loaded_model:
            print("--- 8. Demonstrating Inference with Loaded Model ---")
            # Take a sample from the test set (e.g., the first instance)
            sample_data = X_test.iloc[[0]]
            true_label = y_test.iloc[0]
            
            prediction = loaded_model.predict(sample_data)
            prediction_proba = loaded_model.predict_proba(sample_data)

            print(f"Sample data (first test instance):\n{sample_data.to_string()}")
            print(f"True label: {target_names[true_label]} (Class {true_label})")
            print(f"Predicted label: {target_names[prediction[0]]} (Class {prediction[0]})")
            print(f"Prediction probabilities: {prediction_proba[0]}")
            print("Inference demonstration complete.")
    else:
        print("No best model found or loaded, skipping evaluation and inference.")

    print("\n🎉 AutoML Pipeline execution finished! 🎉")
    print(f"The best model has been saved as '{MODEL_FILENAME}'.")
    print("You can now use this model for future predictions without retraining.")