# MT5 Automated Trading Bot

An automated trading bot for MetaTrader 5 that executes trades based on your custom trading strategy.

## Features

- ✅ Automatic connection to MT5 terminal
- ✅ Customizable trading strategy
- ✅ Risk management with position sizing
- ✅ Stop loss and take profit automation
- ✅ Multiple symbol support
- ✅ Real-time trade execution
- ✅ Comprehensive logging

## Prerequisites

1. **MetaTrader 5 Terminal**: Download and install MT5 from [MetaQuotes](https://www.metatrader5.com/)
2. **Python 3.7+**: Make sure Python is installed on your system
3. **MT5 Account**: You need a demo or live MT5 trading account

## Installation

1. **Clone or download this repository**

2. **Install Python dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure your MT5 credentials**:
   - Open `config.py`
   - Update `MT5_CONFIG` with your account details:
     ```python
     MT5_CONFIG = {
         'login': YOUR_ACCOUNT_NUMBER,
         'password': 'YOUR_PASSWORD',
         'server': 'YOUR_BROKER_SERVER',
     }
     ```

4. **Configure trading parameters**:
   - Update `TRADING_CONFIG` in `config.py`:
     - Set your trading symbols
     - Choose your timeframe
     - Set risk percentage
     - Adjust other parameters as needed

## Customizing Your Strategy

The bot uses a strategy template located in `strategy.py`. To implement your trading strategy:

1. **Open `strategy.py`**

2. **Modify the `get_signal()` method**:
   - This method should contain your entry logic
   - It should return a dictionary with:
     - `'action'`: 'BUY', 'SELL', or 'CLOSE'
     - `'stop_loss'`: Stop loss price (optional)
     - `'take_profit'`: Take profit price (optional)
     - `'risk_percent'`: Risk percentage for this trade (optional)
     - `'comment'`: Trade comment (optional)

3. **Modify the `check_exit()` method**:
   - This method contains your exit logic
   - Return `True` to close a position, `False` to keep it open

4. **Adjust strategy parameters** in `__init__()`:
   - Add your custom indicators
   - Set your strategy-specific parameters

### Example Strategy

The included example uses:
- **RSI (Relative Strength Index)** for overbought/oversold conditions
- **Moving Average Crossover** for trend confirmation
- **BUY Signal**: RSI < 30 AND Fast MA crosses above Slow MA
- **SELL Signal**: RSI > 70 AND Fast MA crosses below Slow MA

## Usage

1. **Make sure MT5 terminal is running** and logged into your account

2. **Run the trading bot**:
   ```bash
   python mt5_trading_bot.py
   ```

3. **Monitor the bot**:
   - The bot will log all activities to `trading_bot.log`
   - Check the console output for real-time updates
   - Monitor your MT5 terminal for executed trades

4. **Stop the bot**:
   - Press `Ctrl+C` to stop the bot gracefully

## Configuration Options

### MT5_CONFIG
- `login`: Your MT5 account number
- `password`: Your MT5 account password
- `server`: Your broker's server name

### TRADING_CONFIG
- `symbols`: List of trading symbols (e.g., ['EURUSD', 'GBPUSD'])
- `timeframe`: MT5 timeframe constant (see config.py for options)
- `bars_count`: Number of historical bars to analyze
- `max_positions`: Maximum open positions per symbol
- `risk_percent`: Risk percentage per trade (default: 2%)
- `magic_number`: Unique identifier for bot's trades
- `check_interval`: How often to check for signals (in seconds)

## Risk Management

The bot includes built-in risk management:

- **Position Sizing**: Automatically calculates lot size based on risk percentage
- **Stop Loss**: Set stop loss levels for each trade
- **Take Profit**: Set take profit targets
- **Max Positions**: Limit number of concurrent positions

**IMPORTANT**: Always test your strategy on a demo account first!

## Logging

The bot creates a log file (`trading_bot.log`) that contains:
- Connection status
- Trade executions
- Errors and warnings
- Strategy signals

## Troubleshooting

### Connection Issues
- Ensure MT5 terminal is running
- Verify your account credentials in `config.py`
- Check that your broker allows automated trading
- Make sure the server name is correct

### No Trades Executed
- Check your strategy logic in `strategy.py`
- Verify market data is being received (check logs)
- Ensure you have sufficient account balance
- Check that symbols are available for trading

### Import Errors
- Make sure all dependencies are installed: `pip install -r requirements.txt`
- Verify Python version is 3.7 or higher

## Safety Tips

1. **Start with Demo Account**: Always test on a demo account first
2. **Small Position Sizes**: Start with minimum lot sizes
3. **Monitor Closely**: Don't leave the bot unattended initially
4. **Backtest First**: Test your strategy logic before live trading
5. **Risk Management**: Never risk more than you can afford to lose

## File Structure

```
.
├── mt5_trading_bot.py    # Main bot file
├── strategy.py           # Your trading strategy (customize this)
├── config.py            # Configuration settings
├── requirements.txt     # Python dependencies
├── README.md           # This file
└── trading_bot.log     # Log file (created when bot runs)
```

## Support

For issues or questions:
1. Check the log file for error messages
2. Verify your MT5 connection
3. Review your strategy logic
4. Ensure all configuration is correct

## License

This is a template for educational purposes. Use at your own risk.

## Disclaimer

Trading involves substantial risk of loss. This bot is provided as-is for educational purposes. Always test thoroughly on a demo account before using real money. The authors are not responsible for any financial losses.

