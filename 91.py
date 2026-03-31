import ccxt
import pandas as pd
import time
import logging
from datetime import datetime

# 1. Setup Logging
logging.basicConfig(
    filename='trading_bot.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

class CryptoBot:
    def __init__(self, symbol, short_window=20, long_window=50):
        self.symbol = symbol
        self.short_window = short_window
        self.long_window = long_window
        
        # Initialize Exchange (Using Binance Testnet for safety)
        self.exchange = ccxt.binance({
            'apiKey': 'YOUR_API_KEY',
            'secret': 'YOUR_SECRET_KEY',
            'enableRateLimit': True,
            'options': {'defaultType': 'spot'}
        })
        # self.exchange.set_sandbox_mode(True) # Uncomment for Testnet

    def fetch_data(self):
        """Fetches historical OHLCV data and calculates SMAs."""
        bars = self.exchange.fetch_ohlcv(self.symbol, timeframe='1h', limit=100)
        df = pd.DataFrame(bars, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        
        # Calculate Moving Averages
        df['short_sma'] = df['close'].rolling(window=self.short_window).mean()
        df['long_sma'] = df['close'].rolling(window=self.long_window).mean()
        return df

    def execute_trade(self, side, amount):
        """Executes a market order and logs the transaction."""
        try:
            # In a real scenario, use: self.exchange.create_market_order(self.symbol, side, amount)
            print(f"SIMULATED {side.upper()} ORDER: {amount} {self.symbol}")
            
            logging.info(f"Trade Executed: {side.upper()} | Symbol: {self.symbol} | Amount: {amount}")
        except Exception as e:
            logging.error(f"Trade Failed: {e}")

    def run(self):
        print(f"Starting bot for {self.symbol}...")
        position_open = False
        
        while True:
            try:
                df = self.fetch_data()
                last_row = df.iloc[-1]
                prev_row = df.iloc[-2]
                
                short_sma = last_row['short_sma']
                long_sma = last_row['long_sma']
                
                # Check for Crossover Logic
                # Buy if Short SMA crosses above Long SMA
                if short_sma > long_sma and prev_row['short_sma'] <= prev_row['long_sma']:
                    if not position_open:
                        self.execute_trade('buy', 0.001)
                        position_open = True
                
                # Sell if Short SMA crosses below Long SMA
                elif short_sma < long_sma and prev_row['short_sma'] >= prev_row['long_sma']:
                    if position_open:
                        self.execute_trade('sell', 0.001)
                        position_open = False
                
                print(f"Checked {self.symbol}: Short={short_sma:.2f}, Long={long_sma:.2f}")
                time.sleep(60) # Wait 1 minute before next check
                
            except Exception as e:
                print(f"Error: {e}")
                time.sleep(10)

if __name__ == "__main__":
    # Use a pair like BTC/USDT
    bot = CryptoBot(symbol='BTC/USDT')
    bot.run()