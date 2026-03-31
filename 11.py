import numpy as np
import librosa
import librosa.display
import matplotlib.pyplot as plt
import soundfile as sf
import os
import random
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.metrics import accuracy_score, classification_report
from sklearn.preprocessing import StandardScaler

# --- Global Parameters ---
SR = 22050  # Sample rate (samples per second)
N_FFT = 2048 # Number of FFT points for spectrogram computation
HOP_LENGTH = 512 # Hop length for STFT (window overlap)
N_MFCC = 13 # Number of Mel-frequency cepstral coefficients to extract for classification

# --- Helper Functions for Audio File Management ---

def save_audio(audio_data, filename, sr=SR):
    """Saves a NumPy audio array to a WAV file."""
    try:
        sf.write(filename, audio_data, sr)
        print(f"Saved audio to: {filename}")
    except Exception as e:
        print(f"Oops! Error saving audio '{filename}': {e}")

def load_audio(filename, sr=SR):
    """Loads audio from a WAV file."""
    try:
        y, sr = librosa.load(filename, sr=sr)
        return y, sr
    except Exception as e:
        print(f"Oh dear! Error loading audio '{filename}': {e}")
        return None, None

# --- Part 1: Audio Processing with librosa ---

def visualize_spectrogram(audio_path, title="Spectrogram"):
    """
    Loads an audio file, computes its spectrogram, and visualizes it.
    A spectrogram shows the intensity of different frequencies over time.
    """
    print(f"\n--- Visualizing Spectrogram for {os.path.basename(audio_path)} ---")
    y, sr = load_audio(audio_path)
    if y is None: return

    # Compute Short-Time Fourier Transform (STFT)
    # This breaks the audio into short, overlapping segments and applies FFT to each.
    D = librosa.stft(y, n_fft=N_FFT, hop_length=HOP_LENGTH)
    
    # Convert the amplitude spectrogram to a decibel (dB) scale for better visualization.
    # Louder sounds will appear brighter.
    S_db = librosa.amplitude_to_db(np.abs(D), ref=np.max)

    plt.figure(figsize=(12, 4))
    librosa.display.specshow(S_db, sr=sr, x_axis='time', y_axis='log', hop_length=HOP_LENGTH)
    plt.colorbar(format='%+2.0f dB')
    plt.title(title)
    plt.tight_layout()
    
    # Save the plot to a file
    output_filename = f"spectrogram_{os.path.basename(audio_path).replace('.wav', '.png')}"
    plt.savefig(os.path.join(os.path.dirname(audio_path), output_filename))
    plt.show()
    print(f"Spectrogram saved as {output_filename}")

def simple_noise_reduction(noisy_audio_path, noise_segment_start_sec, noise_segment_end_sec, output_path):
    """
    Performs a very basic spectral subtraction for noise reduction.
    This method assumes a segment of the audio contains only noise,
    from which it estimates a noise profile to subtract from the entire signal.
    """
    print(f"\n--- Performing Simple Noise Reduction for {os.path.basename(noisy_audio_path)} ---")
    y_noisy, sr = load_audio(noisy_audio_path)
    if y_noisy is None: return

    # 1. Estimate noise profile from a "noise-only" segment
    # This part is crucial: we're assuming the noise is consistent and present
    # in the specified time segment without much desired signal.
    noise_segment = y_noisy[int(noise_segment_start_sec * sr) : int(noise_segment_end_sec * sr)]
    D_noise = librosa.stft(noise_segment, n_fft=N_FFT, hop_length=HOP_LENGTH)
    S_noise = np.abs(D_noise)
    
    # Average the magnitude spectrum of the noise to get a typical noise profile
    noise_profile = np.mean(S_noise, axis=1, keepdims=True)

    # 2. Process the entire noisy signal
    D_noisy_full = librosa.stft(y_noisy, n_fft=N_FFT, hop_length=HOP_LENGTH)
    S_noisy_full = np.abs(D_noisy_full)
    phase_noisy_full = np.exp(1j * np.angle(D_noisy_full)) # Preserve the phase information

    # 3. Apply spectral subtraction
    # We subtract the estimated noise magnitude from the noisy signal's magnitude.
    # `np.maximum(0, ...)` ensures magnitudes don't go negative.
    # Multiplying `noise_profile` by a factor (e.g., 1.5) can make the reduction more aggressive.
    S_denoised = np.maximum(0, S_noisy_full - noise_profile * 1.5)

    # 4. Reconstruct the denoised signal using the denoised magnitudes and original phase
    y_denoised = librosa.istft(S_denoised * phase_noisy_full, hop_length=HOP_LENGTH)

    save_audio(y_denoised, output_path, sr)
    visualize_spectrogram(output_path, title=f"Denoised Spectrogram ({os.path.basename(output_path)})")
    print(f"Noise reduction complete! Denoised audio saved to {output_path}")

