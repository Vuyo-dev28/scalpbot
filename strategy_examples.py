"""
Strategy Examples
This file contains example strategy implementations that you can use as reference
or copy into strategy.py to customize your trading bot.
"""

import MetaTrader5 as mt5
import numpy as np
from typing import Optional, Dict, Any, List
import logging

logger = logging.getLogger(__name__)


# ============================================================================
# EXAMPLE 1: Simple Moving Average Crossover Strategy
# ============================================================================
class MovingAverageCrossoverStrategy:
    """Buy when fast MA crosses above slow MA, sell when it crosses below."""
    
    def __init__(self):
        self.ma_fast = 10
        self.ma_slow = 20
        self.stop_loss_pips = 50
        self.take_profit_pips = 100
    
    def get_signal(self, symbol: str, market_data: Any, open_positions: List) -> Optional[Dict]:
        closes = market_data['close']
        
        # Calculate MAs
        ma_fast = np.convolve(closes, np.ones(self.ma_fast)/self.ma_fast, mode='valid')
        ma_slow = np.convolve(closes, np.ones(self.ma_slow)/self.ma_slow, mode='valid')
        
        if len(ma_fast) < 2 or len(ma_slow) < 2:
            return None
        
        # Check for crossover
        current_price = closes[-1]
        symbol_info = mt5.symbol_info(symbol)
        point = symbol_info.point * 10  # For 5-digit brokers
        
        # BUY: Fast MA crosses above Slow MA
        if ma_fast[-1] > ma_slow[-1] and ma_fast[-2] <= ma_slow[-2]:
            return {
                'action': 'BUY',
                'stop_loss': current_price - (self.stop_loss_pips * point),
                'take_profit': current_price + (self.take_profit_pips * point),
            }
        
        # SELL: Fast MA crosses below Slow MA
        if ma_fast[-1] < ma_slow[-1] and ma_fast[-2] >= ma_slow[-2]:
            return {
                'action': 'SELL',
                'stop_loss': current_price + (self.stop_loss_pips * point),
                'take_profit': current_price - (self.take_profit_pips * point),
            }
        
        return None


# ============================================================================
# EXAMPLE 2: Bollinger Bands Strategy
# ============================================================================
class BollingerBandsStrategy:
    """Buy when price touches lower band, sell when it touches upper band."""
    
    def __init__(self):
        self.period = 20
        self.std_dev = 2
        self.stop_loss_pips = 50
        self.take_profit_pips = 100
    
    def calculate_bollinger_bands(self, prices: np.ndarray, period: int, std_dev: float):
        """Calculate Bollinger Bands."""
        ma = np.convolve(prices, np.ones(period)/period, mode='valid')
        std = np.array([np.std(prices[i:i+period]) for i in range(len(prices)-period+1)])
        
        upper_band = ma + (std * std_dev)
        lower_band = ma - (std * std_dev)
        
        # Pad arrays
        padding = period - 1
        ma = np.concatenate([np.full(padding, np.nan), ma])
        upper_band = np.concatenate([np.full(padding, np.nan), upper_band])
        lower_band = np.concatenate([np.full(padding, np.nan), lower_band])
        
        return ma, upper_band, lower_band
    
    def get_signal(self, symbol: str, market_data: Any, open_positions: List) -> Optional[Dict]:
        closes = market_data['close']
        
        if len(closes) < self.period:
            return None
        
        ma, upper, lower = self.calculate_bollinger_bands(closes, self.period, self.std_dev)
        
        current_price = closes[-1]
        symbol_info = mt5.symbol_info(symbol)
        point = symbol_info.point * 10
        
        # BUY: Price touches or goes below lower band
        if current_price <= lower[-1]:
            return {
                'action': 'BUY',
                'stop_loss': current_price - (self.stop_loss_pips * point),
                'take_profit': current_price + (self.take_profit_pips * point),
            }
        
        # SELL: Price touches or goes above upper band
        if current_price >= upper[-1]:
            return {
                'action': 'SELL',
                'stop_loss': current_price + (self.stop_loss_pips * point),
                'take_profit': current_price - (self.take_profit_pips * point),
            }
        
        return None


# ============================================================================
# EXAMPLE 3: MACD Strategy
# ============================================================================
class MACDStrategy:
    """Buy when MACD line crosses above signal line, sell when it crosses below."""
    
    def __init__(self):
        self.fast_period = 12
        self.slow_period = 26
        self.signal_period = 9
        self.stop_loss_pips = 50
        self.take_profit_pips = 100
    
    def calculate_macd(self, prices: np.ndarray):
        """Calculate MACD indicator."""
        # Calculate EMAs
        def ema(data, period):
            ema_values = []
            multiplier = 2 / (period + 1)
            ema_values.append(np.mean(data[:period]))
            for price in data[period:]:
                ema_values.append((price * multiplier) + (ema_values[-1] * (1 - multiplier)))
            return np.array(ema_values)
        
        fast_ema = ema(prices, self.fast_period)
        slow_ema = ema(prices, self.slow_period)
        
        # Align arrays
        macd_line = fast_ema[len(fast_ema)-len(slow_ema):] - slow_ema
        
        # Calculate signal line (EMA of MACD)
        signal_line = ema(macd_line, self.signal_period)
        
        # Pad arrays
        padding = self.slow_period - 1
        macd_line = np.concatenate([np.full(padding, np.nan), macd_line])
        signal_line = np.concatenate([np.full(padding + len(macd_line) - len(signal_line) - 1, np.nan), signal_line])
        
        return macd_line, signal_line
    
    def get_signal(self, symbol: str, market_data: Any, open_positions: List) -> Optional[Dict]:
        closes = market_data['close']
        
        if len(closes) < self.slow_period + self.signal_period:
            return None
        
        macd, signal = self.calculate_macd(closes)
        
        if len(macd) < 2 or len(signal) < 2:
            return None
        
        current_price = closes[-1]
        symbol_info = mt5.symbol_info(symbol)
        point = symbol_info.point * 10
        
        # BUY: MACD crosses above signal line
        if macd[-1] > signal[-1] and macd[-2] <= signal[-2]:
            return {
                'action': 'BUY',
                'stop_loss': current_price - (self.stop_loss_pips * point),
                'take_profit': current_price + (self.take_profit_pips * point),
            }
        
        # SELL: MACD crosses below signal line
        if macd[-1] < signal[-1] and macd[-2] >= signal[-2]:
            return {
                'action': 'SELL',
                'stop_loss': current_price + (self.stop_loss_pips * point),
                'take_profit': current_price - (self.take_profit_pips * point),
            }
        
        return None


# ============================================================================
# HOW TO USE THESE EXAMPLES:
# ============================================================================
# 1. Copy the strategy class you want from this file
# 2. Replace the TradingStrategy class in strategy.py with your chosen strategy
# 3. Make sure to implement all required methods (get_signal, check_exit, calculate_position_size)
# 4. Customize the parameters and logic to match your trading style
# ============================================================================

