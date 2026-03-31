import librosa
import librosa.display
import numpy as np
import matplotlib.pyplot as plt

def process_audio(file_path):
    # 1. Load the audio file
    print(f"[System] Loading audio: {file_path}")
    y, sr = librosa.load(file_path)

    # 2. Spectrogram Visualization
    plt.figure(figsize=(12, 8))
    
    plt.subplot(3, 1, 1)
    D = librosa.amplitude_to_db(np.abs(librosa.stft(y)), ref=np.max)
    librosa.display.specshow(D, y_axis='log', x_axis='time', sr=sr)
    plt.colorbar(format='%+2.0f dB')
    plt.title('Log-frequency Power Spectrogram')

    # 3. Noise Reduction (Simple Spectral Subtraction)
    # We estimate noise from the first 0.5 seconds of the clip
    noise_part = y[:int(0.5 * sr)]
    reduced_noise = y - np.mean(noise_part) 
    
    plt.subplot(3, 1, 2)
    librosa.display.waveshow(reduced_noise, sr=sr, alpha=0.5)
    plt.title('Noise Reduced Waveform')

    # 4. Pitch Shifting
    # Shift up by 4 semitones
    y_shifted = librosa.effects.pitch_shift(y, sr=sr, n_steps=4)
    
    plt.subplot(3, 1, 3)
    librosa.display.waveshow(y_shifted, sr=sr, color='r', alpha=0.5)
    plt.title('Pitch Shifted Waveform (+4 Semitones)')

    plt.tight_layout()
    plt.show()

# Example usage (requires a local .wav file)
# process_audio('industrial_fan_recording.wav')
import librosa
import numpy as np
from sklearn.neural_network import MLPClassifier
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

def extract_features(signal, sr):
    """Extracts mean MFCCs from an audio signal."""
    mfccs = librosa.feature.mfcc(y=signal, sr=sr, n_mfcc=13)
    return np.mean(mfccs.T, axis=0)

def train_audio_classifier():
    print("[AI] Initializing Audio Event Classifier...")
    
    # Simulated Data Generation (In a real scenario, load .wav files)
    # Class 0: Speech (Simulated by low-frequency pulses)
    # Class 1: Music (Simulated by complex sine waves)
    X = []
    y_labels = []

    for _ in range(50):
        # Generate dummy "Speech-like" data
        speech_sample = np.random.normal(0, 1, 22050)
        X.append(extract_features(speech_sample, 22050))
        y_labels.append(0) # Speech

        # Generate dummy "Music-like" data
        t = np.linspace(0, 1, 22050)
        music_sample = np.sin(2 * np.pi * 440 * t) + np.sin(2 * np.pi * 880 * t)
        X.append(extract_features(music_sample, 22050))
        y_labels.append(1) # Music

    X = np.array(X)
    y_labels = np.array(y_labels)

    # Preprocessing
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    X_train, X_test, y_train, y_test = train_test_split(X_scaled, y_labels, test_size=0.2)

    # Simple Neural Network (MLP)
    clf = MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=500, activation='relu')
    clf.fit(X_train, y_train)

    accuracy = clf.score(X_test, y_test)
    print(f"[Results] Model Training Complete. Accuracy: {accuracy * 100:.2f}%")

    return clf, scaler

# Run the training
model, data_scaler = train_audio_classifier()

# Prediction Example
test_signal = np.random.normal(0, 1, 22050) # Random noise
features = data_scaler.transform([extract_features(test_signal, 22050)])
prediction = model.predict(features)
label = "Music" if prediction[0] == 1 else "Speech"
print(f"[Prediction] The input audio is classified as: {label}")