def pitch_shift_audio(audio_path, n_steps, output_path):
    """
    Loads an audio file, pitch-shifts it by `n_steps` semitones, and saves the result.
    Positive `n_steps` increases pitch, negative `n_steps` decreases it.
    """
    print(f"\n--- Pitch Shifting Audio for {os.path.basename(audio_path)} by {n_steps} semitones ---")
    y, sr = load_audio(audio_path)
    if y is None: return

    # librosa.effects.pitch_shift changes the pitch without changing the tempo.
    y_shifted = librosa.effects.pitch_shift(y=y, sr=sr, n_steps=n_steps)
    save_audio(y_shifted, output_path, sr)
    print(f"Pitch-shifted audio saved to {output_path}")

# --- Part 2: Audio Classifier (Speech vs. Music) ---

def generate_synthetic_audio(audio_type, duration_sec, sr=SR, freq_range=(200, 800)):
    """
    Generates simple synthetic audio for classification demonstration.
    - 'speech' simulates a noisy, varying frequency signal.
    - 'music' simulates a more harmonic, sustained chord/tone.
    """
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False)
    if audio_type == 'speech':
        # Simulate speech-like signal: varying frequency with some noise
        # A frequency sweep with some modulation and added noise
        freq = np.interp(t, [0, duration_sec], [freq_range[0], freq_range[1]]) + np.sin(2 * np.pi * 5 * t) * 100
        y = 0.5 * np.sin(2 * np.pi * freq * t)
        y += 0.1 * np.random.randn(len(t)) # Add some white noise
        y *= np.hanning(len(t)) # Apply Hanning window to avoid clicks at start/end
    elif audio_type == 'music':
        # Simulate music-like signal: a sustained simple chord
        freq1 = random.uniform(freq_range[0], freq_range[1])
        freq2 = freq1 * 1.25 # A simple perfect fourth harmonic relationship
        freq3 = freq1 * 1.5 # A simple perfect fifth harmonic relationship
        y = 0.4 * np.sin(2 * np.pi * freq1 * t)
        y += 0.3 * np.sin(2 * np.pi * freq2 * t)
        y += 0.2 * np.sin(2 * np.pi * freq3 * t)
        y *= np.hanning(len(t)) # Apply Hanning window
    else:
        raise ValueError("audio_type must be 'speech' or 'music'")
    
    # Normalize amplitude to prevent clipping and ensure consistent volume
    return y / np.max(np.abs(y)) * 0.6 if np.max(np.abs(y)) > 0 else y

def extract_mfcc_features(audio_data, sr=SR, n_mfcc=N_MFCC):
    """
    Extracts Mel-frequency cepstral coefficients (MFCCs) from audio data.
    For classification, we often need fixed-size input. A common approach
    is to take the mean of MFCCs over the time axis, resulting in a single
    feature vector per audio sample.
    """
    # Compute MFCCs. This results in a 2D array (n_mfcc x time_frames).
    mfccs = librosa.feature.mfcc(y=audio_data, sr=sr, n_mfcc=n_mfcc, hop_length=HOP_LENGTH)
    
    # Take the mean of MFCCs across all time frames.
    # This reduces the 2D array to a 1D vector of `n_mfcc` length.
    mfccs_processed = np.mean(mfccs.T, axis=0) # Transpose to average over time frames
    
    return mfccs_processed

