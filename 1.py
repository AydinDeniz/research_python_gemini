import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics import mean_squared_error
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense, Dropout

# --- 1. Data Generation and Preprocessing ---

# Generate synthetic time-series data (e.g., a sine wave with some noise)
def generate_time_series(length, frequency=0.05, noise_amplitude=0.1):
    time = np.arange(length)
    series = np.sin(time * frequency) + np.random.normal(0, noise_amplitude, length)
    return series

# Parameters for data generation
series_length = 1000
data = generate_time_series(series_length)

# Convert to DataFrame for easier handling
df = pd.DataFrame(data, columns=['value'])

print("Original Data Head:")
print(df.head())
print("\nOriginal Data Tail:")
print(df.tail())

# Normalize the data
scaler = MinMaxScaler(feature_range=(0, 1))
scaled_data = scaler.fit_transform(df['value'].values.reshape(-1, 1))

# Define sequence creation function
def create_sequences(data, look_back):
    X, y = [], []
    for i in range(len(data) - look_back):
        X.append(data[i:(i + look_back), 0])
        y.append(data[i + look_back, 0])
    return np.array(X), np.array(y)

look_back = 50 # Number of previous time steps to use as input features
X, y = create_sequences(scaled_data, look_back)

# Reshape input to be [samples, time steps, features] for LSTM
X = X.reshape(X.shape[0], X.shape[1], 1)

# Split data into training and testing sets
train_size = int(len(X) * 0.8)
X_train, X_test = X[0:train_size], X[train_size:len(X)]
y_train, y_test = y[0:train_size], y[train_size:len(y)]

print(f"\nShape of X_train: {X_train.shape}")
print(f"Shape of y_train: {y_train.shape}")
print(f"Shape of X_test: {X_test.shape}")
print(f"Shape of y_test: {y_test.shape}")

# --- 2. LSTM Model Implementation ---

# Build the LSTM model
model = Sequential()
model.add(LSTM(units=50, return_sequences=True, input_shape=(look_back, 1)))
model.add(Dropout(0.2))
model.add(LSTM(units=50, return_sequences=False))
model.add(Dropout(0.2))
model.add(Dense(units=1)) # Output layer for a single prediction

# Compile the model
model.compile(optimizer='adam', loss='mean_squared_error')

# Print model summary
print("\nModel Summary:")
model.summary()

# Train the model
print("\nTraining the LSTM model...")
history = model.fit(X_train, y_train, epochs=20, batch_size=32, validation_split=0.1, verbose=1)

# --- 3. Evaluation ---

# Make predictions
train_predict_scaled = model.predict(X_train)
test_predict_scaled = model.predict(X_test)

# Inverse transform predictions and actual values to original scale
train_predict = scaler.inverse_transform(train_predict_scaled)
y_train_actual = scaler.inverse_transform(y_train.reshape(-1, 1))
test_predict = scaler.inverse_transform(test_predict_scaled)
y_test_actual = scaler.inverse_transform(y_test.reshape(-1, 1))

# Calculate RMSE
train_rmse = np.sqrt(mean_squared_error(y_train_actual, train_predict))
test_rmse = np.sqrt(mean_squared_error(y_test_actual, test_predict))

print(f"\nTrain RMSE: {train_rmse:.4f}")
print(f"Test RMSE: {test_rmse:.4f}")

# Plot actual vs. predicted values for test data
plt.figure(figsize=(14, 7))
plt.plot(df.index, df['value'], label='Original Data')

# Shift train predictions for plotting
train_plot = np.empty_like(df['value'].values)
train_plot[:] = np.nan
train_plot[look_back:len(train_predict)+look_back] = train_predict.flatten()

# Shift test predictions for plotting
test_plot = np.empty_like(df['value'].values)
test_plot[:] = np.nan
test_plot[len(train_predict)+(look_back*2):len(df['value'])] = test_predict.flatten() # Adjusted for look_back in test set

# Corrected shifting for test_plot to align with original series
# The test predictions start after the training predictions and the look_back window
test_start_index = len(train_predict) + look_back
test_plot_indices = np.arange(test_start_index, test_start_index + len(test_predict))
test_plot[test_plot_indices] = test_predict.flatten()


plt.plot(df.index, train_plot, label='Train Predictions', color='green')
plt.plot(df.index, test_plot, label='Test Predictions', color='red')
plt.title('Time Series Forecasting with LSTM')
plt.xlabel('Time Step')
plt.ylabel('Value')
plt.legend()
plt.grid(True)
plt.show()

# Plot training & validation loss values
plt.figure(figsize=(10, 5))
plt.plot(history.history['loss'], label='Train Loss')
plt.plot(history.history['val_loss'], label='Validation Loss')
plt.title('Model Loss')
plt.xlabel('Epoch')
plt.ylabel('Loss')
plt.legend()
plt.grid(True)
plt.show()