import os
import json
import spacy
import openai
from collections import Counter
import re
import sys

# --- Configuration ---
# IMPORTANT: Set your OpenAI API key as an environment variable named OPENAI_API_KEY.
# Example (Linux/macOS): export OPENAI_API_KEY="sk-YOUR_ACTUAL_OPENAI_API_KEY"
# Example (Windows CMD): set OPENAI_API_KEY="sk-YOUR_ACTUAL_OPENAI_API_KEY"
# Example (Windows PowerShell): $env:OPENAI_API_KEY="sk-YOUR_ACTUAL_OPENAI_API_KEY"
# Replace "sk-YOUR_ACTUAL_OPENAI_API_KEY" with your key from platform.openai.com.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

if not OPENAI_API_KEY:
    print("Warning: OPENAI_API_KEY environment variable not set. Abstractive summarization will not work.")
    print("Please set it before running the script, or only use extractive summarization.")
    # You could uncomment the line below and replace with your key for testing, but it's not recommended for production.
    # OPENAI_API_KEY = "sk-YOUR_ACTUAL_OPENAI_API_KEY_HERE"

# Load spaCy English model
try:
    nlp = spacy.load("en_core_web_sm")
except OSError:
    print("Downloading spaCy model 'en_core_web_sm' (this may take a moment)...")
    os.system("python -m spacy download en_core_web_sm")
    nlp = spacy.load("en_core_web_sm")

# --- Helper Functions ---

