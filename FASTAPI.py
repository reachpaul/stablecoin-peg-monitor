"""
Stablecoin Peg Monitor - FastAPI Backend
Real-time stablecoin peg stability tracking using CoinGecko Pro API

IMPORTANT: This script fetches 100% REAL data from CoinGecko Pro API
No mock data, no generated data - only live API responses

Author: Paul Oyanna
Date: October 2025
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Dict, Optional
import requests
import pandas as pd
from datetime import datetime, timedelta
import os
from dotenv import load_dotenv
from functools import lru_cache
import time

# Load environment variables
load_dotenv()

# Initialize FastAPI app
app = FastAPI(
    title="Stablecoin Peg Monitor API",
    description="Real-time API for tracking stablecoin peg stability using CoinGecko Pro",
    version="1.0.0"
)

# CORS configuration for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, replace with your frontend URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Cache configuration (short cache to ensure fresh data)
CACHE_DURATION = 180  # 3 minutes cache for real-time feel
_cache = {}
_cache_time = {}

# Stablecoin mapping (CoinGecko IDs)
STABLECOIN_IDS = {
    'USDT': 'tether',
    'USDC': 'usd-coin',
    'DAI': 'dai',
    'BUSD': 'binance-usd',
    'TUSD': 'true-usd',
    'FRAX': 'frax',
    'LUSD': 'liquity-usd',
    'SUSD': 'nusd',
    'PYUSD': 'paypal-usd',
    'USDS': 'usds',
    'FDUSD': 'first-digital-usd',
    'GUSD': 'gemini-dollar'
}

# Response Models
class StablecoinStatus(BaseModel):
    symbol: str
    name: str
    coingecko_id: str
    current_price: float
    peg_deviation_pct: float
    peg_deviation_usd: float
    status: str
    status_emoji: str
    market_cap: float
    market_cap_rank: int
    volume_24h: float
    high_24h: float
    low_24h: float
    price_change_24h: float
    price_change_percentage_24h: float
    market_cap_change_24h: float
    market_cap_change_percentage_24h: float
    circulating_supply: float
    last_updated: str

class HistoricalPoint(BaseModel):
    timestamp: int
    date: str
    price: float
    peg_deviation_pct: float
    peg_deviation_usd: float
    market_cap: Optional[float] = None
    total_volume: Optional[float] = None

class HistoricalData(BaseModel):
    symbol: str
    coingecko_id: str
    total_points: int
    date_range: str
    data: List[HistoricalPoint]
    statistics: Dict[str, float]

class SummaryStats(BaseModel):
    total_stablecoins: int
    stable_count: int
    minor_deviation_count: int
    warning_count: int
    critical_count: int
    avg_deviation_pct: float
    max_deviation_pct: float
    min_deviation_pct: float
    total_market_cap: float
    total_volume_24h: float
    data_source: str
    last_updated: str

class APIInfo(BaseModel):
    api_name: str
    version: str
    data_source: str
    cache_duration_seconds: int
    supported_stablecoins: List[str]
    endpoints: Dict[str, str]

# Helper Functions
def get_api_key() -> str:
    """Get CoinGecko API key from environment"""
    api_key = os.getenv("COINGECKO_API_KEY") or os.getenv("COINGECKO_PRO_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=500, 
            detail="CoinGecko API key not configured. Add COINGECKO_API_KEY to your .env file"
        )
    return api_key

def is_cache_valid(cache_key: str) -> bool:
    """Check if cached data is still valid"""
    if cache_key not in _cache_time:
        return False
    return time.time() - _cache_time[cache_key] < CACHE_DURATION

def get_cached_data(cache_key: str):
    """Get data from cache if valid"""
    if is_cache_valid(cache_key):
        return _cache.get(cache_key)
    return None

def set_cached_data(cache_key: str, data):
    """Store data in cache"""
    _cache[cache_key] = data
    _cache_time[cache_key] = time.time()

def calculate_peg_status(deviation_pct: float) -> tuple:
    """Calculate status based on deviation percentage"""
    abs_dev = abs(deviation_pct)
    
    if abs_dev < 0.1:  # Less than 0.1%
        return "Stable", "🟢"
    elif abs_dev < 0.5:  # 0.1% - 0.5%
        return "Minor Deviation", "🟡"
    elif abs_dev < 1.0:  # 0.5% - 1.0%
        return "Warning", "🟠"
    else:  # Greater than 1.0%
        return "Critical", "🔴"

def make_coingecko_request(url: str, params: Optional[Dict] = None) -> Dict:
    """Make request to CoinGecko API with proper error handling"""
    api_key = get_api_key()
    
    headers = {
        "x-cg-pro-api-key": api_key,
        "User-Agent": "StablecoinPegMonitor/1.0"
    }
    
    try:
        response = requests.get(url, params=params, headers=headers, timeout=20)
        
        # Check for rate limiting
        if response.status_code == 429:
            raise HTTPException(
                status_code=429,
                detail="CoinGecko API rate limit exceeded. Please try again later."
            )
        
        response.raise_for_status()
        return response.json()
        
    except requests.exceptions.Timeout:
        raise HTTPException(status_code=504, detail="CoinGecko API request timed out")
    except requests.exceptions.RequestException as e:
        raise HTTPException(
            status_code=503, 
            detail=f"Failed to fetch data from CoinGecko: {str(e)}"
        )

def fetch_stablecoin_data() -> List[Dict]:
    """
    Fetch REAL stablecoin data from CoinGecko Pro API
    Returns live market data for major stablecoins
    """
    cache_key = "stablecoin_data"
    cached = get_cached_data(cache_key)
    if cached:
        return cached
    
    # Fetch from CoinGecko stablecoins category
    url = "https://pro-api.coingecko.com/api/v3/coins/markets"
    params = {
        "vs_currency": "usd",
        "category": "stablecoins",
        "order": "market_cap_desc",
        "per_page": 50,
        "page": 1,
        "sparkline": False,
        "price_change_percentage": "24h"
    }
    
    data = make_coingecko_request(url, params)
    
    # Filter for our tracked stablecoins only
    tracked_symbols = [symbol.lower() for symbol in STABLECOIN_IDS.keys()]
    filtered_data = [coin for coin in data if coin['symbol'] in tracked_symbols]
    
    # Cache the real data
    set_cached_data(cache_key, filtered_data)
    return filtered_data

def fetch_single_coin_data(coin_id: str) -> Dict:
    """
    Fetch detailed REAL data for a single stablecoin from CoinGecko
    Includes additional metrics not available in markets endpoint
    """
    cache_key = f"coin_detail_{coin_id}"
    cached = get_cached_data(cache_key)
    if cached:
        return cached
    
    url = f"https://pro-api.coingecko.com/api/v3/coins/{coin_id}"
    params = {
        "localization": "false",
        "tickers": "false",
        "community_data": "false",
        "developer_data": "false"
    }
    
    data = make_coingecko_request(url, params)
    
    set_cached_data(cache_key, data)
    return data

def fetch_historical_data(coin_id: str, days: int = 30) -> List[Dict]:
    """
    Fetch REAL historical price data from CoinGecko
    Returns actual price movements over specified period
    """
    cache_key = f"historical_{coin_id}_{days}"
    cached = get_cached_data(cache_key)
    if cached:
        return cached
    
    url = f"https://pro-api.coingecko.com/api/v3/coins/{coin_id}/market_chart"
    params = {
        "vs_currency": "usd",
        "days": days,
        "interval": "daily" if days > 1 else "hourly"
    }
    
    data = make_coingecko_request(url, params)
    
    # Process real historical data
    prices = data.get("prices", [])
    market_caps = data.get("market_caps", [])
    volumes = data.get("total_volumes", [])
    
    historical_points = []
    
    for i, (timestamp, price) in enumerate(prices):
        date_obj = datetime.fromtimestamp(timestamp / 1000)
        
        point = {
            "timestamp": timestamp,
            "date": date_obj.strftime("%Y-%m-%d %H:%M"),
            "price": price,
            "peg_deviation_usd": price - 1.0,
            "peg_deviation_pct": (price - 1.0) * 100,
        }
        
        # Add market cap if available
        if i < len(market_caps):
            point["market_cap"] = market_caps[i][1]
        
        # Add volume if available
        if i < len(volumes):
            point["total_volume"] = volumes[i][1]
        
        historical_points.append(point)
    
    set_cached_data(cache_key, historical_points)
    return historical_points

def calculate_statistics(historical_data: List[Dict]) -> Dict[str, float]:
    """Calculate statistical metrics from historical data"""
    if not historical_data:
        return {}
    
    df = pd.DataFrame(historical_data)
    
    return {
        "volatility_std": float(df['peg_deviation_pct'].std()),
        "max_deviation": float(df['peg_deviation_pct'].abs().max()),
        "min_deviation": float(df['peg_deviation_pct'].abs().min()),
        "avg_deviation": float(df['peg_deviation_pct'].abs().mean()),
        "median_price": float(df['price'].median()),
        "price_range": float(df['price'].max() - df['price'].min()),
        "days_above_peg": int((df['price'] > 1.0).sum()),
        "days_below_peg": int((df['price'] < 1.0).sum()),
        "max_price": float(df['price'].max()),
        "min_price": float(df['price'].min()),
    }

# API Endpoints
@app.get("/", response_model=APIInfo)
def root():
    """Root endpoint with API information"""
    return APIInfo(
        api_name="Stablecoin Peg Monitor API",
        version="1.0.0",
        data_source="CoinGecko Pro API (Real-time)",
        cache_duration_seconds=CACHE_DURATION,
        supported_stablecoins=list(STABLECOIN_IDS.keys()),
        endpoints={
            "current_data": "/api/stablecoins/current",
            "single_coin": "/api/stablecoins/{symbol}",
            "historical": "/api/stablecoins/historical/{symbol}",
            "summary": "/api/stablecoins/summary",
            "coin_detail": "/api/stablecoins/detail/{symbol}",
            "health": "/health",
            "clear_cache": "/api/cache/clear"
        }
    )

@app.get("/health")
def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "cache_entries": len(_cache),
        "data_source": "CoinGecko Pro API",
        "api_key_configured": bool(os.getenv("COINGECKO_API_KEY") or os.getenv("COINGECKO_PRO_API_KEY"))
    }

@app.get("/api/stablecoins/current", response_model=List[StablecoinStatus])
def get_current_stablecoins():
    """
    Get REAL-TIME current peg status for all tracked stablecoins
    Data is fetched directly from CoinGecko Pro API
    """
    try:
        data = fetch_stablecoin_data()
        
        if not data:
            raise HTTPException(status_code=404, detail="No stablecoin data available from CoinGecko")
        
        stablecoins = []
        for coin in data:
            price = coin['current_price']
            deviation_usd = price - 1.0
            deviation_pct = (price - 1.0) * 100
            status, emoji = calculate_peg_status(deviation_pct)
            
            stablecoins.append(StablecoinStatus(
                symbol=coin['symbol'].upper(),
                name=coin['name'],
                coingecko_id=coin['id'],
                current_price=price,
                peg_deviation_pct=deviation_pct,
                peg_deviation_usd=deviation_usd,
                status=status,
                status_emoji=emoji,
                market_cap=coin['market_cap'],
                market_cap_rank=coin['market_cap_rank'],
                volume_24h=coin['total_volume'],
                high_24h=coin['high_24h'],
                low_24h=coin['low_24h'],
                price_change_24h=coin['price_change_24h'],
                price_change_percentage_24h=coin.get('price_change_percentage_24h', 0),
                market_cap_change_24h=coin['market_cap_change_24h'],
                market_cap_change_percentage_24h=coin['market_cap_change_percentage_24h'],
                circulating_supply=coin['circulating_supply'],
                last_updated=coin['last_updated']
            ))
        
        # Sort by market cap rank
        stablecoins.sort(key=lambda x: x.market_cap_rank)
        
        return stablecoins
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing CoinGecko data: {str(e)}")

@app.get("/api/stablecoins/historical/{symbol}", response_model=HistoricalData)
def get_historical_data(
    symbol: str, 
    days: int = Query(default=30, ge=1, le=365, description="Number of days of historical data")
):
    """
    Get REAL historical peg deviation data for a specific stablecoin
    Data fetched directly from CoinGecko Pro API
    """
    symbol_upper = symbol.upper()
    if symbol_upper not in STABLECOIN_IDS:
        raise HTTPException(
            status_code=404, 
            detail=f"Stablecoin {symbol} not supported. Available: {list(STABLECOIN_IDS.keys())}"
        )
    
    coin_id = STABLECOIN_IDS[symbol_upper]
    
    try:
        historical_points = fetch_historical_data(coin_id, days)
        
        if not historical_points:
            raise HTTPException(status_code=404, detail=f"No historical data available for {symbol}")
        
        # Calculate statistics from real data
        statistics = calculate_statistics(historical_points)
        
        # Determine date range
        start_date = datetime.fromtimestamp(historical_points[0]['timestamp'] / 1000).strftime("%Y-%m-%d")
        end_date = datetime.fromtimestamp(historical_points[-1]['timestamp'] / 1000).strftime("%Y-%m-%d")
        date_range = f"{start_date} to {end_date}"
        
        return HistoricalData(
            symbol=symbol_upper,
            coingecko_id=coin_id,
            total_points=len(historical_points),
            date_range=date_range,
            data=[HistoricalPoint(**point) for point in historical_points],
            statistics=statistics
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching historical data: {str(e)}")

@app.get("/api/stablecoins/summary", response_model=SummaryStats)
def get_summary_stats():
    """
    Get summary statistics calculated from REAL CoinGecko data
    Provides market-wide overview of stablecoin peg stability
    """
    try:
        data = fetch_stablecoin_data()
        
        if not data:
            raise HTTPException(status_code=404, detail="No data available for summary")
        
        stable_count = 0
        minor_deviation_count = 0
        warning_count = 0
        critical_count = 0
        total_deviation = 0
        total_market_cap = 0
        total_volume_24h = 0
        deviations = []
        
        for coin in data:
            price = coin['current_price']
            deviation_pct = abs((price - 1.0) * 100)
            deviations.append((price - 1.0) * 100)  # Keep sign for min/max
            
            # Categorize by deviation
            if deviation_pct < 0.1:
                stable_count += 1
            elif deviation_pct < 0.5:
                minor_deviation_count += 1
            elif deviation_pct < 1.0:
                warning_count += 1
            else:
                critical_count += 1
            
            total_deviation += deviation_pct
            total_market_cap += coin['market_cap']
            total_volume_24h += coin['total_volume']
        
        return SummaryStats(
            total_stablecoins=len(data),
            stable_count=stable_count,
            minor_deviation_count=minor_deviation_count,
            warning_count=warning_count,
            critical_count=critical_count,
            avg_deviation_pct=total_deviation / len(data) if data else 0,
            max_deviation_pct=max(deviations),
            min_deviation_pct=min(deviations),
            total_market_cap=total_market_cap,
            total_volume_24h=total_volume_24h,
            data_source="CoinGecko Pro API",
            last_updated=datetime.now().isoformat()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error calculating summary: {str(e)}")

@app.get("/api/stablecoins/{symbol}")
def get_single_stablecoin(symbol: str):
    """
    Get detailed REAL-TIME information for a single stablecoin
    Combines market data with calculated peg metrics
    """
    try:
        data = fetch_stablecoin_data()
        symbol_upper = symbol.upper()
        
        for coin in data:
            if coin['symbol'].upper() == symbol_upper:
                price = coin['current_price']
                deviation_usd = price - 1.0
                deviation_pct = (price - 1.0) * 100
                status, emoji = calculate_peg_status(deviation_pct)
                
                return {
                    "symbol": coin['symbol'].upper(),
                    "name": coin['name'],
                    "coingecko_id": coin['id'],
                    "current_price": price,
                    "peg_deviation_pct": deviation_pct,
                    "peg_deviation_usd": deviation_usd,
                    "status": status,
                    "status_emoji": emoji,
                    "market_cap": coin['market_cap'],
                    "market_cap_rank": coin['market_cap_rank'],
                    "volume_24h": coin['total_volume'],
                    "high_24h": coin['high_24h'],
                    "low_24h": coin['low_24h'],
                    "price_change_24h": coin['price_change_24h'],
                    "price_change_percentage_24h": coin.get('price_change_percentage_24h', 0),
                    "market_cap_change_24h": coin['market_cap_change_24h'],
                    "market_cap_change_percentage_24h": coin['market_cap_change_percentage_24h'],
                    "circulating_supply": coin['circulating_supply'],
                    "total_supply": coin.get('total_supply'),
                    "max_supply": coin.get('max_supply'),
                    "ath": coin.get('ath'),
                    "ath_change_percentage": coin.get('ath_change_percentage'),
                    "ath_date": coin.get('ath_date'),
                    "atl": coin.get('atl'),
                    "atl_change_percentage": coin.get('atl_change_percentage'),
                    "atl_date": coin.get('atl_date'),
                    "last_updated": coin['last_updated'],
                    "data_source": "CoinGecko Pro API"
                }
        
        raise HTTPException(
            status_code=404, 
            detail=f"Stablecoin {symbol} not found. Available: {list(STABLECOIN_IDS.keys())}"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching coin data: {str(e)}")

@app.get("/api/stablecoins/detail/{symbol}")
def get_coin_detail(symbol: str):
    """
    Get extended REAL details for a stablecoin from CoinGecko
    Includes additional information not available in market endpoint
    """
    symbol_upper = symbol.upper()
    if symbol_upper not in STABLECOIN_IDS:
        raise HTTPException(
            status_code=404,
            detail=f"Stablecoin {symbol} not supported"
        )
    
    coin_id = STABLECOIN_IDS[symbol_upper]
    
    try:
        coin_data = fetch_single_coin_data(coin_id)
        market_data = coin_data.get('market_data', {})
        
        return {
            "symbol": symbol_upper,
            "name": coin_data.get('name'),
            "coingecko_id": coin_id,
            "description": coin_data.get('description', {}).get('en', '')[:500] + '...' if coin_data.get('description', {}).get('en') else None,
            "homepage": coin_data.get('links', {}).get('homepage', []),
            "blockchain_site": coin_data.get('links', {}).get('blockchain_site', [])[:3],
            "genesis_date": coin_data.get('genesis_date'),
            "sentiment_votes_up_percentage": coin_data.get('sentiment_votes_up_percentage'),
            "sentiment_votes_down_percentage": coin_data.get('sentiment_votes_down_percentage'),
            "market_data": {
                "current_price_usd": market_data.get('current_price', {}).get('usd'),
                "peg_deviation_pct": (market_data.get('current_price', {}).get('usd', 1) - 1) * 100,
                "market_cap_usd": market_data.get('market_cap', {}).get('usd'),
                "total_volume_usd": market_data.get('total_volume', {}).get('usd'),
                "circulating_supply": market_data.get('circulating_supply'),
                "total_supply": market_data.get('total_supply'),
                "max_supply": market_data.get('max_supply'),
                "price_change_24h": market_data.get('price_change_24h'),
                "price_change_percentage_24h": market_data.get('price_change_percentage_24h'),
                "price_change_percentage_7d": market_data.get('price_change_percentage_7d'),
                "price_change_percentage_30d": market_data.get('price_change_percentage_30d'),
            },
            "last_updated": coin_data.get('last_updated'),
            "data_source": "CoinGecko Pro API"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching detailed coin data: {str(e)}")

@app.post("/api/cache/clear")
def clear_cache():
    """Clear all cached data to force fresh API calls"""
    global _cache, _cache_time
    cache_size = len(_cache)
    _cache.clear()
    _cache_time.clear()
    return {
        "message": "Cache cleared successfully",
        "entries_cleared": cache_size,
        "timestamp": datetime.now().isoformat()
    }

# Run with: uvicorn main:app --reload
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)