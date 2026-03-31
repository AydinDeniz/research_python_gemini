import os
import time
import tempfile
from datetime import datetime

# Core Magenta libraries
from magenta.models.melody_rnn import melody_rnn_sequence_generator
from magenta.models.shared import sequence_generator_bundle
from magenta.music import midi_io
from magenta.music import note_sequence_to_midi_file
from magenta.music import sequences_lib

# TensorFlow for logging suppression
import tensorflow as tf

# For MIDI playback via audio (requires fluidsynth executable and a soundfont)
try:
    import fluidsynth
    # Default soundfont path (adjust for your system)
    # You'll need to download a soundfont, e.g., FluidR3_GM.sf2
    # Place it in your project directory or provide a full path.
    DEFAULT_SOUNDFONT = os.path.join(os.path.dirname(__file__), "FluidR3_GM.sf2")
    if not os.path.exists(DEFAULT_SOUNDFONT):
        print(f"Warning: Soundfont not found at {DEFAULT_SOUNDFONT}. Playback might fail. Please download FluidR3_GM.sf2 or similar and place it in the script's directory, or update DEFAULT_SOUNDFONT path.")
        fluidsynth_available = False
    else:
        fluidsynth_available = True
except ImportError:
    print("Warning: pyfluidsynth not installed. Real-time audio playback will not be available.")
    fluidsynth_available = False
except Exception as e:
    print(f"Warning: Could not initialize pyfluidsynth ({e}). Real-time audio playback will not be available. Ensure 'fluidsynth' executable is in your PATH.")
    fluidsynth_available = False

# Suppress TensorFlow warnings and info messages
tf.get_logger().setLevel('ERROR')

# --- Configuration ---
# Choose a pre-trained MelodyRNN model checkpoint.
# 'basic_rnn' is a good general-purpose model.
# You can find more checkpoints at: https://github.com/magenta/magenta/tree/main/magenta/models/melody_rnn/checkpoints
MELODY_RNN_BUNDLE_URL = "https://storage.googleapis.com/magentadata/models/melody_rnn/bundles/basic_rnn.mag"
BUNDLE_NAME = "basic_rnn.mag"
OUTPUT_DIR = "generated_music" # Directory to save MIDI files

# --- Helper Functions ---

def load_model(bundle_url, bundle_name):
    """Loads a pre-trained MelodyRNN model."""
    print(f"Loading Magenta model from {bundle_url}...")
    
    # Download the bundle if not already present
    bundle_path = os.path.join(tempfile.gettempdir(), bundle_name)
    if not os.path.exists(bundle_path):
        print(f"Downloading bundle to {bundle_path}...")
        tf.io.gfile.copy(bundle_url, bundle_path, overwrite=True)
        print("Download complete.")

    bundle = sequence_generator_bundle.read_bundle_file(bundle_path)
    generator_map = melody_rnn_sequence_generator.get_generator_map()
    
    # MelodyRNN typically has one config.
    # If there are multiple, you might need to select a specific one.
    config_id = list(generator_map.keys())[0] 
    
    generator = generator_map[config_id](checkpoint=None, bundle=bundle)
    generator.initialize()
    print("Model initialized successfully.")
    return generator

def generate_music(generator, num_steps=128, qpm=120, temperature=1.0, primer_melody=None):
    """Generates a NoteSequence based on user-defined parameters."""
    print(f"\nGenerating music (steps={num_steps}, qpm={qpm}, temp={temperature:.2f})...")
    
    # Create a primer NoteSequence if none is provided
    if primer_melody is None:
        # A simple C major scale primer to give the model a starting point
        primer_sequence = sequences_lib.NoteSequence()
        primer_sequence.tempos.add().qpm = qpm
        primer_sequence.notes.add(
            pitch=60, start_time=0.0, end_time=0.5, velocity=80
        ).is_drum = False
        primer_sequence.notes.add(
            pitch=62, start_time=0.5, end_time=1.0, velocity=80
        ).is_drum = False
        primer_sequence.notes.add(
            pitch=64, start_time=1.0, end_time=1.5, velocity=80
        ).is_drum = False
        primer_sequence.notes.add(
            pitch=65, start_time=1.5, end_time=2.0, velocity=80
        ).is_drum = False
        primer_sequence.total_time = 2.0
    else:
        primer_sequence = primer_melody
        # Ensure primer has correct QPM, if not already set
        if not primer_sequence.tempos:
            primer_sequence.tempos.add().qpm = qpm
        else:
            primer_sequence.tempos[0].qpm = qpm

    # Generation options
    generator_options = melody_rnn_sequence_generator.MelodyRnnSequenceGeneratorOptions(
        input_sequence=primer_sequence,
        total_length_steps=num_steps,
        temperature=temperature,
        beam_size=1, # No beam search for simplicity
        branch_factor=1,
        steps_per_quarter=4 # Generates in 16th notes resolution
    )

    generated_sequence = generator.generate(generator_options)
    print("Music generation complete.")
    return generated_sequence

