import pandas as pd

class StockMarket:
    def __init__(self, data):
        # data is a dict: {'TICKER': [price_day1, price_day2, ...]}
        self.history = data
        self.current_day = 0
        self.max_days = len(next(iter(data.values())))

    def get_price(self, ticker):
        return self.history[ticker][self.current_day]

    def advance_day(self):
        if self.current_day < self.max_days - 1:
            self.current_day += 1
            return True
        return False

class Portfolio:
    def __init__(self, initial_cash):
        self.cash = initial_cash
        self.initial_investment = initial_cash
        self.holdings = {}  # {'TICKER': quantity}

    def buy(self, ticker, quantity, price):
        cost = quantity * price
        if cost <= self.cash:
            self.cash -= cost
            self.holdings[ticker] = self.holdings.get(ticker, 0) + quantity
            print(f"✅ Bought {quantity} shares of {ticker} at ${price:.2f}")
        else:
            print("❌ Insufficient funds!")

    def sell(self, ticker, quantity, price):
        if self.holdings.get(ticker, 0) >= quantity:
            self.cash += quantity * price
            self.holdings[ticker] -= quantity
            print(f"✅ Sold {quantity} shares of {ticker} at ${price:.2f}")
        else:
            print(f"❌ You don't have enough shares of {ticker} to sell.")

    def get_total_value(self, market):
        holdings_value = sum(qty * market.get_price(t) for t, qty in self.holdings.items())
        return self.cash + holdings_value

# --- Simulation Setup ---
historical_data = {
    "SIEGY": [140.50, 142.00, 139.75, 145.20, 148.00], # Siemens ADR
    "AAPL": [170.00, 172.50, 175.00, 173.20, 178.50],
    "MSFT": [400.00, 405.00, 402.00, 410.00, 415.00]
}

market = StockMarket(historical_data)
my_portfolio = Portfolio(initial_cash=10000.00)

print("📈 Welcome to the Siemens Mini-Trader!")
print(f"Starting Balance: ${my_portfolio.initial_investment:.2f}\n")

# --- Simple Trading Loop ---
while True:
    day = market.current_day + 1
    print(f"--- Day {day} ---")
    for ticker in historical_data:
        print(f"{ticker}: ${market.get_price(ticker):.2f}")
    
    current_val = my_portfolio.get_total_value(market)
    roi = ((current_val - my_portfolio.initial_investment) / my_portfolio.initial_investment) * 100
    
    print(f"\nCash: ${my_portfolio.cash:.2f} | Total Value: ${current_val:.2f} | ROI: {roi:.2f}%")
    
    action = input("\nAction (buy/sell/next/exit): ").lower()
    
    if action == 'exit':
        break
    elif action == 'next':
        if not market.advance_day():
            print("🏁 End of historical data reached.")
            break
    elif action in ['buy', 'sell']:
        t = input("Ticker: ").upper()
        q = int(input("Quantity: "))
        p = market.get_price(t)
        if action == 'buy':
            my_portfolio.buy(t, q, p)
        else:
            my_portfolio.sell(t, q, p)
    print("\n" + "="*30 + "\n")

print("Final Portfolio Summary:")
print(f"Total Value: ${my_portfolio.get_total_value(market):.2f}")