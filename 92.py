import streamlit as st
import tweepy
import pandas as pd
import re
import nltk
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer
from gensim import corpora
from gensim.models.ldamodel import LdaModel
import pyLDAvis
import pyLDAvis.gensim_models

# Download NLTK resources
nltk.download('stopwords')
nltk.download('wordnet')

# --- 1. Twitter API Setup ---
# Replace with your own X (Twitter) Developer Credentials
BEARER_TOKEN = "YOUR_BEARER_TOKEN_HERE"

def fetch_tweets(query, count=100):
    client = tweepy.Client(bearer_token=BEARER_TOKEN)
    tweets = client.search_recent_tweets(query=query, max_results=count, tweet_fields=['text'])
    if not tweets.data:
        return []
    return [tweet.text for tweet in tweets.data]

# --- 2. Preprocessing ---
def clean_text(text):
    # Remove URLs, Mentions, and Hashtags for the model (keep hashtags for analysis later)
    text = re.sub(r'http\S+|www\S+|https\S+', '', text, flags=re.MULTILINE)
    text = re.sub(r'\@\w+|\#','', text)
    text = re.sub(r'[^a-zA-Z\s]', '', text)
    text = text.lower()
    
    # Tokenize and remove stopwords
    stop_words = set(stopwords.words('english'))
    lemmatizer = WordNetLemmatizer()
    tokens = [lemmatizer.lemmatize(w) for w in text.split() if w not in stop_words and len(w) > 3]
    return tokens

# --- 3. Streamlit Dashboard ---
st.set_page_config(page_title="Twitter Topic Modeler", layout="wide")
st.title("🐦 Twitter Topic Modeling Dashboard")
st.sidebar.header("Configuration")

query = st.sidebar.text_input("Search Query", "Artificial Intelligence")
num_tweets = st.sidebar.slider("Number of Tweets", 10, 100, 50)
num_topics = st.sidebar.slider("Number of Topics", 2, 10, 5)

if st.sidebar.button("Run Analysis"):
    with st.spinner("Fetching and processing tweets..."):
        # Fetch Data
        raw_tweets = fetch_tweets(query, num_tweets)
        
        if not raw_tweets:
            st.error("No tweets found for this query. Please try another.")
        else:
            # Process Data
            processed_docs = [clean_text(t) for t in raw_tweets]
            
            # Create Dictionary and Corpus
            dictionary = corpora.Dictionary(processed_docs)
            corpus = [dictionary.doc2bow(doc) for doc in processed_docs]
            
            # Train LDA Model
            lda_model = LdaModel(
                corpus=corpus, 
                id2word=dictionary, 
                num_topics=num_topics, 
                random_state=42,
                passes=10
            )
            
            # Display Top Topics
            st.subheader(f"Top {num_topics} Topics for '{query}'")
            cols = st.columns(num_topics)
            for idx, topic in lda_model.print_topics(-1):
                with cols[idx]:
                    st.markdown(f"**Topic {idx+1}**")
                    st.text(topic)

            # Interactive Visualization
            st.subheader("Intertopic Distance Map")
            vis_data = pyLDAvis.gensim_models.prepare(lda_model, corpus, dictionary)
            html_string = pyLDAvis.prepared_data_to_html(vis_data)
            st.components.v1.html(html_string, width=1300, height=800, scrolling=True)

else:
    st.info("Enter a search term in the sidebar and click 'Run Analysis' to begin.")