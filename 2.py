import requests
from bs4 import BeautifulSoup
import threading
import queue
import time
import urllib.robotparser
from urllib.parse import urlparse, urljoin
import json
import os

# --- Configuration ---
BASE_URL = "http://quotes.toscrape.com"
START_URLS = [f"{BASE_URL}/page/{i}/" for i in range(1, 6)] # Scrape first 5 pages
NUM_WORKERS = 3  # Number of concurrent scraping threads
THROTTLE_DELAY = 1  # Seconds to wait between requests per worker
OUTPUT_FILE = "scraped_quotes.json"
USER_AGENT = "SiemensGPTScraper/1.0 (https://www.siemens.com/)" # Be a good citizen, identify your bot

# --- Global Queues and Locks ---
url_queue = queue.Queue()
data_queue = queue.Queue()
robots_parsers = {} # Stores RobotFileParser instances per domain
robots_lock = threading.Lock() # Lock for accessing robots_parsers dictionary

# --- Robot.txt Manager ---
class RobotParserManager:
    """Manages robot.txt parsing for different domains."""
    def __init__(self, user_agent):
        self.user_agent = user_agent
        self.parsers = {}
        self.lock = threading.Lock()

    def _get_parser(self, domain_url):
        """Fetches and returns a RobotFileParser for a given domain."""
        parsed_url = urlparse(domain_url)
        base_domain = f"{parsed_url.scheme}://{parsed_url.netloc}"
        robots_txt_url = urljoin(base_domain, '/robots.txt')

        with self.lock:
            if base_domain not in self.parsers:
                print(f"Fetching robots.txt for {base_domain}...")
                rp = urllib.robotparser.RobotFileParser()
                rp.set_url(robots_txt_url)
                try:
                    rp.read()
                    self.parsers[base_domain] = rp
                except Exception as e:
                    print(f"Error reading robots.txt for {base_domain}: {e}. Assuming full access.")
                    # If robots.txt cannot be read, create a parser that allows everything
                    # This might not be ideal in a real-world scenario, but handles errors gracefully.
                    rp.set_url(robots_txt_url)
                    self.parsers[base_domain] = rp
            return self.parsers[base_domain]

    def can_fetch(self, url):
        """Checks if the user_agent is allowed to fetch the given URL."""
        parsed_url = urlparse(url)
        base_domain = f"{parsed_url.scheme}://{parsed_url.netloc}"
        parser = self._get_parser(base_domain)
        return parser.can_fetch(self.user_agent, url)

# --- Scraper Function ---
def scrape_url(url, robot_manager):
    """
    Fetches and parses a single URL, extracting quote and author.
    Respects robots.txt and includes throttling.
    """
    if not robot_manager.can_fetch(url):
        print(f"Skipping {url}: Disallowed by robots.txt")
        return None

    print(f"Scraping: {url}")
    try:
        headers = {'User-Agent': USER_AGENT}
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()  # Raise an exception for HTTP errors (4xx or 5xx)
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        quotes_data = []
        for quote_div in soup.find_all('div', class_='quote'):
            text = quote_div.find('span', class_='text').get_text(strip=True)
            author = quote_div.find('small', class_='author').get_text(strip=True)
            quotes_data.append({
                'quote': text,
                'author': author,
                'source_url': url
            })
        
        # Simulate throttling
        time.sleep(THROTTLE_DELAY)
        
        return quotes_data

    except requests.exceptions.RequestException as e:
        print(f"Error fetching {url}: {e}")
        return None
    except Exception as e:
        print(f"Error parsing {url}: {e}")
        return None

# --- Worker Thread Function ---
def worker(worker_id, robot_manager):
    """Worker thread that fetches URLs from the queue and puts scraped data into another queue."""
    print(f"Worker {worker_id} started.")
    while True:
        url = url_queue.get()
        if url is None: # Sentinel value to signal termination
            print(f"Worker {worker_id} received stop signal. Exiting.")
            url_queue.task_done()
            break

        scraped_items = scrape_url(url, robot_manager)
        if scraped_items:
            for item in scraped_items:
                data_queue.put(item)
        
        url_queue.task_done()

# --- Data Saver Thread Function ---
def data_saver(output_filename):
    """Data saver thread that collects scraped data and writes it to a JSON file."""
    print("Data saver started.")
    all_scraped_data = []
    while True:
        data_item = data_queue.get()
        if data_item is None: # Sentinel value to signal termination
            print("Data saver received stop signal. Writing data to file and exiting.")
            data_queue.task_done()
            break
        all_scraped_data.append(data_item)
        data_queue.task_done()
    
    # Write all collected data to JSON once
    try:
        with open(output_filename, 'w', encoding='utf-8') as f:
            json.dump(all_scraped_data, f, ensure_ascii=False, indent=4)
        print(f"Scraped data saved to {output_filename}")
    except Exception as e:
        print(f"Error saving data to {output_filename}: {e}")

# --- Main Execution ---
if __name__ == "__main__":
    print("Starting distributed web scraper...")

    robot_manager = RobotParserManager(USER_AGENT)

    # Start worker threads
    workers = []
    for i in range(NUM_WORKERS):
        t = threading.Thread(target=worker, args=(i, robot_manager))
        t.daemon = True # Allows main program to exit even if threads are still running
        t.start()
        workers.append(t)

    # Start data saver thread
    saver_thread = threading.Thread(target=data_saver, args=(OUTPUT_FILE,))
    saver_thread.daemon = True
    saver_thread.start()

    # Add initial URLs to the queue
    for url in START_URLS:
        url_queue.put(url)

    # Wait for all URLs in the queue to be processed
    print("\nAll URLs added to queue. Waiting for workers to finish...")
    url_queue.join()
    print("All URLs processed by workers.")

    # Send stop signals to worker threads
    for _ in range(NUM_WORKERS):
        url_queue.put(None)
    
    # Wait for worker threads to truly finish (if not daemon, this would be `t.join()`)
    # Since they are daemon, they will exit when main thread exits, but `url_queue.join()`
    # ensures all tasks are done.

    # Send stop signal to data saver thread
    data_queue.put(None)
    saver_thread.join() # Wait for the saver thread to finish writing data

    print("\nScraping process completed.")
    print(f"Total quotes scraped: {len(json.load(open(OUTPUT_FILE, 'r', encoding='utf-8')))} (if file exists and is readable)")