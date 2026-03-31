# data_handler.py
import ccxt
import pandas as pd
import time
import os
from dotenv import load_dotenv

from config import EXCHANGE_ID, SYMBOL, TIMEFRAME, LOOKBACK_PERIOD, HISTORICAL_DATA_PATH

load_dotenv()

class DataHandler:
    def __init__(self, exchange_id=EXCHANGE_ID, symbol=SYMBOL):
        self.exchange_id = exchange_id
        self.symbol = symbol
        self.exchange = self._initialize_exchange()

    def _initialize_exchange(self):
        """Initializes the ccxt exchange object."""
        try:
            exchange_class = getattr(ccxt, self.exchange_id)
            exchange = exchange_class({
                'apiKey': os.getenv('CCXT_API_KEY'),
                'secret': os.getenv('CCXT_SECRET'),
                'enableRateLimit': True, # Important for respecting API limits
            })
            exchange.load_markets()
            print(f"Initialized {self.exchange_id} exchange.")
            return exchange
        except AttributeError:
            raise ValueError(f"Exchange '{self.exchange_id}' not found in ccxt.")
        except Exception as e:
            print(f"Error initializing exchange: {e}")
            return None

    def fetch_historical_data(self, timeframe=TIMEFRAME, limit=LOOKBACK_PERIOD * 100): # Fetch more for training
        """Fetches historical OHLCV data."""
        if not self.exchange:
            print("Exchange not initialized.")
            return pd.DataFrame()

        print(f"Fetching {limit} {timeframe} candles for {self.symbol}...")
        ohlcv = []
        try:
            # Fetching data in chunks if limit is large
            since = self.exchange.milliseconds() - limit * self.exchange.parse_timeframe(timeframe) * 1000
            while len(ohlcv) < limit:
                fetched_data = self.exchange.fetch_ohlcv(self.symbol, timeframe, since, 1000) # Max 1000 per request
                if not fetched_data:
                    break
                ohlcv.extend(fetched_data)
                since = fetched_data[-1][0] + 1 # Start from the next timestamp
                print(f"Fetched {len(ohlcv)} candles...")
                time.sleep(self.exchange.rateLimit / 1000) # Respect rate limits

            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            print(f"Fetched {len(df)} historical candles.")
            return df
        except Exception as e:
            print(f"Error fetching historical data: {e}")
            return pd.DataFrame()

    def fetch_realtime_data(self, timeframe=TIMEFRAME):
        """Fetches the latest candle."""
        if not self.exchange:
            print("Exchange not initialized.")
            return None
        try:
            ohlcv = self.exchange.fetch_ohlcv(self.symbol, timeframe, limit=1)
            if ohlcv:
                candle = ohlcv[0]
                return {
                    'timestamp': pd.to_datetime(candle[0], unit='ms'),
                    'open': candle[1],
                    'high': candle[2],
                    'low': candle[3],
                    'close': candle[4],
                    'volume': candle[5]
                }
            return None
        except Exception as e:
            print(f"Error fetching real-time data: {e}")
            return None

    def get_balance(self, currency='USDT'):
        """Fetches account balance for a specific currency."""
        if not self.exchange:
            print("Exchange not initialized.")
            return None
        try:
            balance = self.exchange.fetch_balance()
            if currency in balance['free']:
                return balance['free'][currency]
            return 0
        except Exception as e:
            print(f"Error fetching balance: {e}")
            return None

    def place_order(self, order_type, amount, price=None):
        """Places a market or limit order."""
        if not self.exchange:
            print("Exchange not initialized.")
            return None
        try:
            if order_type == 'buy':
                order = self.exchange.create_market_buy_order(self.symbol, amount)
            elif order_type == 'sell':
                order = self.exchange.create_market_sell_order(self.symbol, amount)
            else:
                raise ValueError("Invalid order_type. Use 'buy' or 'sell'.")
            print(f"Placed {order_type} order: {order}")
            return order
        except Exception as e:
            print(f"Error placing order: {e}")
            return None

