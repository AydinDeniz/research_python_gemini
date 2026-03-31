import cv2
import dlib
import numpy as np
import tensorflow as tf
from tensorflow.keras import layers, models

# --- Configuration ---
LANDMARK_MODEL_PATH = "shape_predictor_68_face_landmarks.dat"
IMG_SIZE = 128  # Size for the CNN input

# Initialize Dlib's face detector and landmark predictor
detector = dlib.get_frontal_face_detector()
predictor = dlib.shape_predictor(LANDMARK_MODEL_PATH)

def build_classifier():
    """
    Creates a simple CNN to classify face crops as Real or Fake.
    In a production Siemens app, use a pre-trained Xception or EfficientNet.
    """
    model = models.Sequential([
        layers.Conv2D(32, (3, 3), activation='relu', input_shape=(IMG_SIZE, IMG_SIZE, 3)),
        layers.MaxPooling2D((2, 2)),
        layers.Conv2D(64, (3, 3), activation='relu'),
        layers.MaxPooling2D((2, 2)),
        layers.Flatten(),
        layers.Dense(64, activation='relu'),
        layers.Dense(1, activation='sigmoid') # 0 = Real, 1 = Fake
    ])
    model.compile(optimizer='adam', loss='binary_crossentropy', metrics=['accuracy'])
    return model

def extract_face_and_landmarks(frame):
    """Detects faces and returns a cropped image and landmark points."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = detector(gray)
    
    for face in faces:
        # Get landmarks
        shape = predictor(gray, face)
        landmarks = np.array([[p.x, p.y] for p in shape.parts()])
        
        # Crop and resize face for CNN
        x, y, w, h = (face.left(), face.top(), face.width(), face.height())
        face_crop = frame[y:y+h, x:x+w]
        if face_crop.size > 0:
            face_crop = cv2.resize(face_crop, (IMG_SIZE, IMG_SIZE))
            return face_crop, landmarks
            
    return None, None

def analyze_video(video_path, model):
    """Processes a video and predicts the likelihood of it being a deepfake."""
    cap = cv2.VideoCapture(video_path)
    predictions = []
    
    print(f"--- Analyzing Video: {video_path} ---")
    
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break
            
        face, landmarks = extract_face_and_landmarks(frame)
        
        if face is not None:
            # Normalize and predict
            face_input = np.expand_dims(face / 255.0, axis=0)
            prob = model.predict(face_input, verbose=0)[0][0]
            predictions.append(prob)
            
            # Visual feedback (for debugging)
            label = "FAKE" if prob > 0.5 else "REAL"
            color = (0, 0, 255) if prob > 0.5 else (0, 255, 0)
            cv2.putText(frame, f"{label} ({prob:.2f})", (50, 50), 
                        cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)
            cv2.imshow('Siemens VeriFace Analysis', frame)
            
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()
    
    if predictions:
        avg_prob = np.mean(predictions)
        result = "⚠️ DEEPFAKE DETECTED" if avg_prob > 0.5 else "✅ AUTHENTIC CONTENT"
        print(f"Final Result: {result} (Confidence: {avg_prob:.2f})")

if __name__ == "__main__":
    # 1. Initialize the model
    # Note: In a real scenario, you would load a weights file here:
    # model = tf.keras.models.load_model('siemens_deepfake_v1.h5')
    my_model = build_classifier()
    
    # 2. Run analysis
    # analyze_video("internal_comm_test.mp4", my_model)
    print("Detector initialized. Please provide a trained model to start analysis.")