def export_midi(note_sequence, filename):
    """Exports a NoteSequence to a MIDI file."""
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)
    
    filepath = os.path.join(OUTPUT_DIR, filename)
    midi_io.note_sequence_to_midi_file(note_sequence, filepath)
    print(f"MIDI file exported to: {filepath}")
    return filepath

def play_midi_sequence(note_sequence):
    """Plays a NoteSequence in real-time by converting to MIDI and using pyfluidsynth."""
    if not fluidsynth_available:
        print("Cannot play audio: pyfluidsynth not available or soundfont missing. Please check warnings above.")
        return

    print("\nAttempting real-time audio playback (requires 'fluidsynth' executable and a soundfont)...")
    print(f"Using soundfont: {DEFAULT_SOUNDFONT}")

    # Create a temporary MIDI file
    temp_midi_file = os.path.join(tempfile.gettempdir(), f"temp_ai_melody_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mid")
    midi_io.note_sequence_to_midi_file(note_sequence, temp_midi_file)

    fs = None # Initialize fs outside try block for finally
    try:
        fs = fluidsynth.Synth()
        fs.start()
        sfid = fs.sfload(DEFAULT_SOUNDFONT)
        fs.program_select(0, sfid, 0, 0) # Channel 0, soundfont, bank 0, program 0 (Acoustic Grand Piano)

        print("Playing music...")
        fs.play_midi(temp_midi_file)
        
        # fluidsynth.play_midi is non-blocking, so we need to wait for it to finish.
        total_duration = note_sequence.total_time
        time.sleep(total_duration + 1) # Add a small buffer to ensure all notes play

        print("Playback finished.")
    except Exception as e:
        print(f"Error during audio playback: {e}")
        print("Real-time audio playback failed. Please ensure 'fluidsynth' is installed and in your system's PATH, and the soundfont is accessible.")
        print("You can still play the generated MIDI file using an external player.")
    finally:
        if fs:
            fs.delete() # Clean up fluidsynth synth
        if os.path.exists(temp_midi_file):
            os.remove(temp_midi_file)

def main():
    print("🎶 Welcome to the AI Music Composer! 🎶")
    print("This script uses Magenta's MelodyRNN to generate unique melodies.")
    print("You can influence the composition's 'mood' or 'style' through simple choices.")

    # Load model once at the start
    generator = load_model(MELODY_RNN_BUNDLE_URL, BUNDLE_NAME)

    while True:
        print("\n--- Generate New Music ---")
        print("Choose a generation style/mood (influences tempo and complexity):")
        print("1. 🧘 Calm (slower tempo, more predictable melody)")
        print("2. ⚡ Energetic (faster tempo, dynamic melody)")
        print("3. 🧪 Experimental (moderate tempo, more unpredictable/unique melody)")
        print("4. ⚙️ Custom (define your own parameters)")
        print("5. 🚪 Exit")

        choice = input("Enter your choice (1-5): ")

        if choice == '5':
            print("Exiting composer. Goodbye! 👋")
            break

        qpm_val = 120 # Default Quarters Per Minute (tempo)
        temp_val = 1.0 # Default Temperature (randomness)
        num_steps_val = 128 # Default length in 16th notes (approx. 32 seconds at 120 QPM)

        if choice == '1': # Calm
            qpm_val = 80
            temp_val = 0.7
            num_steps_val = 160 # Slightly longer, slower
            print("Selected: Calm (QPM=80, Temperature=0.7, Length=40s)")
        elif choice == '2': # Energetic
            qpm_val = 160
            temp_val = 1.1
            num_steps_val = 96 # Shorter, faster
            print("Selected: Energetic (QPM=160, Temperature=1.1, Length=14s)")
        elif choice == '3': # Experimental
            qpm_val = 100
            temp_val = 1.3
            num_steps_val = 128
            print("Selected: Experimental (QPM=100, Temperature=1.3, Length=30s)")
        elif choice == '4': # Custom
            try:
                qpm_val = int(input("Enter desired tempo (QPM, e.g., 60-200): "))
                temp_val = float(input("Enter desired temperature (0.1-2.0, lower=more predictable, higher=more experimental): "))
                num_steps_val = int(input("Enter desired length in steps (e.g., 64-256): "))
                if not (60 <= qpm_val <= 200 and 0.1 <= temp_val <= 2.0 and 64 <= num_steps_val <= 512):
                    raise ValueError("Parameters out of suggested range.")
            except ValueError:
                print("Invalid input for custom parameters. Using defaults.")
        else:
            print("Invalid choice. Please try again.")
            continue

        # Generate the music
        generated_sequence = generate_music(generator, num_steps=num_steps_val, qpm=qpm_val, temperature=temp_val)

        # Export to MIDI
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        midi_filename = f"ai_melody_{timestamp}.mid"
        exported_midi_path = export_midi(generated_sequence, midi_filename)

        # Offer playback
        play_choice = input("Do you want to play the generated music now? (y/n): ").lower()
        if play_choice == 'y':
            play_midi_sequence(generated_sequence)
        else:
            print(f"You can play the MIDI file '{exported_midi_path}' using any external MIDI player (e.g., VLC, GarageBand, Windows Media Player).")

        input("\nPress Enter to continue or generate another piece... ")

if __name__ == "__main__":
    main()