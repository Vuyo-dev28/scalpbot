"""
Pure Stochastic Touch Strategy with SL/TP based on 30-bar range and exit logic
SELL: %K >= 80 AND %D >= 80
BUY : %K <= 10 AND %D <= 20
Instant trigger on touch (no candle close)
"""

import MetaTrader5 as mt5
import numpy as np
from typing import Optional, Dict, Any, List
import logging
import time

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)


class TradingStrategy:
    
    def __init__(self):
        # --- STOCH SETTINGS ---
        self.stoch_k_period = 14
        self.stoch_d_period = 3
        self.stoch_slowing = 3

        # --- LEVELS (Ultra aggressive scalping - maximum frequency) ---
        self.sell_k_level = 70  # SELL: Very aggressive - lower threshold for maximum signals
        self.sell_d_level = 70  # SELL: Very aggressive - lower threshold for maximum signals
        self.buy_k_level = 30  # BUY: Very aggressive - higher threshold for maximum signals
        self.buy_d_level = 30  # BUY: Very aggressive - higher threshold for maximum signals

        # --- TRADE SETTINGS ---
        self.sl_bars = 30
        self.tp_bars = 30
        self.risk_percent = 1.5  # Risk 1.5% per trade (reduced from 10% to prevent massive drawdowns)
        
        # --- STOP LOSS & TAKE PROFIT SETTINGS (Scalping optimized) ---
        self.stop_loss_pips = 30  # Stop loss in pips - Tight for scalping, small losses
        self.take_profit_pips = 60  # Take profit in pips - Fast profits (2:1 risk/reward)
        self.use_atr_sl = True  # Use ATR-based SL if True, otherwise use fixed pips
        self.atr_period = 14  # ATR period for dynamic SL/TP
        self.atr_sl_multiplier = 3.0  # SL = ATR * multiplier - Tighter for scalping
        self.atr_tp_multiplier = 5.0  # TP = ATR * multiplier - Fast profits
        
        # --- PROFIT PROTECTION (Ultra aggressive 1-min scalping - FAST profits for maximum frequency) ---
        self.position_peak_profit = {}  # Track peak profit for each position
        self.profit_reversal_threshold = 0.50  # Close if profit drops 50% from peak (more room for scalping)
        self.min_profit_to_protect = 0.10  # Protect profits starting at R0.10 (ultra fast for scalping)
        self.min_profit_target = 0.30  # Minimum profit target - take R0.30 immediately (ultra fast scalping)
        self.quick_profit_target = 0.50  # Quick profit target - take profits at R0.50 immediately (very aggressive scalping)
        self.trailing_profit_activation = 1.0  # Start trailing stop after R1.00 profit (sooner for scalping)
        self.trailing_profit_percent = 0.40  # Trail to protect 40% of peak profit (more room for scalping)
        
        # --- LOSS MANAGEMENT (TIGHTENED to prevent massive drawdowns) ---
        # Risk/Reward: Fast profits (R0.50-R1), small losses (R1-R2 max)
        self.max_loss_before_exit = -5.0  # Exit if loss exceeds R5 (reduced from R20)
        self.loss_reversal_threshold = -3.0  # Exit if loss reaches R3 (reduced from R20, quick cut)
        self.breakeven_activation = 0.50  # Move to breakeven once profit hits R0.50 (faster protection)

    # -------------------------
    # STOCHASTIC CALCULATION
    # -------------------------
    def calculate_stochastic(self, high: np.ndarray, low: np.ndarray, close: np.ndarray) -> tuple:
        if len(close) < self.stoch_k_period:
            return np.full(len(close), np.nan), np.full(len(close), np.nan)

        k_raw = []
        for i in range(self.stoch_k_period - 1, len(close)):
            hh = np.max(high[i - self.stoch_k_period + 1:i + 1])
            ll = np.min(low[i - self.stoch_k_period + 1:i + 1])
            k_raw.append(50.0 if hh == ll else 100 * (close[i] - ll) / (hh - ll))

        k_raw = np.array(k_raw)
        k_slow = np.convolve(k_raw, np.ones(self.stoch_slowing) / self.stoch_slowing, mode="valid")
        d = np.convolve(k_slow, np.ones(self.stoch_d_period) / self.stoch_d_period, mode="valid")

        k_pad = self.stoch_k_period - 1 + self.stoch_slowing - 1
        d_pad = k_pad + self.stoch_d_period - 1

        k_final = np.concatenate([np.full(k_pad, np.nan), k_slow])
        d_final = np.concatenate([np.full(d_pad, np.nan), d])

        k_final = np.pad(k_final, (0, len(close) - len(k_final)), constant_values=np.nan)
        d_final = np.pad(d_final, (0, len(close) - len(d_final)), constant_values=np.nan)

        return k_final, d_final

    # -------------------------
    # ATR CALCULATION (for dynamic SL/TP)
    # -------------------------
    def calculate_atr(self, high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int = 14) -> np.ndarray:
        """Calculate Average True Range (ATR) for dynamic stop loss."""
        if len(close) < period + 1:
            return np.full(len(close), np.nan)
        
        tr_list = []
        for i in range(1, len(close)):
            tr = max(
                high[i] - low[i],
                abs(high[i] - close[i-1]),
                abs(low[i] - close[i-1])
            )
            tr_list.append(tr)
        
        tr_array = np.array(tr_list)
        atr = np.full(len(close), np.nan)
        
        # Calculate ATR using simple moving average of TR
        for i in range(period, len(tr_array) + 1):
            atr[i] = np.mean(tr_array[i-period:i])
        
        return atr
    
    # -------------------------
    # CALCULATE SL/TP LEVELS
    # -------------------------
    def calculate_sl_tp(self, symbol: str, price: float, order_type: str, 
                       market_data: Dict[str, np.ndarray]) -> tuple:
        """
        Calculate Stop Loss and Take Profit levels.
        
        Args:
            symbol: Trading symbol
            price: Entry price
            order_type: 'BUY' or 'SELL'
            market_data: Market data dictionary with high, low, close arrays
            
        Returns:
            Tuple of (stop_loss_price, take_profit_price)
        """
        try:
            import MetaTrader5 as mt5
            
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info is None:
                # Fallback to fixed pips
                if order_type == 'BUY':
                    return price - (self.stop_loss_pips * 0.01), price + (self.take_profit_pips * 0.01)
                else:
                    return price + (self.stop_loss_pips * 0.01), price - (self.take_profit_pips * 0.01)
            
            point = symbol_info.point
            digits = symbol_info.digits
            
            # Calculate pip multiplier
            if digits == 2 or digits == 3:
                pip_multiplier = 10
            elif digits == 5:
                pip_multiplier = 10
            else:
                pip_multiplier = 1
            
            pip_size = point * pip_multiplier
            
            # Use ATR-based SL/TP if enabled and data available
            if self.use_atr_sl and 'high' in market_data and 'low' in market_data and 'close' in market_data:
                highs = market_data['high']
                lows = market_data['low']
                closes = market_data['close']
                
                if len(closes) >= self.atr_period + 1:
                    atr = self.calculate_atr(highs, lows, closes, self.atr_period)
                    current_atr = atr[-1]
                    
                    if not np.isnan(current_atr) and current_atr > 0:
                        sl_distance = current_atr * self.atr_sl_multiplier
                        tp_distance = current_atr * self.atr_tp_multiplier
                        
                        if order_type == 'BUY':
                            sl_price = price - sl_distance
                            tp_price = price + tp_distance
                        else:  # SELL
                            sl_price = price + sl_distance
                            tp_price = price - tp_distance
                        
                        # Round to symbol's precision
                        sl_price = round(sl_price / point) * point
                        tp_price = round(tp_price / point) * point
                        
                        logger.debug(f"ATR-based SL/TP for {symbol}: ATR={current_atr:.5f}, SL={sl_price:.5f}, TP={tp_price:.5f}")
                        return sl_price, tp_price
            
            # Fallback to fixed pips
            sl_distance = self.stop_loss_pips * pip_size
            tp_distance = self.take_profit_pips * pip_size
            
            if order_type == 'BUY':
                sl_price = price - sl_distance
                tp_price = price + tp_distance
            else:  # SELL
                sl_price = price + sl_distance
                tp_price = price - tp_distance
            
            # Round to symbol's precision
            sl_price = round(sl_price / point) * point
            tp_price = round(tp_price / point) * point
            
            # Ensure SL/TP meet broker's minimum distance requirements
            min_stop_level = symbol_info.trade_stops_level * point
            if abs(price - sl_price) < min_stop_level:
                # Adjust SL to meet minimum distance
                if order_type == 'BUY':
                    sl_price = price - min_stop_level
                else:
                    sl_price = price + min_stop_level
                sl_price = round(sl_price / point) * point
            
            if abs(tp_price - price) < min_stop_level:
                # Adjust TP to meet minimum distance
                if order_type == 'BUY':
                    tp_price = price + min_stop_level
                else:
                    tp_price = price - min_stop_level
                tp_price = round(tp_price / point) * point
            
            return sl_price, tp_price
            
        except Exception as e:
            logger.error(f"Error calculating SL/TP for {symbol}: {e}")
            # Fallback to fixed pips
            if order_type == 'BUY':
                return price - (self.stop_loss_pips * 0.01), price + (self.take_profit_pips * 0.01)
            else:
                return price + (self.stop_loss_pips * 0.01), price - (self.take_profit_pips * 0.01)
    
    # -------------------------
    # SIGNAL GENERATION
    # -------------------------
    def get_signal(self, symbol: str, market_data: Dict[str, np.ndarray], open_positions: List) -> Optional[Dict[str, Any]]:
        try:
            closes = market_data["close"]
            highs = market_data["high"]
            lows = market_data["low"]

            stoch_k, stoch_d = self.calculate_stochastic(highs, lows, closes)
            if len(stoch_k) < 2:
                return None
            
            current_k = stoch_k[-1]
            current_d = stoch_d[-1]
            if np.isnan(current_k) or np.isnan(current_d):
                return None

            # Entry conditions - Ultra aggressive scalping (OR logic for more trades)
            # SELL: %K >= 75 OR %D >= 65 (easier entry)
            # BUY: %K <= 25 OR %D <= 25 (easier entry)
            buy_signal = (current_k <= self.buy_k_level) or (current_d <= self.buy_d_level)
            sell_signal = (current_k >= self.sell_k_level) or (current_d >= self.sell_d_level)
            
            # Removed momentum filter for maximum trade frequency
            # Trade on any stochastic extreme, regardless of momentum direction

            logger.info(f"{symbol} | K:{current_k:.1f} D:{current_d:.1f} | BUY:{buy_signal} SELL:{sell_signal}")

            price = closes[-1]

            if sell_signal:
                # No SL/TP - positions managed automatically by check_exit()
                return {
                    "action": "SELL",
                    "risk_percent": float(self.risk_percent),
                    "comment": "STOCH_TOUCH_SELL",
                }

            if buy_signal:
                # No SL/TP - positions managed automatically by check_exit()
                return {
                    "action": "BUY",
                    "risk_percent": float(self.risk_percent),
                    "comment": "STOCH_TOUCH_BUY",
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Signal error: {e}")
            return None
    
    # -------------------------
    # POSITION SIZE
    # -------------------------
    def calculate_position_size(self, symbol: str, risk_percent: float, account_balance: float = None, stop_loss_pips: float = None, current_exposure: float = 0.0) -> float:
        """
        Calculate position size based on account balance and risk percentage.
        For small accounts, uses minimum lot size if calculated size is too small.
        
        Args:
            symbol: Trading symbol
            risk_percent: Risk percentage per trade (e.g., 1.0 = 1%)
            account_balance: Account balance (if None, uses fixed 0.01)
            stop_loss_pips: Stop loss in pips (optional, for more accurate sizing)
            current_exposure: Current total exposure in margin (optional)
            
        Returns:
            Position size in lots
        """
        # Fixed lot size for gold/XAUUSD
        if 'XAU' in symbol.upper() or 'GOLD' in symbol.upper():
            logger.debug(f"Using fixed 0.01 lot size for gold: {symbol}")
            return 0.01
        
        # If no account balance provided, use fixed minimum lot size
        if account_balance is None:
            return 0.01  # Default minimum
        
        try:
            import MetaTrader5 as mt5
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info is None:
                logger.warning(f"Cannot get symbol info for {symbol}, using default 0.01")
                return 0.01
            
            # Get account info for leverage
            account_info = mt5.account_info()
            if account_info is None:
                logger.warning("Cannot get account info, using default 0.01")
                return 0.01
            
            leverage = account_info.leverage if account_info.leverage > 0 else 1
            balance = account_balance
            
            # Calculate risk amount in account currency
            risk_amount = balance * (risk_percent / 100.0)
            
            # Use a default stop loss if not provided (conservative estimate)
            # For volatility indices, use a wider stop (100 pips for more conservative sizing)
            if stop_loss_pips is None:
                if 'Volatility' in symbol:
                    stop_loss_pips = 100  # More conservative for volatility indices (reduces lot size)
                else:
                    stop_loss_pips = 20  # Default for forex
            
            # Get contract size and tick value
            contract_size = symbol_info.trade_contract_size
            tick_size = symbol_info.trade_tick_size
            tick_value = symbol_info.trade_tick_value
            
            # Calculate pip value
            point = symbol_info.point
            pip_multiplier = 10 if symbol_info.digits == 2 else (10 if symbol_info.digits in [3, 5] else 1)
            pip_size = point * pip_multiplier
            
            # Calculate lot size based on risk
            # Risk = (Lot Size × Contract Size × Pip Value × Stop Loss Pips) / Leverage
            # Lot Size = (Risk × Leverage) / (Contract Size × Pip Value × Stop Loss Pips)
            
            if tick_value > 0 and pip_size > 0:
                pip_value_per_lot = (tick_value / tick_size) * pip_size * contract_size
                if pip_value_per_lot > 0:
                    lot_size = (risk_amount * leverage) / (pip_value_per_lot * stop_loss_pips)
                else:
                    # Fallback calculation
                    lot_size = risk_amount / (stop_loss_pips * 10)  # Rough estimate
            else:
                # Fallback: assume $1 per pip per lot for most symbols
                lot_size = risk_amount / (stop_loss_pips * 1.0)
            
            # Get minimum and maximum lot sizes
            min_lot = symbol_info.volume_min
            max_lot = symbol_info.volume_max
            lot_step = symbol_info.volume_step
            
            # Round to lot step
            if lot_step > 0:
                lot_size = round(lot_size / lot_step) * lot_step
            
            # Ensure within bounds
            lot_size = max(min_lot, min(lot_size, max_lot))
            
            # For volatility indices, add margin and exposure-based constraint FIRST
            # These instruments require very high margin, so we need to be very conservative
            # Apply this BEFORE the min_lot check to prevent oversized positions
            if 'Volatility' in symbol:
                # Get available margin and calculate max lot size based on margin
                free_margin = account_info.margin_free
                balance = account_info.balance
                tick = mt5.symbol_info_tick(symbol)
                
                if tick:
                    # Calculate margin required per lot
                    margin_per_lot = mt5.order_calc_margin(
                        mt5.ORDER_TYPE_BUY,
                        symbol,
                        1.0,  # 1 lot
                        tick.ask
                    )
                    
                    if margin_per_lot and margin_per_lot > 0:
                        # Get current total exposure (need to calculate this)
                        # For now, use a conservative approach: use exposure limit
                        max_exposure_percent = 40.0  # Default, can be overridden by config
                        try:
                            # Try to get from config if available
                            from config import TRADING_CONFIG
                            max_exposure_percent = TRADING_CONFIG.get('max_exposure_percent', 40.0)
                        except:
                            pass
                        
                        # Calculate available exposure (max exposure - current exposure)
                        max_exposure = balance * (max_exposure_percent / 100.0)
                        remaining_exposure = max(0, max_exposure - current_exposure)
                        # Use 80% of remaining exposure for this trade (conservative)
                        available_exposure = remaining_exposure * 0.8
                        
                        # Also check free margin (use 30% of free margin, very conservative)
                        max_margin_for_trade = min(free_margin * 0.3, available_exposure)
                        max_lot_by_margin = max_margin_for_trade / margin_per_lot
                        
                        # Use the smaller of: risk-based size or margin/exposure-based size
                        lot_size = min(lot_size, max_lot_by_margin)
                        logger.debug(f"Volatility index {symbol}: Risk-based lot={lot_size:.3f}, Max by margin/exposure={max_lot_by_margin:.3f}, Using={lot_size:.3f}")
            
            # For very small accounts, ensure we use at least minimum lot
            # But log a warning if risk is higher than intended
            if lot_size < min_lot:
                logger.warning(f"⚠️ Calculated lot size {lot_size:.3f} is below minimum {min_lot:.3f} for {symbol}. Using minimum.")
                logger.warning(f"   This means actual risk will be higher than {risk_percent}%")
                lot_size = min_lot
            
            # Final safety check: ensure lot size doesn't exceed maximum
            lot_size = min(lot_size, max_lot)
            
            return round(lot_size, 3)  # Round to 3 decimal places for micro lots
            
        except Exception as e:
            logger.error(f"Error calculating position size: {e}")
            return 0.01  # Safe fallback

    # -------------------------
    # CHECK EXIT  ✅ FIXED
    # -------------------------
    def check_exit(self, position, market_data) -> bool:
        closes = market_data["close"]
        highs = market_data["high"]
        lows = market_data["low"]

        price = closes[-1]
        current_profit = position.profit
        ticket = position.ticket

        # Note: SL/TP removed - all exits managed by strategy logic below

        # Calculate Stochastic first to check if conditions are still favorable
        stoch_k, stoch_d = self.calculate_stochastic(highs, lows, closes)
        if len(stoch_k) < 2 or len(stoch_d) < 2:
            return False
        
        current_k = stoch_k[-1]
        current_d = stoch_d[-1]
        
        if np.isnan(current_k) or np.isnan(current_d):
            return False

        # Check if Stochastic has reversed to opposite extreme - exit immediately
        if position.type == mt5.ORDER_TYPE_BUY:
            # BUY position: Exit if Stochastic reaches SELL levels (opposite extreme)
            if current_k >= self.sell_k_level and current_d >= self.sell_d_level:
                logger.info(f"🔄 Stochastic Reversal: Closing BUY position {ticket} - K:{current_k:.1f} >= {self.sell_k_level}, D:{current_d:.1f} >= {self.sell_d_level}")
                return True
            # Check if Stochastic is still favorable for BUY (still oversold or moving favorably)
            stoch_still_favorable = (current_k <= self.buy_k_level) and (current_d <= self.buy_d_level)
        elif position.type == mt5.ORDER_TYPE_SELL:
            # SELL position: Exit if Stochastic reaches BUY levels (opposite extreme)
            if current_k <= self.buy_k_level and current_d <= self.buy_d_level:
                logger.info(f"🔄 Stochastic Reversal: Closing SELL position {ticket} - K:{current_k:.1f} <= {self.buy_k_level}, D:{current_d:.1f} <= {self.buy_d_level}")
                return True
            # Check if Stochastic is still favorable for SELL (still overbought or moving favorably)
            stoch_still_favorable = (current_k >= self.sell_k_level) and (current_d >= self.sell_d_level)
        else:
            stoch_still_favorable = False

        # --- LOSS MANAGEMENT: Always exit large losses regardless of Stochastic ---
        if current_profit <= self.max_loss_before_exit:
            logger.warning(f"🛑 Max Loss Exit: Closing position {ticket} - Loss: R{current_profit:.2f} exceeds limit R{self.max_loss_before_exit:.2f}")
            return True
        
        if current_profit <= self.loss_reversal_threshold:
            logger.warning(f"🛑 Loss Threshold: Closing position {ticket} - Loss: R{current_profit:.2f} reached threshold R{self.loss_reversal_threshold:.2f}")
            return True
        
        # --- PROFIT PROTECTION: Let winners run if Stochastic is still favorable ---
        # Track peak profit for this position
        if ticket not in self.position_peak_profit:
            self.position_peak_profit[ticket] = current_profit
        else:
            # Update peak if current profit is higher
            if current_profit > self.position_peak_profit[ticket]:
                self.position_peak_profit[ticket] = current_profit
        
        peak_profit = self.position_peak_profit[ticket]
        
        # Exit if profit reversed to loss (always protect against turning profits into losses)
        if peak_profit > 0 and current_profit < 0:
            logger.warning(f"⚠️ Position {ticket} reversed from profit (R{peak_profit:.2f}) to loss (R{current_profit:.2f}) - Closing!")
            return True
        
        # If Stochastic is still favorable, hold the trade longer - only exit on very large profits or losses
        if stoch_still_favorable:
            # Hold longer: Only exit on very large profits or if profit drops significantly
            # 1. Exit on very large profits (let it run but protect huge gains)
            if current_profit >= self.quick_profit_target * 2:  # Double the quick profit target
                logger.info(f"💰 Large Profit (Stoch Favorable): Closing position {ticket} at R{current_profit:.2f} (Target: R{self.quick_profit_target * 2:.2f})")
                return True
            
            # 2. Protect very large profits if they drop significantly
            if peak_profit >= self.trailing_profit_activation * 2:
                protected_profit = peak_profit * (1 - self.trailing_profit_percent)
                if current_profit < protected_profit:
                    logger.info(f"📈 Trailing Stop (Stoch Favorable): Closing position {ticket} - Peak: R{peak_profit:.2f}, Protected: R{protected_profit:.2f}, Current: R{current_profit:.2f}")
                    return True
            
            # 3. If profit drops by more than 50% from peak, exit (more lenient than normal)
            if peak_profit >= self.min_profit_to_protect:
                profit_drop_percent = ((peak_profit - current_profit) / peak_profit) * 100 if peak_profit > 0 else 0
                if profit_drop_percent >= 50.0 and current_profit > 0:  # 50% drop threshold (more lenient)
                    logger.info(f"🛡️ Profit Drop (Stoch Favorable): Closing position {ticket} - Peak: R{peak_profit:.2f}, Current: R{current_profit:.2f}, Drop: {profit_drop_percent:.1f}%")
                    return True
            
            # 4. Hold the trade - don't exit on small profits if Stochastic is still favorable
            logger.debug(f"⏳ Holding position {ticket} - Stochastic still favorable (K:{current_k:.1f}, D:{current_d:.1f}), Profit: R{current_profit:.2f}")
            return False
        
        # If Stochastic is NOT favorable (neutral or reversing), use aggressive profit-taking
        # Strategy: Take profits quickly when conditions are no longer favorable (ULTRA FAST SCALPING)
        if current_profit >= self.quick_profit_target:
            logger.info(f"💰 Quick Profit (Stoch Not Favorable): Closing position {ticket} at R{current_profit:.2f} (Target: R{self.quick_profit_target:.2f})")
            return True
        
        if current_profit >= self.min_profit_target:
            logger.info(f"💰 Minimum Profit Target (Stoch Not Favorable): Closing position {ticket} at R{current_profit:.2f} (Target: R{self.min_profit_target:.2f})")
            return True
        
        # ULTRA AGGRESSIVE: Take any profit above R0.10 immediately for maximum frequency scalping
        if current_profit >= 0.10:
            logger.info(f"⚡ Fast Scalp Profit: Closing position {ticket} at R{current_profit:.2f} (Ultra fast scalping)")
            return True
        
        # Protect profits more aggressively when Stochastic is not favorable
        if peak_profit >= self.min_profit_to_protect:
            profit_drop = peak_profit - current_profit
            profit_drop_percent = (profit_drop / peak_profit) * 100 if peak_profit > 0 else 0
            
            # Close if profit has dropped by threshold percentage from peak
            threshold_percent = self.profit_reversal_threshold * 100
            if profit_drop_percent >= threshold_percent and current_profit > 0:
                logger.info(f"🛡️ Profit Protection (Stoch Not Favorable): Closing position {ticket} - Peak: R{peak_profit:.2f}, Current: R{current_profit:.2f}, Drop: {profit_drop_percent:.1f}%")
                return True
            
            # Trailing stop: Once profit exceeds activation level, protect a percentage
            if peak_profit >= self.trailing_profit_activation:
                protected_profit = peak_profit * (1 - self.trailing_profit_percent)
                if current_profit < protected_profit:
                    logger.info(f"📈 Trailing Stop (Stoch Not Favorable): Closing position {ticket} - Peak: R{peak_profit:.2f}, Protected: R{protected_profit:.2f}, Current: R{current_profit:.2f}")
                    return True
            
            # Close if profit drops below R1 after being higher
            if peak_profit >= 2.0 and current_profit < 1.0:
                logger.info(f"💰 Profit Drop Protection: Closing position {ticket} - Peak: R{peak_profit:.2f}, Current: R{current_profit:.2f} (dropped below R1)")
                return True
        
        # Breakeven protection
        if peak_profit >= self.breakeven_activation and current_profit < 0:
            logger.warning(f"🔄 Breakeven Protection: Closing position {ticket} - Was profitable (R{peak_profit:.2f}), now at loss (R{current_profit:.2f})")
            return True

        return False


# -------------------------
# MAIN LOOP
# -------------------------
if __name__ == "__main__":

    if not mt5.initialize():
        logger.error("MT5 initialization failed")
        quit()

    symbol = "XAUUSD.ifx"
    mt5.symbol_select(symbol, True)

    strategy = TradingStrategy()
    max_positions = 1

    while True:
        try:
            rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M1, 0, 100)
            if rates is None or len(rates) < 50:  # Ensure enough data
                logger.warning(f"Insufficient data for {symbol}")
                time.sleep(1)
                continue

            market_data = {
                "close": np.array([r[4] for r in rates]),
                "high": np.array([r[2] for r in rates]),
                "low": np.array([r[3] for r in rates]),
            }

            positions = mt5.positions_get(symbol=symbol)
            open_positions = positions if positions else []

            signal = strategy.get_signal(symbol, market_data, open_positions)
            if signal and len(open_positions) < max_positions:
                logger.info(f"Signal generated: {signal}")
                # ORDER SEND LOGIC HERE

            for pos in open_positions:
                # FIXED: Only pass 2 arguments (position and market_data)
                if strategy.check_exit(pos, market_data):
                    logger.info(f"Close position ticket: {pos.ticket}")
                    # CLOSE ORDER LOGIC HERE
                    
        except Exception as e:
            logger.error(f"Error processing {symbol}: {e}")
            time.sleep(1)
            
        time.sleep(1)