# Example usage (for testing)
if __name__ == "__main__":
    data_handler = DataHandler()
    
    # Fetch and save historical data
    historical_df = data_handler.fetch_historical_data(limit=5000)
    if not historical_df.empty:
        historical_df.to_csv(HISTORICAL_DATA_PATH)
        print(f"Historical data saved to {HISTORICAL_DATA_PATH}")
    
    # Fetch real-time data
    latest_candle = data_handler.fetch_realtime_data()
    if latest_candle:
        print("\nLatest Candle:")
        print(latest_candle)
    
    # Get balance (requires valid API keys with trading permissions)
    # usdt_balance = data_handler.get_balance('USDT')
    # if usdt_balance is not None:
    #     print(f"\nUSDT Balance: {usdt_balance}")
# trading_env.py
import gymnasium as gym
from gymnasium import spaces
import numpy as np
import pandas as pd
from collections import deque

from config import (
    SYMBOL, TIMEFRAME, LOOKBACK_PERIOD, INITIAL_BALANCE,
    COMMISSION_RATE, SLIPPAGE_RATE, HISTORICAL_DATA_PATH
)

class TradingEnv(gym.Env):
    """
    A custom trading environment for Gymnasium.
    The agent learns to trade a single cryptocurrency (e.g., BTC/USDT).
    """
    metadata = {'render_modes': ['human'], 'render_fps': 30}

    def __init__(self, df: pd.DataFrame, lookback_period=LOOKBACK_PERIOD, initial_balance=INITIAL_BALANCE, render_mode=None):
        super().__init__()
        self.df = df.copy()
        self.lookback_period = lookback_period
        self.initial_balance = initial_balance
        self.render_mode = render_mode

        # --- Action Space ---
        # 0: Hold (do nothing)
        # 1: Buy (100% of available capital)
        # 2: Sell (100% of owned asset)
        self.action_space = spaces.Discrete(3)

        # --- Observation Space ---
        # The state will include:
        # 1. Lookback_period candles (OHLCV)
        # 2. Current portfolio status (balance, crypto_holdings)
        # Example: (lookback_period * 5 OHLCV values) + 2 portfolio values
        # Assuming OHLCV are normalized (e.g., to percentage change or scaled)
        
        # For simplicity, let's use normalized close prices + portfolio
        # A more advanced state would include technical indicators, volume, etc.
        num_features = 1 + 2 # Normalized close price + balance + crypto_holdings
        self.observation_space = spaces.Box(low=-np.inf, high=np.inf, shape=(lookback_period * num_features,), dtype=np.float32)

        self.current_step = lookback_period
        self.balance = initial_balance
        self.crypto_holdings = 0
        self.net_worth = initial_balance
        self.max_net_worth = initial_balance
        self.episode_history = [] # To store actions, prices, net_worth for backtesting

        self._process_data()
        self._reset_portfolio()

    def _process_data(self):
        """
        Pre-process data: calculate indicators, normalize.
        For simplicity, we'll just normalize close prices here.
        """
        self.df['close_normalized'] = self.df['close'].pct_change().fillna(0) # Simple normalization
        # Add more features here (e.g., RSI, MACD, Bollinger Bands)
        # self.df['RSI'] = ...
        # self.df['MACD'] = ...
        
        # Drop NaN rows created by lookback or indicators
        self.df.dropna(inplace=True)
        
        # Ensure the DataFrame is long enough for lookback
        if len(self.df) <= self.lookback_period:
            raise ValueError(f"DataFrame too short for lookback period {self.lookback_period}.")

    def _get_observation(self):
        """Constructs the current state (observation) for the agent."""
        # Get historical data for the lookback period
        obs_df = self.df.iloc[self.current_step - self.lookback_period : self.current_step]
        
        # Flatten and combine with portfolio status
        # A more sophisticated approach would be to use a CNN for image-like data or LSTM for sequential data
        
        # For this example, let's use normalized close prices and portfolio
        # Ensure the shape matches observation_space
        
        # Create a feature array from the lookback period
        features = obs_df['close_normalized'].values.flatten()
        
        # Add portfolio status (normalized)
        # Normalize balance and crypto_holdings relative to initial balance or max net worth
        normalized_balance = self.balance / self.initial_balance
        normalized_holdings = self.crypto_holdings * self.df['close'].iloc[self.current_step] / self.initial_balance
        
        # Combine features with portfolio status
        observation = np.concatenate([features, [normalized_balance, normalized_holdings]])
        
        # Pad or truncate if necessary to match the exact observation_space shape
        # This is a simple example, real environments need careful state design
        expected_shape = self.observation_space.shape[0]
        if len(observation) > expected_shape:
            observation = observation[:expected_shape]
        elif len(observation) < expected_shape:
            observation = np.pad(observation, (0, expected_shape - len(observation)), 'constant')

        return observation

    def _reset_portfolio(self):
        """Resets the portfolio for a new episode."""
        self.balance = self.initial_balance
        self.crypto_holdings = 0
        self.net_worth = self.initial_balance
        self.max_net_worth = self.initial_balance
        self.episode_history = []
        self.current_step = self.lookback_period # Start after lookback period

    def step(self, action):
        """
        Executes one step in the environment based on the agent's action.
        Returns observation, reward, done, info.
        """
        current_price = self.df['close'].iloc[self.current_step]
        
        # Calculate net worth before action
        prev_net_worth = self.net_worth
        
        # --- Execute Action ---
        if action == 1:  # Buy
            if self.balance > 0:
                buy_amount = self.balance / current_price
                cost = buy_amount * current_price * (1 + COMMISSION_RATE + SLIPPAGE_RATE)
                if cost <= self.balance:
                    self.crypto_holdings += buy_amount
                    self.balance -= cost
                    self.episode_history.append({'step': self.current_step, 'action': 'buy', 'price': current_price, 'amount': buy_amount, 'net_worth': self.net_worth})
        elif action == 2:  # Sell
            if self.crypto_holdings > 0:
                sell_amount = self.crypto_holdings
                revenue = sell_amount * current_price * (1 - COMMISSION_RATE - SLIPPAGE_RATE)
                self.balance += revenue
                self.crypto_holdings = 0
                self.episode_history.append({'step': self.current_step, 'action': 'sell', 'price': current_price, 'amount': sell_amount, 'net_worth': self.net_worth})
        # Action 0: Hold (do nothing)
        
        # --- Update Net Worth ---
        self.net_worth = self.balance + (self.crypto_holdings * current_price)
        self.max_net_worth = max(self.max_net_worth, self.net_worth)

        # --- Calculate Reward ---
        # Reward is the change in net worth, normalized
        reward = (self.net_worth - prev_net_worth) / self.initial_balance
        
        # Penalize large drawdowns (optional, but good for risk management)
        # drawdown = (self.max_net_worth - self.net_worth) / self.max_net_worth
        # if drawdown > 0.1: # Example: 10% drawdown penalty
        #     reward -= drawdown * 10 # Heuristic penalty

        # --- Check if Done ---
        self.current_step += 1
        done = self.current_step >= len(self.df) - 1 or self.net_worth <= self.initial_balance * 0.5 # Stop if net worth halves

        # --- Info Dictionary ---
        info = {
            'balance': self.balance,
            'crypto_holdings': self.crypto_holdings,
            'net_worth': self.net_worth,
            'current_price': current_price,
            'action': action # For debugging/logging
        }

        observation = self._get_observation()
        
        return observation, reward, done, False, info # last False is for truncation (new in gymnasium)

    def reset(self, seed=None, options=None):
        """Resets the environment for a new episode."""
        super().reset(seed=seed)
        self._reset_portfolio()
        # Optionally, start at a random point in the historical data
        # self.current_step = np.random.randint(self.lookback_period, len(self.df) - 1)
        observation = self._get_observation()
        info = {
            'balance': self.balance,
            'crypto_holdings': self.crypto_holdings,
            'net_worth': self.net_worth,
            'current_price': self.df['close'].iloc[self.current_step],
            'action': 0 # Initial state has no action
        }
        return observation, info

    def render(self):
        """Renders the environment (optional, for visualization)."""
        if self.render_mode == 'human':
            print(f"Step: {self.current_step}, Net Worth: {self.net_worth:.2f}, Holdings: {self.crypto_holdings:.4f}")

    def close(self):
        """Cleans up resources (if any)."""
        pass

