import tensorflow as tf
from tensorflow.keras import layers, models, datasets
import matplotlib.pyplot as plt
import numpy as np
import os

print(f"TensorFlow Version: {tf.__version__}")
print(f"Is GPU available: {tf.config.list_physical_devices('GPU')}")

# --- Global Parameters ---
IMG_HEIGHT, IMG_WIDTH = 32, 32 # CIFAR-10 image dimensions
NUM_CHANNELS = 3             # RGB images
NUM_CLASSES = 10             # Number of classes in CIFAR-10
EPOCHS = 15                  # Number of training iterations
BATCH_SIZE = 64              # Number of samples per gradient update
MODEL_SAVE_PATH = 'cifar10_cnn_model.h5' # File path to save the trained model

# --- 1. Load and Preprocess the CIFAR-10 Dataset ---
def load_and_preprocess_data():
    """
    Loads the CIFAR-10 dataset, normalizes pixel values, and defines class names.
    """
    print("\n--- 1. Loading and Preprocessing CIFAR-10 Data ---")
    
    # Load the CIFAR-10 dataset
    # x_train, x_test are image data (NumPy arrays)
    # y_train, y_test are labels (NumPy arrays)
    (x_train, y_train), (x_test, y_test) = datasets.cifar10.load_data()

    # Normalize pixel values to be between 0 and 1
    # This helps neural networks learn more effectively.
    x_train, x_test = x_train / 255.0, x_test / 255.0

    # CIFAR-10 class names (for display purposes)
    class_names = ['airplane', 'automobile', 'bird', 'cat', 'deer',
                   'dog', 'frog', 'horse', 'ship', 'truck']

    print(f"Training images shape: {x_train.shape}") # (50000, 32, 32, 3)
    print(f"Training labels shape: {y_train.shape}") # (50000, 1)
    print(f"Test images shape: {x_test.shape}")     # (10000, 32, 32, 3)
    print(f"Test labels shape: {y_test.shape}")     # (10000, 1)
    print("Data loaded and normalized successfully!")

    # Optional: Display a few sample images
    plt.figure(figsize=(10,10))
    for i in range(25):
        plt.subplot(5,5,i+1)
        plt.xticks([])
        plt.yticks([])
        plt.grid(False)
        plt.imshow(x_train[i])
        # The labels are arrays, so we need to access the single element
        plt.xlabel(class_names[y_train[i][0]])
    plt.suptitle("Sample CIFAR-10 Training Images")
    plt.show()

    return x_train, y_train, x_test, y_test, class_names

# --- 2. Build the Convolutional Neural Network (CNN) Model ---
def build_cnn_model():
    """
    Defines and compiles a simple Convolutional Neural Network (CNN) model.
    """
    print("\n--- 2. Building the CNN Model ---")

    model = models.Sequential()
    
    # First Convolutional Block
    # Conv2D: Learns features (patterns) from images.
    # MaxPooling2D: Reduces spatial dimensions, helping to make the model more robust to variations.
    model.add(layers.Conv2D(32, (3, 3), activation='relu', input_shape=(IMG_HEIGHT, IMG_WIDTH, NUM_CHANNELS)))
    model.add(layers.MaxPooling2D((2, 2)))

    # Second Convolutional Block
    model.add(layers.Conv2D(64, (3, 3), activation='relu'))
    model.add(layers.MaxPooling2D((2, 2)))

    # Third Convolutional Block
    model.add(layers.Conv2D(64, (3, 3), activation='relu'))

    # Flatten the output from convolutional layers to feed into dense layers
    model.add(layers.Flatten())
    
    # Dense (Fully Connected) Layers
    # These layers perform classification based on the features extracted by CNN layers.
    model.add(layers.Dense(64, activation='relu'))
    model.add(layers.Dense(NUM_CLASSES)) # Output layer, no activation here because we use from_logits=True in loss

    # Display the model's architecture
    model.summary()

    # Compile the model
    # Optimizer: How the model updates its weights based on training data. Adam is a popular choice.
    # Loss function: Measures how well the model predicts the correct labels.
    #                SparseCategoricalCrossentropy is suitable for integer labels.
    # Metrics: What we want to monitor during training (e.g., accuracy).
    model.compile(optimizer='adam',
                  loss=tf.keras.losses.SparseCategoricalCrossentropy(from_logits=True),
                  metrics=['accuracy'])
    
    print("CNN Model built and compiled successfully!")
    return model

# --- 3. Train the Model ---
def train_model(model, x_train, y_train, x_test, y_test):
    """
    Trains the provided CNN model using the training data.
    """
    print(f"\n--- 3. Training the Model for {EPOCHS} Epochs ---")
    
    history = model.fit(x_train, y_train, epochs=EPOCHS,
                        validation_data=(x_test, y_test),
                        batch_size=BATCH_SIZE)
    
    print("Model training complete!")
    return history

