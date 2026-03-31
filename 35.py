# data_preprocessor.py
import cv2
import dlib
import numpy as np
import os
from tqdm import tqdm # For progress bars

from config import (
    REAL_VIDEOS_DIR, FAKE_VIDEOS_DIR, PROCESSED_DATA_DIR,
    DLIB_LANDMARK_PREDICTOR, FACE_SIZE, FRAME_SKIP, MAX_FRAMES_PER_VIDEO
)

# Initialize Dlib face detector and landmark predictor
detector = dlib.get_frontal_face_detector()
predictor = dlib.shape_predictor(DLIB_LANDMARK_PREDICTOR)

def get_face_landmarks(image, face):
    """Extracts 68 facial landmarks from a detected face."""
    return predictor(image, face)

def align_and_crop_face(image, landmarks, target_size=FACE_SIZE):
    """
    Aligns and crops a face based on landmarks.
    Simplified version: just crops the bounding box.
    A more advanced version would use affine transformations for precise alignment.
    """
    # Get bounding box from dlib.rectangle
    x1, y1, x2, y2 = face.left(), face.top(), face.right(), face.bottom()
    
    # Add some padding to the bounding box
    padding_x = int((x2 - x1) * 0.1)
    padding_y = int((y2 - y1) * 0.1)
    x1 = max(0, x1 - padding_x)
    y1 = max(0, y1 - padding_y)
    x2 = min(image.shape[1], x2 + padding_x)
    y2 = min(image.shape[0], y2 + padding_y)

    cropped_face = image[y1:y2, x1:x2]
    
    if cropped_face.size == 0:
        return None

    # Resize to target_size
    resized_face = cv2.resize(cropped_face, target_size, interpolation=cv2.INTER_AREA)
    return resized_face