# Example usage (for testing)
if __name__ == "__main__":
    # Ensure you have historical_data.csv from data_handler.py
    if not os.path.exists(HISTORICAL_DATA_PATH):
        print("Please run data_handler.py first to generate historical_data.csv")
    else:
        df = pd.read_csv(HISTORICAL_DATA_PATH, index_col='timestamp', parse_dates=True)
        env = TradingEnv(df)
        
        obs, info = env.reset()
        done = False
        total_reward = 0
        
        for _ in range(100): # Simulate 100 steps
            action = env.action_space.sample() # Take a random action
            obs, reward, done, truncated, info = env.step(action)
            total_reward += reward
            env.render()
            if done or truncated:
                break
        print(f"Episode finished after {env.current_step - env.lookback_period} steps.")
        print(f"Total Reward: {total_reward:.2f}")
        print(f"Final Net Worth: {env.net_worth:.2f}")
# rl_trainer.py
import os
import pandas as pd
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from stable_baselines3.common.callbacks import CheckpointCallback

from trading_env import TradingEnv
from config import HISTORICAL_DATA_PATH, MODEL_SAVE_PATH, LOG_DIR, TOTAL_TIMESTEPS

def train_agent():
    """Trains a PPO agent for the trading environment."""
    if not os.path.exists(HISTORICAL_DATA_PATH):
        print("Error: Historical data not found. Please run data_handler.py first.")
        return

    df = pd.read_csv(HISTORICAL_DATA_PATH, index_col='timestamp', parse_dates=True)
    
    # Create the environment
    env = DummyVecEnv([lambda: TradingEnv(df)]) # SB3 requires a vectorized environment

    # Create RL model
    # PPO is a good general-purpose algorithm for continuous and discrete action spaces
    model = PPO(
        'MlpPolicy', 
        env, 
        verbose=1, 
        tensorboard_log=LOG_DIR,
        learning_rate=0.0003,
        n_steps=2048, # Number of steps to run for each environment per update
        batch_size=64,
        n_epochs=10, # Number of epochs when optimizing the surrogate loss
        gamma=0.99, # Discount factor
        gae_lambda=0.95, # Factor for trade-off between bias and variance for GAE
        clip_range=0.2, # Clip parameter for PPO
        ent_coef=0.01 # Entropy coefficient for exploration
    )

    # Setup checkpoint callback to save the model periodically
    checkpoint_callback = CheckpointCallback(
        save_freq=TOTAL_TIMESTEPS // 10, # Save every 10% of total timesteps
        save_path='rl_models/',
        name_prefix='trading_model'
    )

    print(f"Training PPO agent for {TOTAL_TIMESTEPS} timesteps...")
    model.learn(total_timesteps=TOTAL_TIMESTEPS, callback=checkpoint_callback)
    
    # Save the final model
    model.save(MODEL_SAVE_PATH)
    print(f"Training complete. Model saved to {MODEL_SAVE_PATH}.zip")