# --- 4. Evaluate and Plot Metrics ---
def evaluate_and_plot_metrics(model, x_test, y_test, history):
    """
    Evaluates the trained model on the test set and plots accuracy and loss curves.
    """
    print("\n--- 4. Evaluating Model Performance ---")
    
    test_loss, test_acc = model.evaluate(x_test, y_test, verbose=2)
    print(f"\nTest Accuracy: {test_acc:.4f}")
    print(f"Test Loss: {test_loss:.4f}")

    # Plot training and validation accuracy
    plt.figure(figsize=(12, 5))
    plt.subplot(1, 2, 1)
    plt.plot(history.history['accuracy'], label='Training Accuracy')
    plt.plot(history.history['val_accuracy'], label='Validation Accuracy')
    plt.xlabel('Epoch')
    plt.ylabel('Accuracy')
    plt.ylim([0, 1])
    plt.legend(loc='lower right')
    plt.title('Training and Validation Accuracy')

    # Plot training and validation loss
    plt.subplot(1, 2, 2)
    plt.plot(history.history['loss'], label='Training Loss')
    plt.plot(history.history['val_loss'], label='Validation Loss')
    plt.xlabel('Epoch')
    plt.ylabel('Loss')
    plt.legend(loc='upper right')
    plt.title('Training and Validation Loss')
    plt.suptitle("Model Performance Over Epochs")
    plt.show()
    
    print("Performance metrics plotted successfully!")

# --- 5. Save and Load Model ---
def save_and_load_model(model):
    """
    Saves the trained model to a file and then loads it back.
    """
    print("\n--- 5. Saving and Loading the Model ---")
    
    # Create directory if it doesn't exist
    os.makedirs(os.path.dirname(MODEL_SAVE_PATH) or '.', exist_ok=True)
    
    # Save the entire model to a HDF5 file
    model.save(MODEL_SAVE_PATH)
    print(f"Model saved to: {MODEL_SAVE_PATH}")

    # Load the saved model
    loaded_model = models.load_model(MODEL_SAVE_PATH)
    print("Model loaded successfully for inference!")
    return loaded_model

# --- 6. Inference on New Images ---
def make_predictions(loaded_model, x_test, y_test, class_names):
    """
    Demonstrates how to use the loaded model to make predictions on new images.
    """
    print("\n--- 6. Demonstrating Inference on New Images ---")
    
    # The loaded model needs to output probabilities, so we wrap it with a Softmax layer
    # or apply Softmax to the logits manually.
    # For this example, let's just apply Softmax to the raw predictions.
    
    # Select a few random images from the test set for demonstration
    num_samples_to_predict = 5
    random_indices = np.random.choice(len(x_test), num_samples_to_predict, replace=False)
    
    sample_images = x_test[random_indices]
    true_labels = y_test[random_indices]

    # Make predictions
    logits = loaded_model.predict(sample_images)
    probabilities = tf.nn.softmax(logits).numpy() # Apply softmax to get probabilities
    predicted_labels_indices = np.argmax(probabilities, axis=1) # Get the index of the highest probability

    plt.figure(figsize=(15, 6))
    plt.suptitle("Model Predictions on Sample Test Images", fontsize=16)
    for i in range(num_samples_to_predict):
        plt.subplot(1, num_samples_to_predict, i + 1)
        plt.imshow(sample_images[i])
        plt.xticks([])
        plt.yticks([])
        
        true_label_name = class_names[true_labels[i][0]]
        predicted_label_name = class_names[predicted_labels_indices[i]]
        
        color = 'green' if predicted_label_name == true_label_name else 'red'
        
        plt.xlabel(f"True: {true_label_name}\nPred: {predicted_label_name}", color=color)
        plt.title(f"Confidence: {probabilities[i][predicted_labels_indices[i]]:.2f}", fontsize=8)
    plt.tight_layout(rect=[0, 0.03, 1, 0.95]) # Adjust layout to prevent title overlap
    plt.show()

    print("Inference demonstration complete! Check the plots for predictions.")

# --- Main Execution Block ---
if __name__ == "__main__":
    print("🌟 Welcome to the CIFAR-10 Image Classifier! 🌟")
    print("Let's build, train, and test our very own CNN model.")

    # 1. Load and Preprocess Data
    x_train, y_train, x_test, y_test, class_names = load_and_preprocess_data()

    # 2. Build the CNN Model
    model = build_cnn_model()

    # 3. Train the Model
    history = train_model(model, x_train, y_train, x_test, y_test)

    # 4. Evaluate and Plot Metrics
    evaluate_and_plot_metrics(model, x_test, y_test, history)

    # 5. Save and Load Model
    loaded_model = save_and_load_model(model)

    # 6. Inference on New Images
    make_predictions(loaded_model, x_test, y_test, class_names)

    print("\n🎉 Image classification project completed! 🎉")
    print(f"You can find your trained model saved as '{MODEL_SAVE_PATH}'.")
    print("Feel free to experiment with the model architecture, epochs, or even try another dataset!")