import os
import subprocess
import json
import re
import math
import cv2
import whisper
import tiktoken
from moviepy.editor import VideoFileClip
from openai import OpenAI # Use the new OpenAI client

# --- Configuration ---
WHISPER_MODEL_NAME = "base"  # Options: 'tiny', 'base', 'small', 'medium', 'large'
                             # 'base' is a good balance of speed and accuracy for many cases.
MAX_TOKENS_PER_GPT_CHUNK = 12000 # Adjust based on GPT-4 context window (e.g., 8k, 16k, 32k, 128k)
                                # Leave room for prompt and response.
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY") # Ensure this environment variable is set!

if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY environment variable not set. Please set it to your OpenAI API key.")

client = OpenAI(api_key=OPENAI_API_KEY)
tokenizer = tiktoken.encoding_for_model("gpt-4") # Use GPT-4 tokenizer for chunking


# --- Helper Functions ---

def format_timestamp(seconds):
    """Formats seconds into HH:MM:SS."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:02}:{minutes:02}:{secs:02}"

def extract_audio(video_path, audio_output_path="temp_audio.mp3"):
    """Extracts audio from a video file using moviepy."""
    print(f"1. Extracting audio from '{video_path}'...")
    try:
        video = VideoFileClip(video_path)
        audio = video.audio
        audio.write_audiofile(audio_output_path, logger=None) # logger=None suppresses moviepy output
        video.close()
        print(f"   Audio extracted to '{audio_output_path}'.")
        return audio_output_path
    except Exception as e:
        print(f"Error extracting audio: {e}")
        return None

def transcribe_audio(audio_path, model_name=WHISPER_MODEL_NAME):
    """Transcribes audio using the Whisper model."""
    print(f"2. Transcribing audio using Whisper model '{model_name}'...")
    try:
        model = whisper.load_model(model_name)
        # word_timestamps=True is crucial for precise timing information
        result = model.transcribe(audio_path, word_timestamps=True, verbose=False)
        print("   Transcription complete.")
        return result['segments']
    except Exception as e:
        print(f"Error transcribing audio: {e}")
        return None

def chunk_transcript_for_gpt(segments, max_tokens=MAX_TOKENS_PER_GPT_CHUNK):
    """
    Chunks the Whisper transcript segments into smaller pieces suitable for GPT-4's
    context window, while trying to preserve segment integrity.
    Each chunk is formatted with timestamps.
    """
    print(f"3. Chunking transcript for GPT-4 (max tokens per chunk: {max_tokens})...")
    chunks = []
    current_chunk_text = []
    current_chunk_start_time = None
    current_chunk_end_time = None
    current_token_count = 0

    for segment in segments:
        segment_text_with_ts = f"[{format_timestamp(segment['start'])}-{format_timestamp(segment['end'])}] {segment['text'].strip()}\n"
        segment_tokens = len(tokenizer.encode(segment_text_with_ts))

        if current_token_count + segment_tokens > max_tokens and current_chunk_text:
            # If adding this segment exceeds limit, save current chunk and start new one
            chunks.append({
                "text": "".join(current_chunk_text),
                "start_time": current_chunk_start_time,
                "end_time": current_chunk_end_time
            })
            current_chunk_text = []
            current_token_count = 0
            current_chunk_start_time = None
            current_chunk_end_time = None

        if not current_chunk_text:
            current_chunk_start_time = segment['start']

        current_chunk_text.append(segment_text_with_ts)
        current_token_count += segment_tokens
        current_chunk_end_time = segment['end']

    if current_chunk_text:
        chunks.append({
            "text": "".join(current_chunk_text),
            "start_time": current_chunk_start_time,
            "end_time": current_chunk_end_time
        })
    
    print(f"   Generated {len(chunks)} transcript chunks.")
    return chunks

def summarize_with_gpt4(transcript_chunks):
    """
    Summarizes the video content and identifies key highlights using GPT-4.
    If there are multiple chunks, it summarizes each and then summarizes the summaries.
    """
    print("4. Sending transcript to GPT-4 for summarization and key highlight extraction...")
    
    final_summary_parts = []
    key_highlights = []

    if not transcript_chunks:
        return "No transcript available to summarize.", []

    # Process each chunk or the full transcript if it's small
    for i, chunk_data in enumerate(transcript_chunks):
        chunk_text = chunk_data["text"]
        chunk_start_time = chunk_data["start_time"]
        chunk_end_time = chunk_data["end_time"]

        prompt = f"""
        You are an AI assistant specialized in summarizing video content.
        Below is a segment of a video transcript, with each line prefixed by its timestamp range.

        Please perform two tasks:
        1.  Provide a concise summary of this specific transcript segment.
        2.  Identify 1-2 most important key highlights or topics discussed in this segment. For each highlight, provide a brief description and its *approximate* timestamp range (e.g., [HH:MM:SS-HH:MM:SS]) directly from the provided transcript lines. Ensure the timestamps are accurate to the segment.

        --- Transcript Segment ---
        {chunk_text}
        --- End Transcript Segment ---

        Format your response strictly as follows:
        SUMMARY_SEGMENT: [Your concise summary of this segment]
        HIGHLIGHTS_SEGMENT:
        - [HH:MM:SS-HH:MM:SS] Description of highlight 1
        - [HH:MM:SS-HH:MM:SS] Description of highlight 2
        """
        
        print(f"   Processing chunk {i+1}/{len(transcript_chunks)} (approx. {format_timestamp(chunk_start_time)}-{format_timestamp(chunk_end_time)})...")
        try:
            response = client.chat.completions.create(
                model="gpt-4o", # Using gpt-4o for potentially better performance/cost
                messages=[
                    {"role": "system", "content": "You are a helpful assistant."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=1000 # Limit response length
            )
            response_content = response.choices[0].message.content.strip()
            
            # Parse the response
            summary_match = re.search(r"SUMMARY_SEGMENT:\s*(.*)", response_content, re.DOTALL)
            highlights_match = re.search(r"HIGHLIGHTS_SEGMENT:\s*(-.*)", response_content, re.DOTALL)

            if summary_match:
                final_summary_parts.append(summary_match.group(1).strip())
            
            if highlights_match:
                # Extract highlights and ensure timestamps are within the chunk's range
                raw_highlights = highlights_match.group(1).strip().split('\n- ')
                for highlight_line in raw_highlights:
                    highlight_line = highlight_line.strip()
                    if highlight_line.startswith('- '):
                        highlight_line = highlight_line[2:] # Remove leading '- ' if present
                    
                    ts_match = re.match(r"
$$(\d{2}:\d{2}:\d{2})-(\d{2}:\d{2}:\d{2})$$
\s*(.*)", highlight_line)
                    if ts_match:
                        start_ts_str, end_ts_str, description = ts_match.groups()
                        # Convert to seconds for verification
                        start_sec = sum(int(x) * 60 ** i for i, x in enumerate(reversed(start_ts_str.split(':'))))
                        end_sec = sum(int(x) * 60 ** i for i, x in enumerate(reversed(end_ts_str.split(':'))))

                        # Only add if the highlight's timestamp is within the chunk's time frame
                        # This helps prevent GPT-4 from hallucinating timestamps outside the current chunk
                        if chunk_start_time <= start_sec <= chunk_end_time and \
                           chunk_start_time <= end_sec <= chunk_end_time:
                            key_highlights.append({
                                "start": start_sec,
                                "end": end_sec,
                                "description": description.strip()
                            })
                        else:
                            print(f"      [Warning] GPT-4 provided out-of-chunk timestamp: {highlight_line}")
                    else:
                        print(f"      [Warning] Could not parse highlight line: {highlight_line}")

        except Exception as e:
            print(f"   Error summarizing chunk {i+1}: {e}")
            final_summary_parts.append(f"Error processing this segment: {e}")

    # Final summary (if multiple chunks, summarize the summaries)
    if len(final_summary_parts) > 1:
        print("   Combining segment summaries into a final summary...")
        combined_summary_text = "\n".join(final_summary_parts)
        final_summary_prompt = f"""
        Combine the following individual segment summaries into a single, cohesive, and concise overall summary of the video.

        --- Segment Summaries ---
        {combined_summary_text}
        --- End Segment Summaries ---

        Format your response strictly as follows:
        FINAL_SUMMARY: [Your combined overall summary]
        """
        try:
            response = client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": "You are a helpful assistant."},
                    {"role": "user", "content": final_summary_prompt}
                ],
                temperature=0.7,
                max_tokens=1000
            )
            final_summary_content = response.choices[0].message.content.strip()
            summary_match = re.search(r"FINAL_SUMMARY:\s*(.*)", final_summary_content, re.DOTALL)
            overall_summary = summary_match.group(1).strip() if summary_match else "Could not generate a combined final summary."
        except Exception as e:
            print(f"   Error combining summaries: {e}")
            overall_summary = "Could not generate a combined final summary due to an error."
    else:
        overall_summary = final_summary_parts[0] if final_summary_parts else "No summary generated."
    
    print("   GPT-4 processing complete.")
    return overall_summary, key_highlights

def extract_frame_at_timestamp(video_path, timestamp_seconds, output_dir="key_frames"):
    """
    Extracts a single frame from the video at a specific timestamp.
    """
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Error: Could not open video file {video_path}")
        return None

    # Set video position to the timestamp
    cap.set(cv2.CAP_PROP_POS_MSEC, timestamp_seconds * 1000)
    
    ret, frame = cap.read()
    if ret:
        frame_filename = os.path.join(output_dir, f"frame_{format_timestamp(timestamp_seconds).replace(':', '-')}.jpg")
        cv2.imwrite(frame_filename, frame)
        cap.release()
        return frame_filename
    else:
        print(f"Warning: Could not read frame at {format_timestamp(timestamp_seconds)} from {video_path}")
        cap.release()
        return None

def main(video_path):
    """Main function to orchestrate the video summarization process."""
    if not os.path.exists(video_path):
        print(f"Error: Video file not found at '{video_path}'")
        return

    # Create output directory for key frames
    output_key_frames_dir = "video_summary_key_frames"
    if not os.path.exists(output_key_frames_dir):
        os.makedirs(output_key_frames_dir)

    # Step 1: Extract Audio
    audio_path = extract_audio(video_path)
    if not audio_path:
        return

    # Step 2: Transcribe Audio
    segments = transcribe_audio(audio_path)
    if not segments:
        os.remove(audio_path)
        return

    # Step 3: Chunk Transcript for GPT-4
    transcript_chunks = chunk_transcript_for_gpt(segments)

    # Step 4: Summarize with GPT-4 and get key highlights
    overall_summary, key_highlights = summarize_with_gpt4(transcript_chunks)

    print("\n--- Final Video Summary Report ---")
    print("----------------------------------\n")
    print("Overall Summary:")
    print(overall_summary)
    print("\nKey Highlights:")
    
    if key_highlights:
        # Sort highlights by start time for chronological order
        key_highlights_sorted = sorted(key_highlights, key=lambda x: x['start'])
        for i, highlight in enumerate(key_highlights_sorted):
            start_ts = format_timestamp(highlight['start'])
            end_ts = format_timestamp(highlight['end'])
            print(f"- [{start_ts}-{end_ts}] {highlight['description']}")
            
            # Extract frame for this highlight
            mid_point_seconds = (highlight['start'] + highlight['end']) / 2
            frame_file = extract_frame_at_timestamp(video_path, mid_point_seconds, output_key_frames_dir)
            if frame_file:
                print(f"  (Visual: {frame_file})")
    else:
        print("No specific key highlights identified.")

    # Clean up temporary audio file
    if os.path.exists(audio_path):
        os.remove(audio_path)
        print(f"\nCleaned up temporary audio file: '{audio_path}'")

    print("\n----------------------------------")
    print("Video summarization complete! Check the 'video_summary_key_frames' directory for visual highlights.")


if __name__ == "__main__":
    # Example Usage: Replace 'your_video.mp4' with the path to your video file.
    # Make sure your video file is in the same directory as the script, or provide a full path.
    # For testing, you can use a short video (e.g., a YouTube video downloaded as MP4).
    
    # IMPORTANT: Set your OpenAI API key as an environment variable:
    # export OPENAI_API_KEY="sk-YOUR_OPENAI_API_KEY_HERE"
    # Or replace `os.environ.get("OPENAI_API_KEY")` with your key string directly (not recommended for production).
    
    video_file = "your_video.mp4" # <--- !!! CHANGE THIS TO YOUR VIDEO FILE !!!
    
    if video_file == "your_video.mp4":
        print("Please change 'your_video.mp4' to the actual path of your video file in the script.")
        print("Example: main('path/to/my_presentation.mp4')")
    else:
        main(video_file)