if __name__ == "__main__":
    os.makedirs('rl_models', exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)
    train_agent()
    print(f"To view training logs, run: tensorboard --logdir {LOG_DIR}")
# backtester.py
import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv

from trading_env import TradingEnv
from config import HISTORICAL_DATA_PATH, MODEL_SAVE_PATH, BACKTEST_RESULTS_PATH, INITIAL_BALANCE

def backtest_agent(model_path=MODEL_SAVE_PATH):
    """
    Backtests a trained RL agent on historical data.
    Assumes the historical data is split into training and testing sets,
    or that the backtest data is unseen by the agent.
    """
    if not os.path.exists(HISTORICAL_DATA_PATH):
        print("Error: Historical data not found. Please run data_handler.py first.")
        return

    if not os.path.exists(f"{model_path}.zip"):
        print(f"Error: Trained model not found at {model_path}.zip. Please run rl_trainer.py first.")
        return

    df = pd.read_csv(HISTORICAL_DATA_PATH, index_col='timestamp', parse_dates=True)
    
    # --- IMPORTANT: Split data for backtesting ---
    # For a robust backtest, use data the agent has NOT seen during training.
    # Simple split: 80% train, 20% test
    train_size = int(len(df) * 0.8)
    # train_df = df.iloc[:train_size] # Use this for training
    test_df = df.iloc[train_size:] # Use this for backtesting

    if len(test_df) <= TradingEnv.lookback_period:
        print("Test data too short for backtesting. Adjust data split or lookback period.")
        return

    print(f"Backtesting on {len(test_df)} candles (from {test_df.index.min()} to {test_df.index.max()})...")

    env = DummyVecEnv([lambda: TradingEnv(test_df)])
    model = PPO.load(model_path, env=env)

    obs = env.reset()
    done = False
    episode_rewards = []
    episode_net_worths = []
    
    current_net_worth = INITIAL_BALANCE
    max_net_worth = INITIAL_BALANCE
    drawdowns = []
    
    # Extract the actual TradingEnv instance from DummyVecEnv
    trading_env_instance = env.envs[0]

    while not done:
        action, _states = model.predict(obs, deterministic=True) # Use deterministic for evaluation
        obs, reward, done, info = env.step(action)
        
        # info is a list of dicts for vectorized envs, extract the first one
        info_dict = info[0] 
        current_net_worth = info_dict['net_worth']
        
        episode_rewards.append(reward[0]) # reward is also a list
        episode_net_worths.append(current_net_worth)

        # Calculate drawdown
        max_net_worth = max(max_net_worth, current_net_worth)
        drawdown = (max_net_worth - current_net_worth) / max_net_worth if max_net_worth > 0 else 0
        drawdowns.append(drawdown)

        done = done[0] # done is a list

    print("\n--- Backtest Results ---")
    final_net_worth = episode_net_worths[-1] if episode_net_worths else INITIAL_BALANCE
    total_return = (final_net_worth - INITIAL_BALANCE) / INITIAL_BALANCE * 100
    max_drawdown = max(drawdowns) * 100 if drawdowns else 0

    print(f"Initial Balance: ${INITIAL_BALANCE:.2f}")
    print(f"Final Net Worth: ${final_net_worth:.2f}")
    print(f"Total Return: {total_return:.2f}%")
    print(f"Max Drawdown: {max_drawdown:.2f}%")

    # Save backtest results
    results_df = pd.DataFrame({
        'timestamp': test_df.index[trading_env_instance.lookback_period : trading_env_instance.current_step],
        'net_worth': episode_net_worths,
        'reward': episode_rewards,
        'action': [h['action'] for h in trading_env_instance.episode_history if 'action' in h]
    })
    results_df.set_index('timestamp', inplace=True)
    results_df.to_csv(BACKTEST_RESULTS_PATH)
    print(f"Backtest results saved to {BACKTEST_RESULTS_PATH}")

    # Plotting
    plt.figure(figsize=(12, 6))
    plt.plot(results_df.index, results_df['net_worth'], label='Net Worth')
    
    # Plot buy/sell signals (conceptual, needs more detailed history from env)
    buy_signals = results_df[results_df['action'] == 'buy']
    sell_signals = results_df[results_df['action'] == 'sell']
    plt.scatter(buy_signals.index, test_df['close'].loc[buy_signals.index], marker='^', color='green', label='Buy', alpha=0.7, s=100)
    plt.scatter(sell_signals.index, test_df['close'].loc[sell_signals.index], marker='v', color='red', label='Sell', alpha=0.7, s=100)

    plt.title(f"{SYMBOL} RL Trading Bot Backtest")
    plt.xlabel("Date")
    plt.ylabel("Net Worth / Price")
    plt.legend()
    plt.grid(True)
    plt.show()