def process_video(video_path: str, output_dir: str, label: str):
    """
    Processes a single video: extracts frames, detects faces, crops, and saves.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Error: Could not open video {video_path}")
        return

    frame_count = 0
    saved_faces_count = 0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    # Create output directory for this video's faces
    video_name = os.path.splitext(os.path.basename(video_path))[0]
    video_output_dir = os.path.join(output_dir, label, video_name)
    os.makedirs(video_output_dir, exist_ok=True)

    print(f"Processing video: {video_path}")
    for i in tqdm(range(total_frames), desc=f"Extracting faces from {video_name}"):
        ret, frame = cap.read()
        if not ret:
            break

        if i % FRAME_SKIP != 0:
            continue
        
        if saved_faces_count >= MAX_FRAMES_PER_VIDEO:
            break

        # Convert to grayscale for Dlib detector (faster)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = detector(gray, 1) # 1 means upsample the image 1 time

        if faces:
            # For simplicity, we take the first detected face
            face = faces[0]
            landmarks = get_face_landmarks(gray, face)
            
            cropped_aligned_face = align_and_crop_face(frame, landmarks)
            
            if cropped_aligned_face is not None:
                output_filename = os.path.join(video_output_dir, f"frame_{frame_count:04d}.jpg")
                cv2.imwrite(output_filename, cropped_aligned_face)
                saved_faces_count += 1
        frame_count += 1

    cap.release()
    print(f"Finished processing {video_name}. Saved {saved_faces_count} faces.")


def generate_processed_dataset():
    """
    Orchestrates processing all real and fake videos.
    """
    print("\n--- Starting Data Preprocessing ---")

    # Process real videos
    for video_file in os.listdir(REAL_VIDEOS_DIR):
        if video_file.endswith(('.mp4', '.avi', '.mov')):
            video_path = os.path.join(REAL_VIDEOS_DIR, video_file)
            process_video(video_path, PROCESSED_DATA_DIR, "real")

    # Process fake videos
    for video_file in os.listdir(FAKE_VIDEOS_DIR):
        if video_file.endswith(('.mp4', '.avi', '.mov')):
            video_path = os.path.join(FAKE_VIDEOS_DIR, video_file)
            process_video(video_path, PROCESSED_DATA_DIR, "fake")
            
    print("\n--- Data Preprocessing Complete ---")

if __name__ == "__main__":
    # This block will only run if data_preprocessor.py is executed directly
    # You would place your real and fake videos in datasets/real_videos and datasets/fake_videos
    # For a quick test, you can use a short video file.
    
    # Example: Create dummy video directories if they don't exist
    os.makedirs(REAL_VIDEOS_DIR, exist_ok=True)
    os.makedirs(FAKE_VIDEOS_DIR, exist_ok=True)
    
    print("Please place your video files in the 'datasets/real_videos/' and 'datasets/fake_videos/' folders.")
    print(f"Example: {os.path.join(REAL_VIDEOS_DIR, 'my_real_video.mp4')}")
    print(f"Example: {os.path.join(FAKE_VIDEOS_DIR, 'my_deepfake_video.mp4')}")
    
    # After placing videos, uncomment and run this:
    # generate_processed_dataset()
    # print(f"Processed faces saved to: {PROCESSED_DATA_DIR}")
# model_builder.py
import tensorflow as tf
from tensorflow.keras import layers, models
from config import FACE_SIZE, LEARNING_RATE

def build_deepfake_detector_cnn(input_shape=(FACE_SIZE[0], FACE_SIZE[1], 3)):
    """
    Builds a Convolutional Neural Network (CNN) for deepfake detection.
    Input: Cropped and aligned face images.
    Output: Binary classification (real/fake).
    """
    model = models.Sequential([
        # Convolutional Layer 1
        layers.Conv2D(32, (3, 3), activation='relu', input_shape=input_shape),
        layers.MaxPooling2D((2, 2)),
        
        # Convolutional Layer 2
        layers.Conv2D(64, (3, 3), activation='relu'),
        layers.MaxPooling2D((2, 2)),
        
        # Convolutional Layer 3
        layers.Conv2D(128, (3, 3), activation='relu'),
        layers.MaxPooling2D((2, 2)),
        
        # Flatten the output for the Dense layers
        layers.Flatten(),
        
        # Dense Layer 1
        layers.Dense(128, activation='relu'),
        layers.Dropout(0.5), # Dropout for regularization
        
        # Output Layer (Binary Classification)
        layers.Dense(1, activation='sigmoid') # Sigmoid for binary classification
    ])

    # Compile the model
    model.compile(optimizer=tf.keras.optimizers.Adam(learning_rate=LEARNING_RATE),
                  loss='binary_crossentropy',
                  metrics=['accuracy'])
    
    model.summary()
    return model

if __name__ == "__main__":
    # Example of building and summarizing the model
    model = build_deepfake_detector_cnn()
    print("CNN model built successfully.")
# trainer.py
import tensorflow as tf
from tensorflow.keras.preprocessing.image import ImageDataGenerator
import numpy as np
import os
from sklearn.model_selection import train_test_split
from sklearn.utils import shuffle

from config import (
    PROCESSED_DATA_DIR, FACE_SIZE, EPOCHS, BATCH_SIZE,
    VALIDATION_SPLIT, TRAINED_MODEL_PATH
)
from model_builder import build_deepfake_detector_cnn

def load_processed_data():
    """
    Loads processed face images and their labels.
    """
    images = []
    labels = [] # 0 for real, 1 for fake

    print("Loading processed real faces...")
    real_faces_dir = os.path.join(PROCESSED_DATA_DIR, "real")
    for video_dir in os.listdir(real_faces_dir):
        full_video_dir = os.path.join(real_faces_dir, video_dir)
        if os.path.isdir(full_video_dir):
            for img_file in os.listdir(full_video_dir):
                img_path = os.path.join(full_video_dir, img_file)
                img = tf.keras.preprocessing.image.load_img(img_path, target_size=FACE_SIZE)
                img_array = tf.keras.preprocessing.image.img_to_array(img)
                images.append(img_array)
                labels.append(0) # Label 0 for real

    print("Loading processed fake faces...")
    fake_faces_dir = os.path.join(PROCESSED_DATA_DIR, "fake")
    for video_dir in os.listdir(fake_faces_dir):
        full_video_dir = os.path.join(fake_faces_dir, video_dir)
        if os.path.isdir(full_video_dir):
            for img_file in os.listdir(full_video_dir):
                img_path = os.path.join(full_video_dir, img_file)
                img = tf.keras.preprocessing.image.load_img(img_path, target_size=FACE_SIZE)
                img_array = tf.keras.preprocessing.image.img_to_array(img)
                images.append(img_array)
                labels.append(1) # Label 1 for fake

    images = np.array(images)
    labels = np.array(labels)

    # Normalize pixel values to [0, 1]
    images = images.astype('float32') / 255.0
    
    return shuffle(images, labels, random_state=42) # Shuffle to mix real/fake

def train_model():
    """
    Trains the deepfake detection CNN.
    """
    print("\n--- Starting Model Training ---")

    X, y = load_processed_data()

    if len(X) == 0:
        print("No processed data found. Please run data_preprocessor.py first.")
        return

    # Split data into training and validation sets
    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=VALIDATION_SPLIT, random_state=42)

    print(f"Training samples: {len(X_train)}, Validation samples: {len(X_val)}")

    # Build the CNN model
    model = build_deepfake_detector_cnn()

    # Data augmentation (optional, but good for robustness)
    datagen = ImageDataGenerator(
        rotation_range=10,
        width_shift_range=0.1,
        height_shift_range=0.1,
        shear_range=0.1,
        zoom_range=0.1,
        horizontal_flip=True,
        fill_mode='nearest'
    )

    print("Training the model...")
    history = model.fit(
        datagen.flow(X_train, y_train, batch_size=BATCH_SIZE),
        epochs=EPOCHS,
        validation_data=(X_val, y_val),
        callbacks=[tf.keras.callbacks.EarlyStopping(patience=5, monitor='val_loss', restore_best_weights=True)]
    )

    # Save the trained model
    model.save(TRAINED_MODEL_PATH)
    print(f"Model trained and saved to {TRAINED_MODEL_PATH}")

    # Optional: Plot training history
    # import matplotlib.pyplot as plt
    # plt.plot(history.history['accuracy'], label='accuracy')
    # plt.plot(history.history['val_accuracy'], label = 'val_accuracy')
    # plt.xlabel('Epoch')
    # plt.ylabel('Accuracy')
    # plt.ylim([0.5, 1])
    # plt.legend(loc='lower right')
    # plt.show()

if __name__ == "__main__":
    train_model()
# detector.py
import cv2
import dlib
import numpy as np
import tensorflow as tf
import os
from collections import deque

from config import (
    DLIB_LANDMARK_PREDICTOR, FACE_SIZE, FRAME_SKIP,
    TRAINED_MODEL_PATH
)
from data_preprocessor import detector, predictor, align_and_crop_face # Reuse Dlib setup

# Load the trained model
try:
    model = tf.keras.models.load_model(TRAINED_MODEL_PATH)
    print(f"Loaded trained model from {TRAINED_MODEL_PATH}")
except Exception as e:
    print(f"Error loading model: {e}. Please ensure the model is trained and saved.")
    model = None # Set model to None if loading fails

def predict_deepfake_in_video(video_path: str, confidence_threshold: float = 0.7) -> dict:
    """
    Analyzes a video frame by frame to detect deepfakes.
    Returns a dictionary with overall prediction and frame-level details.
    """
    if model is None:
        return {"status": "error", "message": "Model not loaded. Cannot make predictions."}

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return {"status": "error", "message": f"Could not open video {video_path}"}

    frame_predictions = [] # Store (frame_number, prediction_score)
    real_count = 0
    fake_count = 0
    
    print(f"\nAnalyzing video: {video_path}")
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    for i in range(total_frames):
        ret, frame = cap.read()
        if not ret:
            break

        if i % FRAME_SKIP != 0:
            continue

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = detector(gray, 1)

        if faces:
            face = faces[0]
            landmarks = predictor(gray, face)
            cropped_aligned_face = align_and_crop_face(frame, landmarks)

            if cropped_aligned_face is not None:
                # Preprocess for model input
                input_face = np.expand_dims(cropped_aligned_face.astype('float32') / 255.0, axis=0)
                
                # Make prediction
                prediction = model.predict(input_face, verbose=0)[0][0] # Get scalar prediction
                frame_predictions.append((i, prediction))

                if prediction > 0.5: # Model predicts fake
                    fake_count += 1
                else: # Model predicts real
                    real_count += 1
        
        # Optional: Display frame with prediction (for real-time feedback)
        # if frame_predictions:
        #     display_frame = frame.copy()
        #     label = "FAKE" if frame_predictions[-1][1] > 0.5 else "REAL"
        #     color = (0, 0, 255) if frame_predictions[-1][1] > 0.5 else (0, 255, 0)
        #     cv2.putText(display_frame, f"{label}: {frame_predictions[-1][1]:.2f}", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2, cv2.LINE_AA)
        #     cv2.imshow("Deepfake Detector", display_frame)
        #     if cv2.waitKey(1) & 0xFF == ord('q'):
        #         break

    cap.release()
    # cv2.destroyAllWindows()

    if not frame_predictions:
        return {"status": "no_faces_detected", "message": "No faces detected or processed in the video."}

    # Aggregate predictions for the entire video
    # Simple majority vote or average confidence
    avg_confidence_fake = np.mean([p[1] for p in frame_predictions])
    
    overall_prediction_label = "FAKE" if avg_confidence_fake > confidence_threshold else "REAL"
    
    result = {
        "status": "success",
        "video_path": video_path,
        "total_frames_analyzed": len(frame_predictions),
        "avg_confidence_fake": float(avg_confidence_fake),
        "overall_prediction": overall_prediction_label,
        "details": f"Out of {len(frame_predictions)} analyzed frames, {fake_count} were classified as FAKE and {real_count} as REAL."
    }
    return result

if __name__ == "__main__":
    # Example usage:
    # Make sure you have a video file for testing, e.g., test_video.mp4 in the root directory
    test_video_path = "test_video.mp4" 
    if not os.path.exists(test_video_path):
        print(f"Please place a test video '{test_video_path}' in the root directory to run this script directly.")
        print("Alternatively, run main.py for a full workflow.")
    else:
        if model:
            prediction_result = predict_deepfake_in_video(test_video_path)
            print("\n--- Prediction Result ---")
            print(prediction_result)
        else:
            print("Model not available for prediction. Please train the model first.")
# main.py
import os
import sys

from data_preprocessor import generate_processed_dataset
from trainer import train_model
from detector import predict_deepfake_in_video
from config import REAL_VIDEOS_DIR, FAKE_VIDEOS_DIR, TRAINED_MODEL_PATH

def main():
    print("--- Deepfake Detection Tool ---")
    print("This tool helps detect manipulated video content.")
    print("Please ensure you have placed your Dlib shape predictor model in the 'models/' directory.")
    print(f"Expected Dlib model path: {os.path.join(os.getcwd(), 'models', 'shape_predictor_68_face_landmarks.dat')}")
    
    # --- Step 1: Data Preprocessing ---
    print("\n[Step 1/3] Preparing dataset...")
    print(f"Ensure your real videos are in: {REAL_VIDEOS_DIR}")
    print(f"Ensure your fake videos are in: {FAKE_VIDEOS_DIR}")
    
    user_input = input("Do you want to run data preprocessing (extract faces from videos)? (y/n): ").lower()
    if user_input == 'y':
        generate_processed_dataset()
    else:
        print("Skipping data preprocessing. Assuming processed data is already available.")

    # --- Step 2: Model Training ---
    print("\n[Step 2/3] Training the Deepfake Detection Model...")
    user_input = input("Do you want to train the CNN model? (y/n): ").lower()
    if user_input == 'y':
        train_model()
    else:
        print("Skipping model training. Assuming a trained model is available.")

    # --- Step 3: Deepfake Detection ---
    print("\n[Step 3/3] Detecting Deepfakes in a new video...")
    if not os.path.exists(TRAINED_MODEL_PATH):
        print("Error: Trained model not found. Please train the model first (Step 2).")
        sys.exit(1)

    while True:
        test_video_path = input("Enter the path to the video you want to analyze (or 'q' to quit): ").strip()
        if test_video_path.lower() == 'q':
            break
        
        if not os.path.exists(test_video_path):
            print(f"Error: Video file not found at '{test_video_path}'. Please try again.")
            continue

        prediction_result = predict_deepfake_in_video(test_video_path)
        print("\n--- Deepfake Analysis Result ---")
        print(f"Video: {prediction_result.get('video_path', 'N/A')}")
        print(f"Overall Prediction: {prediction_result.get('overall_prediction', 'N/A')}")
        print(f"Average Confidence (Fake): {prediction_result.get('avg_confidence_fake', 'N/A'):.4f}")
        print(f"Details: {prediction_result.get('details', 'N/A')}")
        print("-" * 50)

    print("\nThank you for using the Deepfake Detector. Goodbye!")

if __name__ == "__main__":
    main()