"""
Stablecoin Peg Monitor - Streamlit Dashboard
Real-time stablecoin peg stability tracking using CoinGecko Pro API

IMPORTANT: This dashboard fetches 100% REAL data from CoinGecko Pro API
No mock data, no generated data - only live API responses

Author: Paul Oyanna
Date: October 2025
"""

import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import os
from dotenv import load_dotenv
import time

# Load environment variables
load_dotenv()

# Page configuration
st.set_page_config(
    page_title="Stablecoin Peg Monitor",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
    <style>
    .main {
        padding: 0rem 1rem;
    }
    .stMetric {
        background-color: #f0f2f6;
        padding: 10px;
        border-radius: 5px;
    }
    .metric-card {
        background-color: #ffffff;
        padding: 20px;
        border-radius: 10px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        margin: 10px 0;
    }
    </style>
""", unsafe_allow_html=True)

# Constants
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

# Helper Functions
@st.cache_data(ttl=43200)  # Cache for 12 hours
def get_api_key():
    """Get CoinGecko API key from environment"""
    api_key = os.getenv("COINGECKO_API_KEY") or os.getenv("COINGECKO_PRO_API_KEY")
    if not api_key:
        st.error("⚠️ CoinGecko API key not found! Please add COINGECKO_API_KEY to your .env file")
        st.stop()
    return api_key

def make_coingecko_request(url, params=None):
    """Make request to CoinGecko API with proper error handling"""
    api_key = get_api_key()
    
    headers = {
        "x-cg-pro-api-key": api_key,
        "User-Agent": "StablecoinPegMonitor/1.0"
    }
    
    try:
        response = requests.get(url, params=params, headers=headers, timeout=20)
        
        if response.status_code == 429:
            st.error("⚠️ Rate limit exceeded. Please wait a moment...")
            return None
        
        response.raise_for_status()
        return response.json()
        
    except requests.exceptions.Timeout:
        st.error("⚠️ Request timed out. Please try again.")
        return None
    except requests.exceptions.RequestException as e:
        st.error(f"⚠️ API Error: {str(e)}")
        return None

@st.cache_data(ttl=43200)  # Cache for 12 hours
def fetch_stablecoin_data():
    """Fetch real-time stablecoin data from CoinGecko"""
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
    
    if not data:
        return []
    
    # Filter for tracked stablecoins
    tracked_symbols = [symbol.lower() for symbol in STABLECOIN_IDS.keys()]
    filtered_data = [coin for coin in data if coin['symbol'] in tracked_symbols]
    
    return filtered_data

@st.cache_data(ttl=43200)  # Cache for 12 hours
def fetch_historical_data(coin_id, days=30):
    """Fetch historical price data from CoinGecko"""
    url = f"https://pro-api.coingecko.com/api/v3/coins/{coin_id}/market_chart"
    params = {
        "vs_currency": "usd",
        "days": days,
        "interval": "daily" if days > 1 else "hourly"
    }
    
    data = make_coingecko_request(url, params)
    
    if not data:
        return []
    
    prices = data.get("prices", [])
    market_caps = data.get("market_caps", [])
    volumes = data.get("total_volumes", [])
    
    historical_points = []
    
    for i, (timestamp, price) in enumerate(prices):
        date_obj = datetime.fromtimestamp(timestamp / 1000)
        
        point = {
            "timestamp": timestamp,
            "date": date_obj,
            "price": price,
            "peg_deviation_usd": price - 1.0,
            "peg_deviation_pct": (price - 1.0) * 100,
        }
        
        if i < len(market_caps):
            point["market_cap"] = market_caps[i][1]
        
        if i < len(volumes):
            point["total_volume"] = volumes[i][1]
        
        historical_points.append(point)
    
    return historical_points

def calculate_peg_status(deviation_pct):
    """Calculate status based on deviation percentage"""
    abs_dev = abs(deviation_pct)
    
    if abs_dev < 0.1:
        return "Stable", "🟢"
    elif abs_dev < 0.5:
        return "Minor Deviation", "🟡"
    elif abs_dev < 1.0:
        return "Warning", "🟠"
    else:
        return "Critical", "🔴"

def format_large_number(num):
    """Format large numbers with B/M/K suffix"""
    if num >= 1e9:
        return f"${num/1e9:.2f}B"
    elif num >= 1e6:
        return f"${num/1e6:.2f}M"
    elif num >= 1e3:
        return f"${num/1e3:.2f}K"
    else:
        return f"${num:.2f}"

# Main App
def main():
    # Header
    st.title("💰 Stablecoin Peg Monitor")
    st.markdown("**Real-time stablecoin peg stability tracking using CoinGecko Pro API**")
    st.markdown("---")
    
    # Sidebar
    with st.sidebar:
        st.header("⚙️ Settings")
        
        # Refresh button
        if st.button("🔄 Refresh Data", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
        
        st.markdown("---")
        
        # Time range selector for historical data
        st.subheader("📊 Historical Data Range")
        time_range = st.selectbox(
            "Select Time Range",
            options=[7, 14, 30, 90, 180, 365],
            index=2,
            format_func=lambda x: f"{x} Days"
        )
        
        st.markdown("---")
        
        # Filter options
        st.subheader("🔍 Filters")
        show_stable = st.checkbox("Show Stable", value=True)
        show_minor = st.checkbox("Show Minor Deviation", value=True)
        show_warning = st.checkbox("Show Warning", value=True)
        show_critical = st.checkbox("Show Critical", value=True)
        
        st.markdown("---")
        
        # Info
        st.info("**Data Source:** CoinGecko Pro API\n\n**Cache Duration:** 12 hours\n\n**Last Updated:** " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    
    # Fetch data
    with st.spinner("🔄 Fetching real-time data from CoinGecko..."):
        data = fetch_stablecoin_data()
    
    if not data:
        st.error("❌ Failed to fetch data. Please check your API key and try again.")
        return
    
    # Process data
    processed_data = []
    for coin in data:
        price = coin['current_price']
        deviation_pct = (price - 1.0) * 100
        status, emoji = calculate_peg_status(deviation_pct)
        
        # Apply filters
        if status == "Stable" and not show_stable:
            continue
        if status == "Minor Deviation" and not show_minor:
            continue
        if status == "Warning" and not show_warning:
            continue
        if status == "Critical" and not show_critical:
            continue
        
        processed_data.append({
            'Symbol': coin['symbol'].upper(),
            'Name': coin['name'],
            'Price': price,
            'Deviation %': deviation_pct,
            'Deviation USD': price - 1.0,
            'Status': status,
            'Emoji': emoji,
            'Market Cap': coin['market_cap'],
            'Volume 24h': coin['total_volume'],
            'High 24h': coin['high_24h'],
            'Low 24h': coin['low_24h'],
            'Change 24h %': coin.get('price_change_percentage_24h', 0),
            'Circulating Supply': coin['circulating_supply'],
            'CoinGecko ID': coin['id']
        })
    
    df = pd.DataFrame(processed_data)
    
    if df.empty:
        st.warning("⚠️ No stablecoins match your filter criteria.")
        return
    
    # Summary Statistics
    st.header("📊 Summary Statistics")
    
    col1, col2, col3, col4, col5 = st.columns(5)
    
    stable_count = len(df[df['Status'] == 'Stable'])
    minor_count = len(df[df['Status'] == 'Minor Deviation'])
    warning_count = len(df[df['Status'] == 'Warning'])
    critical_count = len(df[df['Status'] == 'Critical'])
    
    with col1:
        st.metric("🟢 Stable", stable_count)
    with col2:
        st.metric("🟡 Minor Deviation", minor_count)
    with col3:
        st.metric("🟠 Warning", warning_count)
    with col4:
        st.metric("🔴 Critical", critical_count)
    with col5:
        st.metric("📈 Total Tracked", len(df))
    
    col6, col7, col8, col9 = st.columns(4)
    
    with col6:
        st.metric("💰 Total Market Cap", format_large_number(df['Market Cap'].sum()))
    with col7:
        st.metric("📊 Total Volume 24h", format_large_number(df['Volume 24h'].sum()))
    with col8:
        st.metric("📉 Avg Deviation", f"{df['Deviation %'].abs().mean():.4f}%")
    with col9:
        st.metric("⚡ Max Deviation", f"{df['Deviation %'].abs().max():.4f}%")
    
    st.markdown("---")
    st.info("**Data Source:** CoinGecko Pro API\n\n**Cache Duration:** 12 hours\n\n**Last Updated:** " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    # Current Peg Status Overview
    st.header("🎯 Current Peg Status Overview")
    
    # Status distribution pie chart
    col1, col2 = st.columns([1, 1])
    
    with col1:
        status_counts = df['Status'].value_counts()
        fig_pie = px.pie(
            values=status_counts.values,
            names=status_counts.index,
            title="Stablecoin Status Distribution",
            color=status_counts.index,
            color_discrete_map={
                'Stable': '#00FF00',
                'Minor Deviation': '#FFFF00',
                'Warning': '#FFA500',
                'Critical': '#FF0000'
            }
        )
        fig_pie.update_traces(textposition='inside', textinfo='percent+label')
        st.plotly_chart(fig_pie, use_container_width=True)
    
    with col2:
        # Market cap distribution
        fig_market = px.pie(
            df,
            values='Market Cap',
            names='Symbol',
            title="Market Cap Distribution",
            hole=0.4
        )
        fig_market.update_traces(textposition='inside', textinfo='percent+label')
        st.plotly_chart(fig_market, use_container_width=True)
    
    st.markdown("---")
    
    # Deviation Visualization
    st.header("📈 Peg Deviation Analysis")
    
    # Bar chart of deviations
    fig_bar = go.Figure()
    
    colors = df['Emoji'].map({
        '🟢': '#00FF00',
        '🟡': '#FFFF00',
        '🟠': '#FFA500',
        '🔴': '#FF0000'
    })
    
    fig_bar.add_trace(go.Bar(
        x=df['Symbol'],
        y=df['Deviation %'],
        marker_color=colors,
        text=df['Deviation %'].apply(lambda x: f"{x:.4f}%"),
        textposition='outside',
        hovertemplate='<b>%{x}</b><br>Deviation: %{y:.4f}%<br>Price: $%{customdata:.6f}<extra></extra>',
        customdata=df['Price']
    ))
    
    fig_bar.update_layout(
        title="Peg Deviation by Stablecoin",
        xaxis_title="Stablecoin",
        yaxis_title="Deviation from $1.00 (%)",
        hovermode='x unified',
        height=500
    )
    
    # Add horizontal lines for thresholds
    fig_bar.add_hline(y=0, line_dash="dash", line_color="green", annotation_text="Perfect Peg")
    fig_bar.add_hline(y=0.1, line_dash="dot", line_color="yellow", opacity=0.5)
    fig_bar.add_hline(y=-0.1, line_dash="dot", line_color="yellow", opacity=0.5)
    fig_bar.add_hline(y=0.5, line_dash="dot", line_color="orange", opacity=0.5)
    fig_bar.add_hline(y=-0.5, line_dash="dot", line_color="orange", opacity=0.5)
    
    st.plotly_chart(fig_bar, use_container_width=True)
    
    st.markdown("---")
    
    # Detailed Table
    st.header("📋 Detailed Stablecoin Data")
    
    # Format the dataframe for display
    display_df = df.copy()
    display_df['Price'] = display_df['Price'].apply(lambda x: f"${x:.6f}")
    display_df['Deviation %'] = display_df['Deviation %'].apply(lambda x: f"{x:.4f}%")
    display_df['Deviation USD'] = display_df['Deviation USD'].apply(lambda x: f"${x:.6f}")
    display_df['Market Cap'] = display_df['Market Cap'].apply(format_large_number)
    display_df['Volume 24h'] = display_df['Volume 24h'].apply(format_large_number)
    display_df['High 24h'] = display_df['High 24h'].apply(lambda x: f"${x:.6f}")
    display_df['Low 24h'] = display_df['Low 24h'].apply(lambda x: f"${x:.6f}")
    display_df['Change 24h %'] = display_df['Change 24h %'].apply(lambda x: f"{x:.2f}%")
    display_df['Circulating Supply'] = display_df['Circulating Supply'].apply(lambda x: f"{x:,.0f}")
    
    # Add status emoji to status column
    display_df['Status'] = display_df.apply(lambda row: f"{row['Emoji']} {row['Status']}", axis=1)
    
    # Select columns to display
    display_columns = ['Symbol', 'Name', 'Price', 'Deviation %', 'Deviation USD', 
                       'Status', 'Market Cap', 'Volume 24h', 'Change 24h %']
    
    st.dataframe(
        display_df[display_columns],
        use_container_width=True,
        hide_index=True
    )
    
    st.markdown("---")
    
    # Historical Data Analysis
    st.header("📊 Historical Peg Deviation Analysis")
    
    # Select stablecoin for historical analysis
    selected_coin = st.selectbox(
        "Select Stablecoin for Historical Analysis",
        options=df['Symbol'].tolist(),
        index=0
    )
    
    if selected_coin:
        coin_id = df[df['Symbol'] == selected_coin]['CoinGecko ID'].iloc[0]
        
        with st.spinner(f"📈 Fetching {time_range}-day historical data for {selected_coin}..."):
            historical_data = fetch_historical_data(coin_id, time_range)
        
        if historical_data:
            hist_df = pd.DataFrame(historical_data)
            
            # Create tabs for different views
            tab1, tab2, tab3, tab4 = st.tabs(["📈 Price Chart", "📊 Deviation Chart", "💰 Market Cap & Volume", "📉 Statistics"])
            
            with tab1:
                # Price chart
                fig_price = go.Figure()
                
                fig_price.add_trace(go.Scatter(
                    x=hist_df['date'],
                    y=hist_df['price'],
                    mode='lines',
                    name='Price',
                    line=dict(color='blue', width=2),
                    hovertemplate='Date: %{x}<br>Price: $%{y:.6f}<extra></extra>'
                ))
                
                fig_price.add_hline(y=1.0, line_dash="dash", line_color="green", annotation_text="$1.00 Peg")
                
                fig_price.update_layout(
                    title=f"{selected_coin} Price History ({time_range} Days)",
                    xaxis_title="Date",
                    yaxis_title="Price (USD)",
                    hovermode='x unified',
                    height=500
                )
                
                st.plotly_chart(fig_price, use_container_width=True)
            
            with tab2:
                # Deviation chart
                fig_dev = go.Figure()
                
                fig_dev.add_trace(go.Scatter(
                    x=hist_df['date'],
                    y=hist_df['peg_deviation_pct'],
                    mode='lines',
                    name='Deviation %',
                    line=dict(color='red', width=2),
                    fill='tozeroy',
                    hovertemplate='Date: %{x}<br>Deviation: %{y:.4f}%<extra></extra>'
                ))
                
                fig_dev.add_hline(y=0, line_dash="dash", line_color="green", annotation_text="Perfect Peg")
                fig_dev.add_hline(y=0.1, line_dash="dot", line_color="yellow", opacity=0.5)
                fig_dev.add_hline(y=-0.1, line_dash="dot", line_color="yellow", opacity=0.5)
                
                fig_dev.update_layout(
                    title=f"{selected_coin} Peg Deviation History ({time_range} Days)",
                    xaxis_title="Date",
                    yaxis_title="Deviation from $1.00 (%)",
                    hovermode='x unified',
                    height=500
                )
                
                st.plotly_chart(fig_dev, use_container_width=True)
            
            with tab3:
                # Market cap and volume chart
                fig_market_vol = make_subplots(
                    rows=2, cols=1,
                    subplot_titles=("Market Cap", "24h Volume"),
                    vertical_spacing=0.15
                )
                
                if 'market_cap' in hist_df.columns:
                    fig_market_vol.add_trace(
                        go.Scatter(
                            x=hist_df['date'],
                            y=hist_df['market_cap'],
                            mode='lines',
                            name='Market Cap',
                            line=dict(color='purple', width=2),
                            hovertemplate='Date: %{x}<br>Market Cap: $%{y:,.0f}<extra></extra>'
                        ),
                        row=1, col=1
                    )
                
                if 'total_volume' in hist_df.columns:
                    fig_market_vol.add_trace(
                        go.Scatter(
                            x=hist_df['date'],
                            y=hist_df['total_volume'],
                            mode='lines',
                            name='Volume',
                            line=dict(color='orange', width=2),
                            hovertemplate='Date: %{x}<br>Volume: $%{y:,.0f}<extra></extra>'
                        ),
                        row=2, col=1
                    )
                
                fig_market_vol.update_layout(
                    title=f"{selected_coin} Market Metrics History ({time_range} Days)",
                    height=700,
                    hovermode='x unified'
                )
                
                st.plotly_chart(fig_market_vol, use_container_width=True)
            
            with tab4:
                # Statistics
                st.subheader(f"📊 {selected_coin} Statistical Analysis")
                
                col1, col2, col3, col4 = st.columns(4)
                
                with col1:
                    st.metric("Max Price", f"${hist_df['price'].max():.6f}")
                    st.metric("Min Price", f"${hist_df['price'].min():.6f}")
                
                with col2:
                    st.metric("Avg Price", f"${hist_df['price'].mean():.6f}")
                    st.metric("Median Price", f"${hist_df['price'].median():.6f}")
                
                with col3:
                    st.metric("Max Deviation", f"{hist_df['peg_deviation_pct'].abs().max():.4f}%")
                    st.metric("Avg Deviation", f"{hist_df['peg_deviation_pct'].abs().mean():.4f}%")
                
                with col4:
                    st.metric("Volatility (Std)", f"{hist_df['peg_deviation_pct'].std():.4f}%")
                    st.metric("Price Range", f"${hist_df['price'].max() - hist_df['price'].min():.6f}")
                
                # Days above/below peg
                st.markdown("---")
                col1, col2, col3 = st.columns(3)
                
                days_above = (hist_df['price'] > 1.0).sum()
                days_below = (hist_df['price'] < 1.0).sum()
                days_at_peg = (hist_df['price'] == 1.0).sum()
                
                with col1:
                    st.metric("📈 Days Above Peg", days_above)
                with col2:
                    st.metric("📉 Days Below Peg", days_below)
                with col3:
                    st.metric("🎯 Days At Peg", days_at_peg)
                
                # Deviation distribution
                st.markdown("---")
                st.subheader("Deviation Distribution")
                
                fig_hist = px.histogram(
                    hist_df,
                    x='peg_deviation_pct',
                    nbins=50,
                    title="Deviation Frequency Distribution",
                    labels={'peg_deviation_pct': 'Deviation (%)'},
                    color_discrete_sequence=['#636EFA']
                )
                
                fig_hist.add_vline(x=0, line_dash="dash", line_color="green", annotation_text="Perfect Peg")
                
                st.plotly_chart(fig_hist, use_container_width=True)
        else:
            st.warning(f"⚠️ No historical data available for {selected_coin}")
    
    st.markdown("---")
    
    # Market Comparison
    st.header("⚖️ Market Comparison")
    
    col1, col2 = st.columns(2)
    
    with col1:
        # Price comparison
        fig_price_compare = px.bar(
            df,
            x='Symbol',
            y='Price',
            title="Current Price Comparison",
            color='Status',
            color_discrete_map={
                'Stable': '#00FF00',
                'Minor Deviation': '#FFFF00',
                'Warning': '#FFA500',
                'Critical': '#FF0000'
            },
            text='Price'
        )
        fig_price_compare.update_traces(texttemplate='$%{text:.6f}', textposition='outside')
        fig_price_compare.add_hline(y=1.0, line_dash="dash", line_color="green")
        st.plotly_chart(fig_price_compare, use_container_width=True)
    
    with col2:
        # Volume comparison
        fig_volume = px.bar(
            df,
            x='Symbol',
            y='Volume 24h',
            title="24h Volume Comparison",
            color='Symbol',
            text='Volume 24h'
        )
        fig_volume.update_traces(texttemplate='%{text:,.0f}', textposition='outside')
        st.plotly_chart(fig_volume, use_container_width=True)
    
    # Footer
    st.markdown("---")
    st.markdown("""
        <div style='text-align: center; color: gray; padding: 20px;'>
            <p><strong>Stablecoin Peg Monitor</strong> | Powered by CoinGecko Pro API</p>
            <p>Data updates every 12 hours | Last updated: {}</p>
        </div>
    """.format(datetime.now().strftime("%Y-%m-%d %H:%M:%S")), unsafe_allow_html=True)

if __name__ == "__main__":
    main()