if __name__ == "__main__":
    backtest_agent()
# risk_manager.py
from config import STOP_LOSS_PERCENTAGE, TAKE_PROFIT_PERCENTAGE, RISK_PER_TRADE_PERCENTAGE

class RiskManager:
    def __init__(self, initial_balance):
        self.initial_balance = initial_balance
        self.current_balance = initial_balance
        self.open_positions = {} # {symbol: {'entry_price': price, 'amount': amount, 'side': 'buy/sell'}}

    def update_balance(self, new_balance):
        self.current_balance = new_balance

    def calculate_position_size(self, current_price, available_balance=None):
        """
        Calculates the amount of crypto to buy/sell based on risk per trade.
        Example: Risk 1% of balance, with a 2% stop-loss.
        If current_price is $100, and stop-loss is $98 (2% down).
        Amount to risk = 1% of balance.
        Max loss per unit = $2.
        Units = (1% of balance) / $2.
        """
        if available_balance is None:
            available_balance = self.current_balance

        if STOP_LOSS_PERCENTAGE <= 0:
            print("Warning: Stop-loss percentage must be greater than 0 for position sizing.")
            return 0

        # Calculate the dollar amount to risk
        dollar_risk_per_trade = available_balance * RISK_PER_TRADE_PERCENTAGE
        
        # Calculate the potential loss per unit (e.g., per BTC) if stop-loss is hit
        # For a long position (buy), the stop loss is below entry price
        # For a short position (sell), the stop loss is above entry price
        # Here, we assume a long position for simplicity in sizing
        potential_loss_per_unit = current_price * STOP_LOSS_PERCENTAGE
        
        if potential_loss_per_unit <= 0:
            print("Warning: Potential loss per unit is zero or negative. Cannot calculate position size.")
            return 0

        # Calculate the number of units (e.g., BTC) to buy
        amount_to_trade = dollar_risk_per_trade / potential_loss_per_unit
        
        # Ensure we don't buy more than available capital allows
        max_buyable_amount = available_balance / current_price
        
        return min(amount_to_trade, max_buyable_amount)

    def manage_position(self, symbol, current_price):
        """
        Checks open positions for stop-loss or take-profit conditions.
        Returns 'close_position' if a condition is met, otherwise None.
        """
        if symbol in self.open_positions:
            pos = self.open_positions[symbol]
            entry_price = pos['entry_price']
            side = pos['side']

            if side == 'buy': # Long position
                # Stop Loss
                if current_price <= entry_price * (1 - STOP_LOSS_PERCENTAGE):
                    print(f"STOP LOSS HIT for {symbol}! Entry: {entry_price:.2f}, Current: {current_price:.2f}")
                    return 'close_position'
                # Take Profit
                if current_price >= entry_price * (1 + TAKE_PROFIT_PERCENTAGE):
                    print(f"TAKE PROFIT HIT for {symbol}! Entry: {entry_price:.2f}, Current: {current_price:.2f}")
                    return 'close_position'
            elif side == 'sell': # Short position (not implemented in RL env, but good for completeness)
                # Stop Loss
                if current_price >= entry_price * (1 + STOP_LOSS_PERCENTAGE):
                    print(f"STOP LOSS HIT for {symbol}! Entry: {entry_price:.2f}, Current: {current_price:.2f}")
                    return 'close_position'
                # Take Profit
                if current_price <= entry_price * (1 - TAKE_PROFIT_PERCENTAGE):
                    print(f"TAKE PROFIT HIT for {symbol}! Entry: {entry_price:.2f}, Current: {current_price:.2f}")
                    return 'close_position'
        return None

    def add_position(self, symbol, entry_price, amount, side):
        self.open_positions[symbol] = {'entry_price': entry_price, 'amount': amount, 'side': side}
        print(f"Opened {side} position: {amount:.4f} {symbol} at {entry_price:.2f}")

    def remove_position(self, symbol):
        if symbol in self.open_positions:
            del self.open_positions[symbol]
            print(f"Closed position for {symbol}.")

    def has_open_position(self, symbol):
        return symbol in self.open_positions

