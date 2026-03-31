import requests
from bs4 import BeautifulSoup
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
import pandas as pd
from datetime import datetime

# --- Configuration ---
# Note: News sites change their HTML structure often. 
# These selectors are examples for common structures.
SOURCES = {
    "BBC News": "https://www.bbc.com/news",
    "Reuters": "https://www.reuters.com"
}

analyzer = SentimentIntensityAnalyzer()

def get_headlines():
    all_headlines = []
    
    for site, url in SOURCES.items():
        print(f"🌐 Scraping {site}...")
        try:
            response = requests.get(url, timeout=10)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Generic headline search (h3 is common for news titles)
            headlines = soup.find_all(['h3', 'h2'])
            
            for h in headlines:
                text = h.get_text().strip()
                if len(text) > 20: # Filter out short menu items
                    all_headlines.append({"Source": site, "Headline": text})
        except Exception as e:
            print(f"⚠️ Could not scrape {site}: {e}")
            
    return all_headlines

def analyze_sentiment(data):
    print("🧠 Analyzing sentiment...")
    for item in data:
        score = analyzer.polarity_scores(item["Headline"])
        compound = score['compound']
        item["Score"] = compound
        
        if compound >= 0.05:
            item["Sentiment"] = "Positive"
            item["Color"] = "#d4edda" # Light Green
        elif compound <= -0.05:
            item["Sentiment"] = "Negative"
            item["Color"] = "#f8d7da" # Light Red
        else:
            item["Sentiment"] = "Neutral"
            item["Color"] = "#ffffff" # White
            
    return data

def create_dashboard(data):
    df = pd.DataFrame(data)
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    
    # Generate HTML with inline CSS for styling
    html_content = f"""
    <html>
    <head>
        <title>Daily News Sentiment Dashboard</title>
        <style>
            body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; margin: 40px; background-color: #f4f7f6; }}
            h1 {{ color: #005f73; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
            th, td {{ padding: 12px; border: 1px solid #ddd; text-align: left; }}
            th {{ background-color: #005f73; color: white; }}
            .timestamp {{ color: #666; font-style: italic; }}
        </style>
    </head>
    <body>
        <h1>📰 Daily News Sentiment Dashboard</h1>
        <p class="timestamp">Generated on: {date_str}</p>
        <table>
            <tr>
                <th>Source</th>
                <th>Headline</th>
                <th>Sentiment</th>
                <th>Score</th>
            </tr>
    """
    
    for _, row in df.iterrows():
        html_content += f"""
            <tr style="background-color: {row['Color']};">
                <td>{row['Source']}</td>
                <td>{row['Headline']}</td>
                <td>{row['Sentiment']}</td>
                <td>{row['Score']:.2f}</td>
            </tr>
        """
        
    html_content += """
        </table>
    </body>
    </html>
    """
    
    with open("news_dashboard.html", "w", encoding="utf-8") as f:
        f.write(html_content)
    print("✅ Dashboard generated: news_dashboard.html")

if __name__ == "__main__":
    headlines = get_headlines()
    if headlines:
        analyzed_data = analyze_sentiment(headlines)
        create_dashboard(analyzed_data)
    else:
        print("❌ No headlines found.")