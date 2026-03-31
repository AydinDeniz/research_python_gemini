import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score

# 1. Generate Synthetic Movie Data
def generate_movie_data(n=1000):
    np.random.seed(42)
    data = {
        'budget': np.random.exponential(scale=50, size=n) * 1000000,  # Budget in USD
        'popularity': np.random.uniform(0, 100, size=n),
        'runtime': np.random.normal(loc=110, scale=20, size=n),
        'is_sequel': np.random.choice([0, 1], size=n, p=[0.8, 0.2]),
        'genre_action': np.random.choice([0, 1], size=n),
        'genre_drama': np.random.choice([0, 1], size=n)
    }
    df = pd.DataFrame(data)
    
    # Create a target 'revenue' with some noise and relationships
    df['revenue'] = (df['budget'] * 2.5) + (df['popularity'] * 500000) + \
                    (df['is_sequel'] * 20000000) + np.random.normal(0, 5000000, n)
    # Ensure no negative revenue
    df['revenue'] = df['revenue'].apply(lambda x: max(x, 0))
    return df

# 2. Prepare Data
df = generate_movie_data(1000)
X = df.drop('revenue', axis=1)
y = df['revenue']

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

# 3. Model Training (Random Forest)
# We use RandomForest as it handles non-linear relationships and outliers well.
model = RandomForestRegressor(n_estimators=100, random_state=42)
model.fit(X_train, y_train)

# 4. Cross-Validation
# Evaluating the model across 5 different folds to ensure stability
cv_scores = cross_val_score(model, X, y, cv=5, scoring='r2')

# 5. Predictions and Metrics
predictions = model.predict(X_test)
mae = mean_absolute_error(y_test, predictions)
r2 = r2_score(y_test, predictions)

print(f"Model Performance Metrics:")
print(f"Mean Absolute Error (MAE): ${mae:,.2f}")
print(f"R^2 Score: {r2:.4f}")
print(f"Cross-Validation R^2 Mean: {np.mean(cv_scores):.4f}")

# 6. Visualization
plt.figure(figsize=(15, 6))

# Plot 1: Actual vs Predicted
plt.subplot(1, 2, 1)
sns.scatterplot(x=y_test, y=predictions, alpha=0.5)
plt.plot([y_test.min(), y_test.max()], [y_test.min(), y_test.max()], '--r', lw=2)
plt.xlabel("Actual Revenue ($)")
plt.ylabel("Predicted Revenue ($)")
plt.title("Actual vs. Predicted Revenue")

# Plot 2: Feature Importance
plt.subplot(1, 2, 2)
importances = model.feature_importances_
indices = np.argsort(importances)
plt.barh(range(len(indices)), importances[indices], color='skyblue', align='center')
plt.yticks(range(len(indices)), [X.columns[i] for i in indices])
plt.xlabel('Relative Importance')
plt.title('Feature Importances')

plt.tight_layout()
plt.show()