# Example usage
if __name__ == "__main__":
    rm = RiskManager(INITIAL_BALANCE)
    current_price = 30000 # BTC price

    # Calculate position size
    position_size = rm.calculate_position_size(current_price, available_balance=rm.current_balance)
    print(f"Calculated position size for BTC: {position_size:.6f} BTC")

    # Simulate opening a position
    if position_size > 0:
        rm.add_position(SYMBOL, current_price, position_size, 'buy')
        
        # Simulate price changes
        print("\nSimulating price changes...")
        prices = [current_price * 0.99, current_price * 1.03, current_price * 0.97, current_price * 1.06]
        for p in prices:
            print(f"Current price: {p:.2f}")
            action = rm.manage_position(SYMBOL, p)
            if action == 'close_position':
                rm.remove_position(SYMBOL)
                break
            time.sleep(1) # Simulate time passing
# main_bot.py
import time
import os
import pandas as pd
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv

from data_handler import DataHandler
from trading_env import TradingEnv
from risk_manager import RiskManager
from config import (
    SYMBOL, TIMEFRAME, LOOKBACK_PERIOD, INITIAL_BALANCE,
    MODEL_SAVE_PATH, COMMISSION_RATE, SLIPPAGE_RATE
)

# --- Configuration for Live Trading ---
LIVE_TRADING_MODE = False # Set to True for actual exchange interaction (USE WITH EXTREME CAUTION)
TRADE_INTERVAL_SECONDS = 60 * 60 # Check every 1 hour (matching TIMEFRAME)