def clean_text(text):
    """Basic text cleaning: remove extra whitespace and newlines."""
    # Replace multiple newlines with a single space, then multiple spaces with one.
    text = re.sub(r'\n\s*\n', '\n', text) # Consolidate empty lines
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def load_document(source):
    """Loads text from a file or directly uses the provided string."""
    if os.path.exists(source):
        print(f"Loading text from file: {source}")
        try:
            with open(source, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            print(f"Error reading file {source}: {e}")
            return None
    else:
        print("Using provided text as input.")
        return source

# --- Summarization Methods ---

def abstractive_summarize(text, api_key, model="gpt-3.5-turbo", max_tokens=150, temperature=0.7):
    """
    Generates an abstractive summary using OpenAI's GPT-3.5 API.
    """
    if not api_key:
        return "OpenAI API key not provided. Cannot perform abstractive summarization."

    openai.api_key = api_key
    
    # GPT-3.5-turbo has a context window of 4096 tokens.
    # For very long documents, you might need to implement chunking and recursive summarization.
    # For this example, we'll provide a warning and truncate if it's excessively long.
    if len(text.split()) > 3000: # Rough word count approximation
        print("Warning: Input text is very long. It might exceed GPT-3.5's context window.")
        print("Truncating text to approximately 3000 words for API call. For better results with very long docs, consider chunking.")
        text = ' '.join(text.split()[:3000]) # Truncate to avoid immediate errors

    try:
        messages = [
            {"role": "system", "content": "You are a helpful assistant that summarizes text concisely."},
            {"role": "user", "content": f"Please summarize the following document:\n\n{text}"}
        ]
        
        response = openai.ChatCompletion.create(
            model=model,
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        summary = response.choices[0].message['content'].strip()
        return summary
    except openai.error.OpenAIError as e:
        return f"Error from OpenAI API: {e}"
    except Exception as e:
        return f"An unexpected error occurred during abstractive summarization: {e}"

def extractive_summarize(text, num_sentences=5):
    """
    Generates an extractive summary by selecting the most important sentences.
    This method uses a simple word frequency-based scoring.
    """
    doc = nlp(clean_text(text))
    
    # 1. Identify important keywords by frequency, excluding stopwords and punctuation.
    keywords = [token.text.lower() for token in doc if not token.is_stop and not token.is_punct and token.is_alpha]
    word_frequencies = Counter(keywords)
    
    # Normalize word frequencies to prevent bias towards very common words
    max_frequency = max(word_frequencies.values()) if word_frequencies else 1
    for word in word_frequencies:
        word_frequencies[word] = word_frequencies[word] / max_frequency

    # 2. Score each sentence based on the sum of its normalized keyword frequencies.
    sentence_scores = {}
    for i, sent in enumerate(doc.sents):
        # Only score sentences that are not too short (e.g., single words)
        if len(sent.text.strip()) < 10: 
            continue

        for word in sent:
            word_lower = word.text.lower()
            if word_lower in word_frequencies:
                if sent not in sentence_scores:
                    sentence_scores[sent] = 0
                sentence_scores[sent] += word_frequencies[word_lower]
        
        # Give a slight boost to the first and last sentences, as they often contain key information.
        if i == 0 or i == len(list(doc.sents)) - 1:
            if sent in sentence_scores:
                sentence_scores[sent] *= 1.1 # 10% boost
            else:
                # If a key sentence had no keywords, give it a minimal score to be considered
                sentence_scores[sent] = 0.1 

    # 3. Sort sentences by score in descending order.
    ranked_sentences = sorted(sentence_scores.items(), key=lambda x: x[1], reverse=True)

    # 4. Select the top N sentences, maintaining their original order in the document.
    selected_sentences_with_original_index = []
    original_sentence_order = {sent: i for i, sent in enumerate(doc.sents)}

    for sent, score in ranked_sentences:
        if len(selected_sentences_with_original_index) < num_sentences:
            selected_sentences_with_original_index.append((sent, original_sentence_order[sent]))
        else:
            break # We have enough sentences

    # Sort the selected sentences by their original appearance in the document.
    selected_sentences_with_original_index.sort(key=lambda x: x[1])

    summary = " ".join([sent.text for sent, _ in selected_sentences_with_original_index])
    return summary

# --- Main Application Logic ---

def main():
    print("🌟 Welcome to the Document Summarizer! 🌟")
    print("-----------------------------------------")

    # Get input text
    source_input = input("Please enter your text directly, or provide a file path (e.g., 'my_document.txt'):\n> ").strip()
    document_text = load_document(source_input)
    
    if not document_text:
        print("❌ No text provided or file not found. Exiting.")
        return

    # Choose summarization type
    while True:
        summary_type = input("\nChoose summarization type (abstractive/extractive): ").lower().strip()
        if summary_type in ['abstractive', 'extractive']:
            break
        else:
            print("Invalid choice. Please enter 'abstractive' or 'extractive'.")

    summary_length = None
    if summary_type == 'extractive':
        while True:
            try:
                length_input = input("Enter desired number of sentences for extractive summary (e.g., 5): ")
                summary_length = int(length_input)
                if summary_length > 0:
                    break
                else:
                    print("Please enter a positive number.")
            except ValueError:
                print("Invalid input. Please enter a number.")
    elif summary_type == 'abstractive':
        if not OPENAI_API_KEY:
            print("\nAbstractive summarization requires an OpenAI API key, which is not set.")
            print("Please set the OPENAI_API_KEY environment variable and restart, or choose 'extractive'.")
            return

        while True:
            try:
                length_input = input("Enter desired maximum tokens for abstractive summary (e.g., 150): ")
                summary_length = int(length_input)
                if summary_length > 0:
                    break
                else:
                    print("Please enter a positive number.")
            except ValueError:
                print("Invalid input. Please enter a number.")


    print(f"\n🚀 Generating {summary_type} summary... This might take a moment.")
    if summary_type == 'abstractive':
        print("(Using OpenAI's GPT-3.5 API)")

    summary = ""
    if summary_type == 'abstractive':
        summary = abstractive_summarize(document_text, OPENAI_API_KEY, max_tokens=summary_length)
    elif summary_type == 'extractive':
        summary = extractive_summarize(document_text, num_sentences=summary_length)

    print("\n--- ✨ Generated Summary ✨ ---")
    print(summary)
    print("-------------------------------")

if __name__ == "__main__":
    main()