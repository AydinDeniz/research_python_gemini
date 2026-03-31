# database.py
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime, timedelta

# SQLite database file will be created in the same directory
DATABASE_URL = "sqlite:///./stock_data.db"
Base = declarative_base()

# Define the StockPrice model
class StockPrice(Base):
    __tablename__ = "stock_prices"
    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String, index=True)
    price = Column(Float)
    timestamp = Column(DateTime, default=datetime.utcnow) # Store UTC time

    def __repr__(self):
        return f"<StockPrice(symbol='{self.symbol}', price={self.price}, timestamp='{self.timestamp}')>"

# Create engine and session maker
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    """Initializes the database by creating tables."""
    Base.metadata.create_all(bind=engine)
    print("Database tables ensured to exist.")

def save_stock_price(symbol: str, price: float):
    """Saves a new stock price entry to the database."""
    db = SessionLocal()
    try:
        new_price = StockPrice(symbol=symbol, price=price)
        db.add(new_price)
        db.commit()
        db.refresh(new_price) # Refresh to get auto-generated ID and timestamp
        return new_price
    except Exception as e:
        db.rollback()
        print(f"Error saving stock price for {symbol}: {e}")
        return None
    finally:
        db.close()

def get_recent_prices(symbol: str, limit: int = 10):
    """Retrieves the most recent stock prices for a given symbol."""
    db = SessionLocal()
    try:
        return db.query(StockPrice).filter(StockPrice.symbol == symbol).order_by(StockPrice.timestamp.desc()).limit(limit).all()
    finally:
        db.close()

def delete_old_prices(days_old: int):
    """Deletes stock prices older than a specified number of days."""
    db = SessionLocal()
    try:
        cutoff_date = datetime.utcnow() - timedelta(days=days_old)
        deleted_count = db.query(StockPrice).filter(StockPrice.timestamp < cutoff_date).delete()
        db.commit()
        return deleted_count
    except Exception as e:
        db.rollback()
        print(f"Error deleting old prices: {e}")
        return 0
    finally:
        db.close()
# tasks.py
import time
import random
import requests # Used for mocking API errors, not actual requests
from datetime import datetime, timedelta

from celery_app import celery_app
from database import init_db, save_stock_price, delete_old_prices, get_recent_prices

# Initialize the database when the tasks module is loaded
init_db()

# --- Mock Stock API Function ---
# In a real application, you would integrate with a financial API (e.g., Alpha Vantage, Finnhub).
def fetch_mock_stock_price(symbol):
    """
    Mocks fetching a real-time stock price for demonstration purposes.
    Simulates network latency and occasional API errors.
    """
    print(f"  [Mock API] Fetching mock price for {symbol}...")
    time.sleep(random.uniform(0.5, 2.0)) # Simulate network latency
    
    # Simulate price fluctuation around a base price
    base_price = {
        'AAPL': 170.0,
        'MSFT': 380.0,
        'GOOGL': 150.0,
        'IBM': 180.0,
        'AMZN': 130.0,
    }.get(symbol, 100.0) # Default for unknown symbols
    
    fluctuation = random.uniform(-5.0, 5.0)
    price = round(base_price + fluctuation, 2)
    
    # Simulate an occasional API error (e.g., 10% chance)
    if random.random() < 0.1:
        raise requests.exceptions.RequestException(f"Mock API error: Failed to retrieve data for {symbol}")
        
    print(f"  [Mock API] Fetched {symbol}: ${price}")
    return price

# --- Celery Tasks ---

@celery_app.task(bind=True, max_retries=5, default_retry_delay=10)
def fetch_and_process_stock_data(self, *symbols):
    """
    Celery task to fetch stock prices for given symbols, simulate processing,
    and store the results in the database.
    
    Includes a retry mechanism for transient API errors.
    """
    print(f"🚀 [Task: {self.request.id}] Starting fetch and process for symbols: {symbols}")
    
    processed_results = []
    for symbol in symbols:
        try:
            # 1. Fetch real-time stock price (mocked)
            price = fetch_mock_stock_price(symbol)
            
            # 2. Simulate data processing
            # For example, calculate a moving average, apply a trading strategy, etc.
            processed_value = price * random.uniform(0.98, 1.02) # Apply a small random factor
            print(f"  [Task] Processed {symbol}: Original=${price}, Processed=${processed_value:.2f}")
            
            # 3. Store results in the database
            saved_entry = save_stock_price(symbol, processed_value)
            if saved_entry:
                processed_results.append(f"{symbol}: ${saved_entry.price:.2f} (ID: {saved_entry.id})")
            else:
                processed_results.append(f"{symbol}: Failed to save price")

        except requests.exceptions.RequestException as e:
            print(f"  [Task] Error fetching/processing {symbol}: {e}")
            try:
                # Retry the task if an API error occurs
                # The task will be retried after `default_retry_delay` (10 seconds)
                # up to `max_retries` (5 times).
                raise self.retry(exc=e, countdown=self.request.retries * 5 + 10) # Exponential backoff for retries
            except self.MaxRetriesExceededError:
                print(f"  [Task] Max retries exceeded for {symbol}. Giving up on this symbol.")
                processed_results.append(f"{symbol}: Failed after retries due to API error.")
        except Exception as e:
            # Catch any other unexpected errors
            print(f"  [Task] An unexpected error occurred for {symbol}: {e}")
            processed_results.append(f"{symbol}: Unexpected error.")
            
    print(f"✅ [Task: {self.request.id}] Finished fetching and processing. Results: {'; '.join(processed_results)}")
    return processed_results

