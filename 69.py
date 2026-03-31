import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import psycopg2
from tenacity import retry, stop_after_attempt, wait_exponential
import time

class SiemensWebCrawler:
    def __init__(self, db_config, delay=1.0):
        self.db_config = db_config
        self.delay = delay  # Politeness delay in seconds
        self.visited = set()

    def get_conn(self):
        return psycopg2.connect(**self.db_config)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def fetch_page(self, url):
        """Fetch page content with automatic retries and exponential backoff."""
        headers = {'User-Agent': 'Siemens-Internal-Crawler/1.0'}
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        return response

    def save_to_db(self, data):
        """Insert metadata into PostgreSQL."""
        query = """
        INSERT INTO crawled_pages (url, domain, title, description, depth)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (url) DO NOTHING;
        """
        conn = self.get_conn()
        with conn.cursor() as cur:
            cur.execute(query, (data['url'], data['domain'], data['title'], data['desc'], data['depth']))
        conn.commit()
        conn.close()

    def crawl(self, url, max_depth, current_depth=0):
        if current_depth > max_depth or url in self.visited:
            return
        
        print(f"🔍 Depth {current_depth}: Crawling {url}")
        self.visited.add(url)
        
        try:
            # 1. Respect Rate Limiting
            time.sleep(self.delay)
            
            # 2. Fetch and Parse
            res = self.fetch_page(url)
            soup = BeautifulSoup(res.text, 'html.parser')
            
            # 3. Extract Metadata
            title = soup.title.string if soup.title else "No Title"
            desc_tag = soup.find("meta", attrs={"name": "description"})
            desc = desc_tag["content"] if desc_tag else "No Description"
            domain = urlparse(url).netloc
            
            # 4. Save Results
            self.save_to_db({
                'url': url, 'domain': domain, 
                'title': title, 'desc': desc, 
                'depth': current_depth
            })

            # 5. Extract Hyperlinks and Recurse
            for link in soup.find_all('a', href=True):
                full_url = urljoin(url, link['href'])
                # Only crawl the same domain to prevent "wandering" off-site
                if urlparse(full_url).netloc == domain:
                    self.crawl(full_url, max_depth, current_depth + 1)

        except Exception as e:
            print(f"❌ Failed to crawl {url}: {e}")

# --- Configuration & Execution ---
DB_SETTINGS = {
    "dbname": "crawler_db",
    "user": "postgres",
    "password": "your_password",
    "host": "localhost"
}

if __name__ == "__main__":
    spider = SiemensWebCrawler(DB_SETTINGS, delay=1.5)
    # Start crawling the Siemens Press page as an example
    spider.crawl("https://press.siemens.com/global/en", max_depth=2)