def run_live_bot():
    """
    Runs the autonomous trading bot in a live (or simulated live) environment.
    """
    print("--- Initializing Autonomous Trading Bot ---")

    # 1. Initialize Data Handler
    data_handler = DataHandler()
    if not data_handler.exchange:
        print("Exiting: Could not initialize exchange for live trading.")
        return

    # 2. Load Trained RL Agent
    if not os.path.exists(f"{MODEL_SAVE_PATH}.zip"):
        print(f"Error: Trained model not found at {MODEL_SAVE_PATH}.zip. Please run rl_trainer.py first.")
        return
    
    # Create a dummy environment to load the model (it needs an env)
    # This env won't be used for stepping, just for model loading
    dummy_df = pd.DataFrame(np.random.rand(LOOKBACK_PERIOD * 2, 5), columns=['open', 'high', 'low', 'close', 'volume'])
    dummy_df['timestamp'] = pd.to_datetime(pd.Series(range(len(dummy_df))), unit='s')
    dummy_df.set_index('timestamp', inplace=True)
    dummy_env = DummyVecEnv([lambda: TradingEnv(dummy_df)])
    
    model = PPO.load(MODEL_SAVE_PATH, env=dummy_env)
    print(f"RL Agent loaded from {MODEL_SAVE_PATH}.zip")

    # 3. Initialize Risk Manager
    risk_manager = RiskManager(INITIAL_BALANCE) # Initial balance for tracking purposes
    
    # Get actual initial balance from exchange if LIVE_TRADING_MODE is True
    if LIVE_TRADING_MODE:
        actual_balance = data_handler.get_balance('USDT') # Assuming USDT as base currency
        if actual_balance is not None:
            risk_manager.update_balance(actual_balance)
            print(f"Live USDT Balance: {actual_balance:.2f}")
        else:
            print("Could not fetch live balance. Using initial_balance from config.")
    
    print(f"Bot starting with effective balance: ${risk_manager.current_balance:.2f}")

    # 4. Main Live Trading Loop
    print(f"\n--- Starting Live Trading Loop (checking every {TRADE_INTERVAL_SECONDS} seconds) ---")
    current_lookback_data = deque(maxlen=LOOKBACK_PERIOD) # To store recent candles for state

    while True:
        try:
            # Fetch latest candle
            latest_candle = data_handler.fetch_realtime_data(TIMEFRAME)
            if latest_candle:
                print(f"\n[{latest_candle['timestamp']}] Current Price: {latest_candle['close']:.2f}")
                current_price = latest_candle['close']
                
                # Add latest candle to lookback data
                # Need to convert latest_candle dict to a format expected by TradingEnv's _get_observation
                # For simplicity, we'll just use its normalized close price
                
                # Create a temporary dataframe for the lookback window
                # In a real scenario, you'd maintain a rolling window of actual OHLCV dataframes
                # and apply the same preprocessing as in TradingEnv._process_data
                
                # For this conceptual example, let's just use the normalized close price
                # and pad the observation for the agent
                
                current_lookback_data.append(latest_candle['close']) # Store raw close for now
                
                if len(current_lookback_data) < LOOKBACK_PERIOD:
                    print(f"Gathering initial {LOOKBACK_PERIOD} candles ({len(current_lookback_data)}/{LOOKBACK_PERIOD})...")
                    time.sleep(TRADE_INTERVAL_SECONDS)
                    continue

                # Create a temporary DataFrame for the observation (similar to TradingEnv)
                temp_df_data = pd.DataFrame(list(current_lookback_data), columns=['close'])
                temp_df_data['close_normalized'] = temp_df_data['close'].pct_change().fillna(0)
                
                # Construct observation for the agent
                # This needs to exactly match the state construction in TradingEnv._get_observation
                features = temp_df_data['close_normalized'].values.flatten()
                
                normalized_balance = risk_manager.current_balance / INITIAL_BALANCE
                normalized_holdings = (risk_manager.open_positions.get(SYMBOL, {}).get('amount', 0) * current_price) / INITIAL_BALANCE
                
                observation = np.concatenate([features, [normalized_balance, normalized_holdings]])
                
                # Pad/truncate to match expected observation space size
                expected_obs_size = dummy_env.observation_space.shape[0]
                if len(observation) > expected_obs_size:
                    observation = observation[:expected_obs_size]
                elif len(observation) < expected_obs_size:
                    observation = np.pad(observation, (0, expected_obs_size - len(observation)), 'constant')

                # Agent decides action
                action, _states = model.predict(observation.reshape(1, -1), deterministic=True) # Reshape for SB3
                action = action[0] # Extract action from array

                action_str = {0: "HOLD", 1: "BUY", 2: "SELL"}[action]
                print(f"Agent decided: {action_str}")

                # --- Risk Management ---
                # Check if existing position needs to be closed (stop-loss/take-profit)
                if risk_manager.has_open_position(SYMBOL):
                    risk_action = risk_manager.manage_position(SYMBOL, current_price)
                    if risk_action == 'close_position':
                        # Force a sell to close the position
                        print("Risk Manager: Forcing SELL to close position.")
                        action = 2 # Override agent's action to sell

                # --- Execute Trade (if not holding) ---
                if action == 1: # Buy
                    if not risk_manager.has_open_position(SYMBOL):
                        amount_to_buy = risk_manager.calculate_position_size(current_price, risk_manager.current_balance)
                        if amount_to_buy > 0:
                            print(f"Attempting to BUY {amount_to_buy:.6f} {SYMBOL}...")
                            if LIVE_TRADING_MODE:
                                order = data_handler.place_order('buy', amount_to_buy)
                                if order and order['status'] == 'closed':
                                    risk_manager.add_position(SYMBOL, current_price, amount_to_buy, 'buy')
                                    risk_manager.update_balance(risk_manager.current_balance - (amount_to_buy * current_price * (1 + COMMISSION_RATE + SLIPPAGE_RATE)))
                                else:
                                    print("Buy order failed or not closed.")
                            else: # Simulated buy
                                print(f"SIMULATED BUY: {amount_to_buy:.6f} {SYMBOL} at {current_price:.2f}")
                                risk_manager.add_position(SYMBOL, current_price, amount_to_buy, 'buy')
                                risk_manager.update_balance(risk_manager.current_balance - (amount_to_buy * current_price * (1 + COMMISSION_RATE + SLIPPAGE_RATE)))
                        else:
                            print("Calculated amount to buy is zero or insufficient funds.")
                    else:
                        print("Already in a position, cannot buy again.")

                elif action == 2: # Sell
                    if risk_manager.has_open_position(SYMBOL):
                        pos = risk_manager.open_positions[SYMBOL]
                        amount_to_sell = pos['amount']
                        print(f"Attempting to SELL {amount_to_sell:.6f} {SYMBOL}...")
                        if LIVE_TRADING_MODE:
                            order = data_handler.place_order('sell', amount_to_sell)
                            if order and order['status'] == 'closed':
                                risk_manager.remove_position(SYMBOL)
                                risk_manager.update_balance(risk_manager.current_balance + (amount_to_sell * current_price * (1 - COMMISSION_RATE - SLIPPAGE_RATE)))
                            else:
                                print("Sell order failed or not closed.")
                        else: # Simulated sell
                            print(f"SIMULATED SELL: {amount_to_sell:.6f} {SYMBOL} at {current_price:.2f}")
                            risk_manager.remove_position(SYMBOL)
                            risk_manager.update_balance(risk_manager.current_balance + (amount_to_sell * current_price * (1 - COMMISSION_RATE - SLIPPAGE_RATE)))
                    else:
                        print("No open position to sell.")
                
                # Update current balance for risk manager (if not in LIVE_TRADING_MODE, it's simulated)
                current_net_worth = risk_manager.current_balance + (risk_manager.open_positions.get(SYMBOL, {}).get('amount', 0) * current_price)
                print(f"Current Net Worth (Simulated): ${current_net_worth:.2f}")

            else:
                print("Failed to fetch latest candle. Retrying...")

        except Exception as e:
            print(f"An error occurred in the main loop: {e}")
            import traceback
            traceback.print_exc()

        finally:
            print(f"Waiting for {TRADE_INTERVAL_SECONDS} seconds...")
            time.sleep(TRADE_INTERVAL_SECONDS)

if __name__ == "__main__":
    run_live_bot()