@celery_app.task
def cleanup_old_data():
    """
    Celery task to clean up stock prices older than a certain period from the database.
    This task runs daily via Celery Beat.
    """
    print("🧹 [Task] Starting cleanup of old data...")
    days_to_keep = 7 # Keep data for 7 days
    deleted_count = delete_old_prices(days_to_keep)
    print(f"🗑️ [Task] Cleaned up {deleted_count} old stock price entries (older than {days_to_keep} days).")
    return f"Cleaned up {deleted_count} entries."

@celery_app.task
def get_stock_history(symbol: str, limit: int = 10):
    """
    Celery task to retrieve recent stock prices for a symbol from the database.
    This can be triggered manually or by another task.
    """
    print(f"📊 [Task] Fetching history for {symbol} (limit: {limit})...")
    prices = get_recent_prices(symbol, limit)
    # Convert SQLAlchemy objects to serializable dictionaries
    result = [{
        'id': p.id,
        'symbol': p.symbol,
        'price': p.price,
        'timestamp': p.timestamp.isoformat() # Convert datetime to string
    } for p in prices]
    print(f"📈 [Task] History for {symbol} fetched: {len(result)} entries.")
    return result
# main_scheduler.py
import time
from celery.result import AsyncResult
from tasks import fetch_and_process_stock_data, get_stock_history
from database import init_db # Import for direct database initialization

def main():
    print("--- Celery Distributed Task Scheduler Demo ---")
    
    # Ensure the database tables are created before any tasks run or we query it.
    init_db()
    print("Database initialized.")

    # --- Manually trigger a task ---
    print("\n--- Manually triggering a stock data fetch task (for IBM, AMZN) ---")
    # Using .delay() sends the task to the Celery broker asynchronously.
    # It returns an AsyncResult object immediately.
    manual_task_result = fetch_and_process_stock_data.delay('IBM', 'AMZN')
    print(f"Task ID for manual trigger: {manual_task_result.id}")

    print("Waiting for manual task to complete (this might take a few seconds)...")
    try:
        # .get() blocks until the task is complete and retrieves its result.
        # We add a timeout to prevent indefinite waiting.
        result = manual_task_result.get(timeout=30) 
        print(f"Manual task completed. Result: {result}")
    except TimeoutError:
        print(f"Manual task with ID {manual_task_result.id} timed out.")
    except Exception as e:
        print(f"Manual task failed: {e}")

    # --- Check results of a specific stock from the database using another task ---
    print("\n--- Requesting recent prices for AAPL (from scheduled tasks) ---")
    # This task will retrieve results saved by the recurring scheduled task.
    aapl_history_task = get_stock_history.delay('AAPL', limit=5)
    print(f"Task ID for AAPL history request: {aapl_history_task.id}")
    try:
        aapl_data = aapl_history_task.get(timeout=10)
        if aapl_data:
            print("Recent AAPL prices:")
            for entry in aapl_data:
                print(f"  - {entry['timestamp']}: ${entry['price']:.2f}")
        else:
            print("No recent AAPL data found yet. Wait for scheduled tasks to run for a minute or two.")
    except TimeoutError:
        print(f"AAPL history task with ID {aapl_history_task.id} timed out.")
    except Exception as e:
        print(f"Failed to get AAPL history: {e}")

    print("\n--- Scheduled tasks are running in the background via Celery Beat ---")
    print("  - 'fetch_and_process_stock_data' runs every minute for AAPL, MSFT, GOOGL.")
    print("  - 'cleanup_old_data' runs daily at midnight UTC.")
    print("\nTo see the system in full action, keep the Celery worker and Celery Beat running in separate terminals.")
    print("You can inspect the 'stock_data.db' file (e.g., using `sqlitebrowser`) to see stored data.")
    print("\nTo stop all components, press Ctrl+C in all terminal windows.")

if __name__ == "__main__":
    main()