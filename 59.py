import io
import json
import httpx
import redis
import pandas as pd
import matplotlib.pyplot as plt
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from typing import List, Dict

app = FastAPI(title="Siemens Financial Data Aggregator")

# --- Configuration ---
# Connect to Redis (assuming default port)
cache = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True)
CACHE_EXPIRATION = 300  # 5 minutes

# Mock External API Endpoints (In reality, these would be AlphaVantage, Bloomberg, etc.)
EXTERNAL_APIS = [
    "https://api.exchangerate-api.com/v4/latest/EUR",
    "https://open.er-api.com/v6/latest/EUR"
]

async def fetch_data(url: str, client: httpx.AsyncClient) -> Dict:
    """Helper to fetch data from a single API."""
    response = await client.get(url)
    if response.status_code != 200:
        return {}
    return response.json()

@app.get("/finance/aggregate/{currency_code}")
async def get_aggregated_rates(currency_code: str):
    """Aggregates exchange rates and caches the result."""
    cache_key = f"rates_{currency_code.upper()}"
    
    # 1. Check Cache
    cached_data = cache.get(cache_key)
    if cached_data:
        print("🚀 Serving from Redis Cache")
        return json.loads(cached_data)

    # 2. Fetch from multiple sources concurrently
    async with httpx.AsyncClient() as client:
        tasks = [fetch_data(url, client) for url in EXTERNAL_APIS]
        results = await asyncio.gather(*tasks)

    # 3. Process & Aggregate (Average the rates found)
    collected_rates = []
    for res in results:
        rate = res.get("rates", {}).get(currency_code.upper())
        if rate:
            collected_rates.append(rate)

    if not collected_rates:
        raise HTTPException(status_code=404, detail="Currency data not found")

    avg_rate = sum(collected_rates) / len(collected_rates)
    payload = {
        "currency": currency_code.upper(),
        "average_rate": round(avg_rate, 4),
        "sources_count": len(collected_rates),
        "individual_rates": collected_rates
    }

    # 4. Store in Redis
    cache.setex(cache_key, CACHE_EXPIRATION, json.dumps(payload))
    return payload

@app.get("/finance/viz/{currency_code}")
async def get_rate_visualization(currency_code: str):
    """Generates a Matplotlib chart showing the spread between sources."""
    # Reuse the aggregation logic (simplified here)
    data = await get_aggregated_rates(currency_code)
    rates = data["individual_rates"]
    
    # Create Plot
    plt.figure(figsize=(8, 4))
    plt.bar([f"Source {i+1}" for i in range(len(rates))], rates, color='#005f6a') # Siemens Petrol
    plt.axhline(y=data["average_rate"], color='r', linestyle='--', label="Avg")
    plt.title(f"Exchange Rate Spread: EUR to {currency_code.upper()}")
    plt.ylabel("Rate")
    plt.legend()

    # Save plot to a buffer
    buf = io.BytesIO()
    plt.savefig(buf, format="png")
    buf.seek(0)
    plt.close() # Clean up memory
    
    return StreamingResponse(buf, media_type="image/png")

import asyncio # Needed for the gather call