# --- Main Execution Block ---
if __name__ == "__main__":
    # Create an output directory for generated audio and images
    output_dir = "audio_output"
    os.makedirs(output_dir, exist_ok=True)

    print("Hello there! Let's explore some audio magic with Python!")

    # --- Part 1: Audio Processing Demonstrations ---
    print("\n--- Starting Audio Processing Demonstrations ---")

    # 1. Generate a sample audio file for processing
    # We'll create a simple signal with some noise at the beginning to demonstrate noise reduction.
    duration_demo = 5 # seconds
    t_demo = np.linspace(0, duration_demo, int(SR * duration_demo), endpoint=False)
    freq_demo = 440 # Hz (A4 note)
    clean_signal = 0.6 * np.sin(2 * np.pi * freq_demo * t_demo)
    
    # Add some noise, making it more prominent at the start for noise estimation
    noise_part = 0.3 * np.random.randn(int(SR * 1.0)) # Noise for first second
    signal_part = clean_signal[int(SR * 1.0):] + 0.05 * np.random.randn(len(t_demo) - int(SR * 1.0)) # Signal with less noise
    
    noisy_signal = np.concatenate((noise_part, signal_part))

    sample_audio_path = os.path.join(output_dir, "sample_noisy_audio.wav")
    save_audio(noisy_signal, sample_audio_path)

    # a. Spectrogram Visualization
    visualize_spectrogram(sample_audio_path, title="Original Noisy Audio Spectrogram")

    # b. Simple Noise Reduction
    denoised_audio_path = os.path.join(output_dir, "sample_denoised_audio.wav")
    # We'll assume the first 1 second of the audio is primarily noise for our estimation.
    simple_noise_reduction(sample_audio_path, noise_segment_start_sec=0, noise_segment_end_sec=1, output_path=denoised_audio_path)

    # c. Pitch Shifting
    # Let's shift the original noisy audio up by 4 semitones (a major third)
    pitch_shifted_path_up = os.path.join(output_dir, "sample_pitch_shifted_up.wav")
    pitch_shift_audio(sample_audio_path, n_steps=4, output_path=pitch_shifted_path_up)
    
    # And down by 3 semitones (a minor third)
    pitch_shifted_path_down = os.path.join(output_dir, "sample_pitch_shifted_down.wav")
    pitch_shift_audio(sample_audio_path, n_steps=-3, output_path=pitch_shifted_path_down)

    print("\n--- Audio Processing Demonstrations Complete! Check the 'audio_output' folder for results. ---")

    # --- Part 2: Audio Classifier (Speech vs. Music) ---
    print("\n--- Starting Audio Classification Demo (Speech vs. Music) ---")
    print("We'll train a simple neural network to distinguish between synthetic 'speech' and 'music' sounds.")

    # 1. Generate Synthetic Dataset for Classification
    num_samples_per_class = 100 # Number of audio samples for each category
    duration_classification = 2 # seconds for each sample (keep it short for faster processing)
    
    features = [] # This will store our MFCC feature vectors
    labels = []   # 0 for 'speech', 1 for 'music'

    print(f"Generating {num_samples_per_class} 'speech' and {num_samples_per_class} 'music' samples...")
    
    for i in range(num_samples_per_class):
        # Generate and extract features for 'speech'
        speech_audio = generate_synthetic_audio('speech', duration_classification)
        speech_features = extract_mfcc_features(speech_audio, SR)
        features.append(speech_features)
        labels.append(0) # Assign label 0 for speech

        # Generate and extract features for 'music'
        music_audio = generate_synthetic_audio('music', duration_classification)
        music_features = extract_mfcc_features(music_audio, SR)
        features.append(music_features)
        labels.append(1) # Assign label 1 for music

    X = np.array(features) # Our feature matrix
    y = np.array(labels)   # Our target labels

    print(f"Dataset created: {X.shape[0]} samples, each with {X.shape[1]} features.")

    # 2. Preprocessing: Scale features
    # Scaling helps neural networks converge faster and perform better.
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    print("Features have been scaled.")

    # 3. Split Data into Training and Testing Sets
    # We'll use 80% of the data for training and 20% for testing.
    X_train, X_test, y_train, y_test = train_test_split(X_scaled, y, test_size=0.2, random_state=42, stratify=y)
    print(f"Training samples: {len(X_train)}, Test samples: {len(X_test)}")

    # 4. Build and Train a Simple Neural Network (MLPClassifier)
    # MLPClassifier is a straightforward feedforward neural network.
    print("\nBuilding and training our MLPClassifier (Neural Network)...")
    mlp = MLPClassifier(
        hidden_layer_sizes=(64, 32), # Two hidden layers: first with 64 neurons, second with 32
        max_iter=500,               # Maximum number of training iterations (epochs)
        alpha=0.0001,               # L2 regularization parameter to prevent overfitting
        solver='adam',              # The optimizer algorithm for weight updates
        random_state=42,            # For reproducible results
        verbose=True,               # Let's see the training progress!
        learning_rate_init=0.001,   # Initial learning rate
        early_stopping=True,        # Stop training if validation score doesn't improve
        n_iter_no_change=10         # Number of epochs to wait for improvement before stopping
    )

    mlp.fit(X_train, y_train)
    print("Training complete!")

    # 5. Evaluate the Classifier
    y_pred = mlp.predict(X_test)
    accuracy = accuracy_score(y_test, y_pred)
    
    print(f"\n--- Classifier Evaluation ---")
    print(f"Accuracy on test set: {accuracy:.4f}")
    print("\nDetailed Classification Report:")
    # The target_names help make the report more readable.
    print(classification_report(y_test, y_pred, target_names=['Speech', 'Music']))

    # 6. Test with a new, unseen sample
    print("\n--- Testing with a brand new, unseen sample! ---")
    
    # Let's generate a new 'speech' sample and see what our model predicts
    new_speech_audio = generate_synthetic_audio('speech', duration_classification)
    new_speech_features = extract_mfcc_features(new_speech_audio, SR)
    # Remember to scale the new sample's features just like the training data
    new_speech_features_scaled = scaler.transform(new_speech_features.reshape(1, -1)) # Reshape for single sample prediction
    prediction_speech = mlp.predict(new_speech_features_scaled)
    print(f"A new 'speech' sample was predicted as: {'Music' if prediction_speech[0] == 1 else 'Speech'}")

    # Now, a new 'music' sample
    new_music_audio = generate_synthetic_audio('music', duration_classification)
    new_music_features = extract_mfcc_features(new_music_audio, SR)
    new_music_features_scaled = scaler.transform(new_music_features.reshape(1, -1))
    prediction_music = mlp.predict(new_music_features_scaled)
    print(f"A new 'music' sample was predicted as: {'Music' if prediction_music[0] == 1 else 'Speech'}")

    print("\n--- Audio Classification Demo Complete! ---")
    print(f"All generated audio files and spectrogram images are neatly organized in the '{output_dir}' directory.")
    print("Feel free to play around with the parameters and listen to the results!")