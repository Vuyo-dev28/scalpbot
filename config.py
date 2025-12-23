"""
Configuration file for MT5 Trading Bot
Update these settings with your MT5 account details and trading parameters.
"""

# MT5 Connection Settings
MT5_CONFIG = {
    'login': 100389694,  # Your MT5 account number
    'password': '5iEnK@Dt',  # Your MT5 password
    'server': 'MetaQuotes-Demo',  # Your broker's server name
    # Example: 'server': 'MetaQuotes-Demo' or 'ICMarkets-Demo01'
}

# MT5_CONFIG = {
#     'login': 40901570,  # Your MT5 account number
#     'password': 'Fungames@01',  # Your MT5 password
#     'server': 'Deriv-Demo',  # Your broker's server name
#     # Example: 'server': 'MetaQuotes-Demo' or 'ICMarkets-Demo01'
# }

# Trading Configuration
TRADING_CONFIG = {
    # Symbols to trade (list of trading pairs)
    # 'symbols': [
    #     'Volatility 75 Index',
    #     'Volatility 100 Index',
    #     'Volatility 10 Index',
    #     'Volatility 25 Index',
    #     'Volatility 50 Index',
    # ],

        'symbols': [
        'XAUUSD',
        # 'T100.ifx_m',
    ],
    
    # Timeframe (MT5 timeframe constants)
    # Common timeframes:
    # mt5.TIMEFRAME_M1 = 1 (1 minute)
    # mt5.TIMEFRAME_M5 = 5 (5 minutes)
    # mt5.TIMEFRAME_M15 = 15 (15 minutes)
    # mt5.TIMEFRAME_M30 = 30 (30 minutes)
    # mt5.TIMEFRAME_H1 = 16385 (1 hour)
    # mt5.TIMEFRAME_H4 = 16388 (4 hours)
    # mt5.TIMEFRAME_D1 = 16408 (1 day)
    'timeframe': 1,  # 1 minute timeframe for aggressive scalping
    
    # Number of bars to analyze (need at least 200 for 200 MA)
    'bars_count': 250,
    
    # Maximum number of open positions per symbol (reduced to prevent massive drawdowns)
    'max_positions': 5,  # Reduced from 20 to 5 to limit exposure
    
    # Risk management (conservative to prevent drawdowns)
    'risk_percent': 1.5,  # Risk 1.5% per trade (reduced from 10% to prevent massive drawdowns)
    
    # Conservative account scaling to prevent drawdowns
    'max_exposure_percent': 30.0,  # Maximum 30% of balance in open positions (reduced from 60%)
    'min_balance_buffer': 10.0,  # Increased buffer for safety
    
    # Magic number (unique identifier for bot's trades)
    'magic_number': 123456,
    
    # How often to check for signals (in seconds) - Very aggressive scalping
    'check_interval': 1,  # Check every 1 second for maximum speed (aggressive scalping)
}

# Logging Configuration
LOGGING_CONFIG = {
    'level': 'DEBUG',  # DEBUG, INFO, WARNING, ERROR - Set to DEBUG for more detailed logs
    'log_file': 'trading_bot.log',
}

