"""
MT5 Automated Trading Bot
This bot connects to MetaTrader 5 and executes trades based on your custom strategy.
"""

import MetaTrader5 as mt5
import time
import logging
from datetime import datetime
from typing import Optional, Dict, Any
from strategy import TradingStrategy
from config import MT5_CONFIG, TRADING_CONFIG
from supabase_client import SupabaseTradeLogger

# Configure logging
from config import LOGGING_CONFIG
logging.basicConfig(
    level=getattr(logging, LOGGING_CONFIG.get('level', 'INFO')),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOGGING_CONFIG.get('log_file', 'trading_bot.log')),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class MT5TradingBot:
    """Main trading bot class that handles MT5 connection and trade execution."""
    
    def __init__(self):
        self.strategy = TradingStrategy()
        self.is_connected = False
        self.account_info = None
        self.supabase_logger = SupabaseTradeLogger()  # Initialize Supabase logger
        
        # Loss streak tracking (for logging only, no cooldown)
        self.consecutive_losses = 0
        
        # Trailing stop loss tracking
        self.position_high_profit = {}  # Track highest profit for each position ticket
        self.position_high_price = {}  # Track highest price reached for BUY positions
        self.position_low_price = {}  # Track lowest price reached for SELL positions
        self.profit_protection_buffer = 0.05  # Protect profit: if peak is $0.50, ensure it closes before $0.45 ($0.05 buffer)
        self.min_profit_to_trail = 0.0  # Activate trailing stop immediately when profit > 0
        
        # Trade spacing - prevent trades too close together (reduced for frequent scalping)
        self.last_trade_time = {}  # Track last trade time per symbol {symbol: timestamp}
        self.trade_cooldown_seconds = 10  # Minimum seconds between trades on same symbol (10 seconds for frequent scalping)
        
        # Drawdown management - TIGHTENED to prevent massive drawdowns
        self.initial_balance = None  # Track starting balance
        self.peak_equity = None  # Track highest equity reached
        self.max_drawdown_percent = 5.0  # Stop trading if account drops 5% from peak (reduced from 10%)
        self.daily_loss_limit = 20.0  # Stop trading if daily loss exceeds R20 (reduced from R50)
        self.daily_pnl = 0.0  # Track daily P&L
        self.last_reset_date = None  # Track when daily P&L was last reset
        self.trading_paused = False  # Flag to pause trading during drawdown
        
        # Manual position closure tracking
        self.last_manual_check_time = 0  # Track last time we checked for manually closed positions
        self.manual_check_interval = 5  # Check every 5 seconds for manually closed positions
        
    def connect(self) -> bool:
        """Connect to MT5 terminal."""
        try:
            logger.info("=" * 60)
            logger.info("Attempting to connect to MT5...")
            logger.info(" IMPORTANT: MetaTrader 5 terminal MUST be running!")
            logger.info("=" * 60)
            
            # Try to initialize (this may hang if MT5 terminal is not running)
            logger.info("Calling mt5.initialize()...")
            logger.info("(If this hangs, MT5 terminal is not running - press Ctrl+C and start MT5)")
            
            initialized = mt5.initialize()
            
            if not initialized:
                error = mt5.last_error()
                logger.error(f"MT5 initialization failed: {error}")
                logger.error("")
                logger.error("TROUBLESHOOTING:")
                logger.error("  1. ✅ Make sure MetaTrader 5 terminal is running")
                logger.error("  2. ✅ Make sure you're logged into your MT5 account in the terminal")
                logger.error("  3. ✅ Check if MT5 terminal is installed")
                logger.error("  4. ✅ Try restarting MT5 terminal")
                return False
            
            logger.info("✅ MT5 initialized successfully")
            
            # Check if credentials are configured
            if (MT5_CONFIG['login'] == 12345678 or 
                MT5_CONFIG['password'] == 'your_password_here' or 
                MT5_CONFIG['server'] == 'YourBroker-Server'):
                logger.error("Please configure your MT5 credentials in config.py")
                logger.error("You need to set: login, password, and server")
                mt5.shutdown()
                return False
            
            # Check current account (if any)
            current_account = mt5.account_info()
            if current_account:
                logger.info(f"Current MT5 account: {current_account.login} on server {current_account.server}")
                
                # Check if we're already on the correct account
                if (current_account.login == MT5_CONFIG['login'] and 
                    current_account.server == MT5_CONFIG['server']):
                    logger.info("✅ Already logged into the correct account from config.py")
                    self.account_info = current_account
                else:
                    logger.info(f"Switching to account {MT5_CONFIG['login']} on {MT5_CONFIG['server']}...")
                    # Need to login to the correct account
                    # Note: MT5 Python API doesn't support logout, so we just login
                    # The login will switch to the specified account
                    authorized = mt5.login(
                        login=MT5_CONFIG['login'],
                        password=MT5_CONFIG['password'],
                        server=MT5_CONFIG['server']
                    )
                    
                    if not authorized:
                        error = mt5.last_error()
                        logger.error(f"MT5 login failed: {error}")
                        logger.error(f"Attempted to login: Account {MT5_CONFIG['login']} on {MT5_CONFIG['server']}")
                        logger.error("Please check your credentials in config.py")
                        mt5.shutdown()
                        return False
                    
                    # Get account info after login
                    self.account_info = mt5.account_info()
                    if self.account_info is None:
                        logger.error("Failed to get account info after login")
                        mt5.shutdown()
                        return False
            else:
                # Not logged in, login with credentials
                logger.info("Not logged into MT5 terminal, attempting to login with credentials from config.py...")
                
                authorized = mt5.login(
                    login=MT5_CONFIG['login'],
                    password=MT5_CONFIG['password'],
                    server=MT5_CONFIG['server']
                )
                
                if not authorized:
                    error = mt5.last_error()
                    logger.error(f"MT5 login failed: {error}")
                    logger.error(f"Attempted to login: Account {MT5_CONFIG['login']} on {MT5_CONFIG['server']}")
                    logger.error("Please check your credentials in config.py")
                    mt5.shutdown()
                    return False
                
                # Get account info after login
                self.account_info = mt5.account_info()
                if self.account_info is None:
                    logger.error("Failed to get account info after login")
                    mt5.shutdown()
                    return False
            
            # Verify we're on the correct account
            if self.account_info.login != MT5_CONFIG['login']:
                logger.error(f"⚠️  WARNING: Connected to account {self.account_info.login} but config specifies {MT5_CONFIG['login']}")
                logger.error("This may cause issues. Please verify your credentials in config.py")
            else:
                logger.info(f"✅ Verified: Connected to correct account {self.account_info.login}")
            
            self.is_connected = True
            logger.info(f"Successfully connected to MT5")
            logger.info(f"Account: {self.account_info.login}, Server: {self.account_info.server}")
            logger.info(f"Balance: {self.account_info.balance}, Equity: {self.account_info.equity}")
            return True
            
        except Exception as e:
            logger.error(f"Connection error: {e}")
            return False
    
    def disconnect(self):
        """Disconnect from MT5 terminal."""
        if self.is_connected:
            mt5.shutdown()
            self.is_connected = False
            logger.info("Disconnected from MT5")
    
    def get_market_data(self, symbol: str, timeframe: int, count: int = 100):
        """Get market data (candles) for a symbol and convert to dictionary format."""
        try:
            import numpy as np
            rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
            if rates is None or len(rates) == 0:
                logger.warning(f"No data received for {symbol}")
                return None
            
            # Convert raw MT5 rates to dictionary format with numpy arrays
            # MT5 rates structure: [time, open, high, low, close, tick_volume, spread, real_volume]
            market_data = {
                "time": np.array([r[0] for r in rates]),
                "open": np.array([r[1] for r in rates]),
                "high": np.array([r[2] for r in rates]),
                "low": np.array([r[3] for r in rates]),
                "close": np.array([r[4] for r in rates]),
                "tick_volume": np.array([r[5] for r in rates]),
                "spread": np.array([r[6] for r in rates]),
                "real_volume": np.array([r[7] for r in rates]) if len(rates[0]) > 7 else np.array([])
            }
            return market_data
        except Exception as e:
            logger.error(f"Error getting market data for {symbol}: {e}")
            return None
    
    def place_order(self, symbol: str, order_type: str, volume: float, 
                   price: Optional[float] = None, sl: Optional[float] = None, 
                   tp: Optional[float] = None, comment: str = "") -> bool:
        """
        Place a trade order on MT5.
        
        Args:
            symbol: Trading symbol (e.g., 'EURUSD')
            order_type: 'BUY' or 'SELL'
            volume: Lot size
            price: Entry price (None for market order)
            sl: Stop loss price
            tp: Take profit price
            comment: Order comment
            
        Returns:
            True if order placed successfully, False otherwise
        """
        try:
            # Get symbol info
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info is None:
                logger.error(f"Symbol {symbol} not found")
                return False
            
            # Ensure symbol is available for trading
            if not symbol_info.visible:
                if not mt5.symbol_select(symbol, True):
                    logger.error(f"Failed to select symbol {symbol}")
                    return False
            
            # Prepare order request
            if order_type.upper() == 'BUY':
                trade_type = mt5.ORDER_TYPE_BUY
                if price is None:
                    price = mt5.symbol_info_tick(symbol).ask
            elif order_type.upper() == 'SELL':
                trade_type = mt5.ORDER_TYPE_SELL
                if price is None:
                    price = mt5.symbol_info_tick(symbol).bid
            else:
                logger.error(f"Invalid order type: {order_type}")
                return False
            
            # Get current tick for accurate pricing
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                logger.error(f"Failed to get tick data for {symbol}")
                return False
            
            # Normalize price - use current market price
            if order_type.upper() == 'BUY':
                price = tick.ask
            else:
                price = tick.bid
            
            point = symbol_info.point
            digits = symbol_info.digits
            
            # Get minimum stop level (broker requirement)
            stop_level = symbol_info.trade_stops_level * point
            min_stop_distance = stop_level if stop_level > 0 else point * 10  # Default to 10 points if not set
            
            # Ensure SL and TP meet minimum distance requirements
            if sl:
                if order_type.upper() == 'BUY':
                    # For BUY: SL must be at least min_stop_distance below entry
                    min_sl = price - min_stop_distance
                    if sl > min_sl:
                        sl = min_sl - point  # Set SL slightly further to ensure compliance
                        logger.warning(f"SL too close for {symbol}, adjusted to {sl:.{digits}f} (min distance: {min_stop_distance:.{digits}f})")
                else:  # SELL
                    # For SELL: SL must be at least min_stop_distance above entry
                    min_sl = price + min_stop_distance
                    if sl < min_sl:
                        sl = min_sl + point  # Set SL slightly further to ensure compliance
                        logger.warning(f"SL too close for {symbol}, adjusted to {sl:.{digits}f} (min distance: {min_stop_distance:.{digits}f})")
            
            if tp:
                if order_type.upper() == 'BUY':
                    # For BUY: TP must be at least min_stop_distance above entry
                    min_tp = price + min_stop_distance
                    if tp < min_tp:
                        tp = min_tp + point  # Set TP slightly further to ensure compliance
                        logger.warning(f"TP too close for {symbol}, adjusted to {tp:.{digits}f} (min distance: {min_stop_distance:.{digits}f})")
                else:  # SELL
                    # For SELL: TP must be at least min_stop_distance below entry
                    min_tp = price - min_stop_distance
                    if tp > min_tp:
                        tp = min_tp - point  # Set TP slightly further to ensure compliance
                        logger.warning(f"TP too close for {symbol}, adjusted to {tp:.{digits}f} (min distance: {min_stop_distance:.{digits}f})")
            
            # Normalize prices to symbol's digits
            price = round(price, digits)
            if sl:
                sl = round(sl, digits)
            if tp:
                tp = round(tp, digits)
            
            # Normalize volume to symbol's volume step
            volume_step = symbol_info.volume_step
            if volume_step > 0:
                volume = round(volume / volume_step) * volume_step
            volume = max(symbol_info.volume_min, min(volume, symbol_info.volume_max))
            
            # Determine order filling type based on symbol properties
            # Use numeric constants to check filling_mode bitmask
            # 1 = FOK, 2 = IOC, 4 = RETURN
            filling_modes = symbol_info.filling_mode
            filling_type = mt5.ORDER_FILLING_RETURN  # Default to RETURN (most compatible)
            
            # Check which filling modes are allowed using bitwise operations
            # filling_mode is a bitmask: 1=FOK, 2=IOC, 4=RETURN
            if filling_modes & 1:  # FOK allowed
                filling_type = mt5.ORDER_FILLING_FOK
            elif filling_modes & 2:  # IOC allowed
                filling_type = mt5.ORDER_FILLING_IOC
            # else use RETURN (default, most compatible)
            
            logger.debug(f"Symbol {symbol} filling_mode={filling_modes}, using filling_type={filling_type}")
            
            # Build request - only include SL/TP if they are provided (some symbols reject 0)
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": volume,
                "type": trade_type,
                "price": price,
                "deviation": 20,
                "magic": TRADING_CONFIG['magic_number'],
                "comment": comment,
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": filling_type,
            }
            
            # Only add SL/TP if they are provided (not None and not 0)
            # Some brokers/symbols reject orders with sl=0 or tp=0
            if sl and sl != 0:
                request["sl"] = sl
            if tp and tp != 0:
                request["tp"] = tp
            
            # Log request details for debugging
            logger.debug(f"Order request: {request}")
            
            # Send order
            result = mt5.order_send(request)
            
            # Check if result is None (order_send failed)
            if result is None:
                error_code = mt5.last_error()
                logger.error(f"Order send returned None. MT5 Error: {error_code}")
                logger.error(f"Request was: symbol={symbol}, type={trade_type}, volume={volume}, price={price}, filling={filling_type}")
                return False
            
            # Check order result
            if result.retcode != mt5.TRADE_RETCODE_DONE:
                logger.error(f"Order failed: retcode={result.retcode}, comment={result.comment}")
                logger.error(f"MT5 last_error: {mt5.last_error()}")
                logger.error(f"Request: symbol={symbol}, volume={volume}, price={price}, sl={sl}, tp={tp}, filling={filling_type}")
                # Common retcode meanings
                if result.retcode == 10030:
                    logger.error("Error 10030: Invalid filling mode - try ORDER_FILLING_RETURN")
                elif result.retcode == 10016:
                    logger.error("Error 10016: Invalid stops (SL/TP too close to price)")
                elif result.retcode == 10014:
                    logger.error("Error 10014: Trade disabled for this symbol")
                return False
            
            logger.info(f"Order placed successfully: {order_type} {volume} {symbol} at {price}")
            logger.info(f"Order ticket: {result.order}, deal: {result.deal}")
            
            # Log trade to Supabase
            account_info = mt5.account_info()
            self.supabase_logger.log_trade_opened(
                mt5_ticket=result.order,
                mt5_deal_id=result.deal,
                symbol=symbol,
                order_type=order_type,
                volume=volume,
                entry_price=price,
                stop_loss=sl if sl else None,
                take_profit=tp if tp else None,
                comment=comment,
                magic_number=TRADING_CONFIG['magic_number'],
                account_balance=account_info.balance if account_info else None,
                account_equity=account_info.equity if account_info else None
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Error placing order: {e}")
            return False
    
    def close_position(self, ticket: int, close_reason: Optional[str] = None) -> bool:
        """Close an open position by ticket number.
        
        Args:
            ticket: Position ticket number
            close_reason: Optional reason for closing (e.g., 'RSI_EXIT', 'MANUAL', 'STOP_LOSS', 'TAKE_PROFIT')
        """
        try:
            position = mt5.positions_get(ticket=ticket)
            if position is None or len(position) == 0:
                logger.warning(f"Position {ticket} not found")
                return False
            
            pos = position[0]
            symbol = pos.symbol
            volume = pos.volume
            entry_price = pos.price_open
            current_profit = pos.profit
            order_type = mt5.ORDER_TYPE_SELL if pos.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
            
            # Get symbol info for pip calculation
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info is None:
                logger.error(f"Symbol {symbol} not found for closing position")
                return False
            
            point = symbol_info.point
            digits = symbol_info.digits
            pip_multiplier = 10 if digits == 2 else (10 if digits in [3, 5] else 1)
            
            # Determine order filling type based on symbol properties (same as place_order)
            filling_modes = symbol_info.filling_mode
            filling_type = mt5.ORDER_FILLING_RETURN  # Default to RETURN (most compatible)
            
            # Check which filling modes are allowed using bitwise operations
            # filling_mode is a bitmask: 1=FOK, 2=IOC, 4=RETURN
            if filling_modes & 1:  # FOK allowed
                filling_type = mt5.ORDER_FILLING_FOK
            elif filling_modes & 2:  # IOC allowed
                filling_type = mt5.ORDER_FILLING_IOC
            # else use RETURN (default, most compatible)
            
            tick = mt5.symbol_info_tick(symbol)
            exit_price = tick.bid if order_type == mt5.ORDER_TYPE_SELL else tick.ask
            
            # Calculate profit in pips
            if pos.type == mt5.ORDER_TYPE_BUY:
                profit_pips = ((exit_price - entry_price) / point) / pip_multiplier
            else:
                profit_pips = ((entry_price - exit_price) / point) / pip_multiplier
            
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": volume,
                "type": order_type,
                "position": ticket,
                "price": exit_price,
                "deviation": 20,
                "magic": TRADING_CONFIG['magic_number'],
                "comment": "Close position",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": filling_type,
            }
            
            result = mt5.order_send(request)
            
            if result.retcode != mt5.TRADE_RETCODE_DONE:
                logger.error(f"Close position failed: {result.retcode} - {result.comment}")
                return False
            
            logger.info(f"Position {ticket} closed successfully")
            
            # Clean up trailing stop tracking
            if ticket in self.position_high_profit:
                del self.position_high_profit[ticket]
            if ticket in self.position_high_price:
                del self.position_high_price[ticket]
            if ticket in self.position_low_price:
                del self.position_low_price[ticket]
            
            # Clean up strategy's peak profit tracking
            if hasattr(self.strategy, 'position_peak_profit') and ticket in self.strategy.position_peak_profit:
                del self.strategy.position_peak_profit[ticket]
            
            # Determine close reason if not provided
            if close_reason is None:
                close_reason = "MANUAL"
                # Check if it was closed by SL or TP (this is approximate)
                if pos.sl > 0:
                    if abs(exit_price - pos.sl) < (point * pip_multiplier * 2):  # Within 2 pips of SL
                        # If profit > 0, it was likely a trailing stop
                        if current_profit > 0:
                            close_reason = "TRAILING_STOP"
                        else:
                            close_reason = "STOP_LOSS"
                if pos.tp > 0:
                    if abs(exit_price - pos.tp) < (point * pip_multiplier * 2):  # Within 2 pips of TP
                        close_reason = "TAKE_PROFIT"
            
            # Track loss streak (for logging only)
            if current_profit < 0:
                # This is a loss
                self.consecutive_losses += 1
                logger.warning(f"Loss #{self.consecutive_losses} in a row. Profit: ${current_profit:.2f}")
            else:
                # This is a win - reset the loss streak
                if self.consecutive_losses > 0:
                    logger.info(f"Win! Resetting loss streak (was {self.consecutive_losses} losses)")
                self.consecutive_losses = 0
            
            # Log trade closure to Supabase
            account_info = mt5.account_info()
            self.supabase_logger.log_trade_closed(
                mt5_ticket=ticket,
                exit_price=exit_price,
                profit_loss=current_profit,
                profit_loss_pips=profit_pips,
                close_reason=close_reason,
                account_balance=account_info.balance if account_info else None,
                account_equity=account_info.equity if account_info else None
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Error closing position: {e}")
            return False
    
    def get_open_positions(self) -> list:
        """Get all open positions."""
        try:
            positions = mt5.positions_get()
            if positions is None:
                return []
            # Filter by magic number
            bot_positions = [p for p in positions if p.magic == TRADING_CONFIG['magic_number']]
            return bot_positions
        except Exception as e:
            logger.error(f"Error getting positions: {e}")
            return []
    
    def get_total_exposure(self) -> float:
        """Calculate total margin used by all open positions."""
        try:
            positions = self.get_open_positions()
            total_margin = 0.0
            for p in positions:
                symbol_info = mt5.symbol_info(p.symbol)
                if symbol_info:
                    margin = mt5.order_calc_margin(
                        p.type,
                        p.symbol,
                        p.volume,
                        p.price_open
                    )
                    if margin:
                        total_margin += margin
            return total_margin
        except Exception as e:
            logger.error(f"Error calculating total exposure: {e}")
            return 0.0
    
    def check_manually_closed_positions(self):
        """
        Check for positions that were manually closed and log them to Supabase.
        Compares open trades in Supabase with actual MT5 positions.
        """
        try:
            current_time = time.time()
            # Only check periodically to avoid excessive API calls
            if current_time - self.last_manual_check_time < self.manual_check_interval:
                return
            
            self.last_manual_check_time = current_time
            
            # Get all open trades from Supabase
            open_trades = self.supabase_logger.get_open_trades()
            if not open_trades:
                return
            
            # Get all open positions from MT5
            mt5_positions = self.get_open_positions()
            mt5_ticket_set = {p.ticket for p in mt5_positions}
            
            # Find trades in Supabase that are no longer open in MT5 (manually closed)
            for trade in open_trades:
                ticket = trade.get('mt5_ticket')
                if ticket is None:
                    continue
                
                # If this ticket is not in MT5 positions, it was closed
                if ticket not in mt5_ticket_set:
                    logger.info(f"🔍 Detected manually closed position: Ticket {ticket}")
                    
                    # Get deal history to find exit details
                    # Try multiple approaches to find the closing deal
                    closing_deal = None
                    
                    # Approach 1: Get deals by position identifier (ticket)
                    deals = mt5.history_deals_get(position=ticket)
                    if deals:
                        # Find the closing deal (entry OUT or OUT_BY)
                        for deal in deals:
                            if deal.entry == mt5.DEAL_ENTRY_OUT or deal.entry == mt5.DEAL_ENTRY_OUT_BY:
                                closing_deal = deal
                                break
                    
                    # Approach 2: If not found, get recent deals and filter by position
                    if closing_deal is None:
                        from datetime import timedelta
                        # Get deals from last 24 hours
                        date_from = datetime.now() - timedelta(days=1)
                        date_to = datetime.now()
                        all_deals = mt5.history_deals_get(date_from=date_from, date_to=date_to)
                        if all_deals:
                            for deal in all_deals:
                                # Check if this deal closes our position
                                if (deal.position_id == ticket and 
                                    (deal.entry == mt5.DEAL_ENTRY_OUT or deal.entry == mt5.DEAL_ENTRY_OUT_BY)):
                                    closing_deal = deal
                                    break
                    
                    # Approach 3: Try getting by ticket directly
                    if closing_deal is None:
                        deals = mt5.history_deals_get(ticket=ticket)
                        if deals:
                            for deal in deals:
                                if deal.entry == mt5.DEAL_ENTRY_OUT or deal.entry == mt5.DEAL_ENTRY_OUT_BY:
                                    closing_deal = deal
                                    break
                            # If still not found, use last deal as fallback
                            if closing_deal is None and len(deals) > 0:
                                closing_deal = deals[-1]
                    
                    if closing_deal:
                        exit_price = closing_deal.price
                        profit_loss = closing_deal.profit
                        volume = closing_deal.volume
                        
                        # Calculate profit in pips
                        symbol_info = mt5.symbol_info(trade.get('symbol', ''))
                        profit_loss_pips = None
                        if symbol_info:
                            point = symbol_info.point
                            digits = symbol_info.digits
                            pip_multiplier = 10 if digits == 2 else (10 if digits in [3, 5] else 1)
                            
                            entry_price = trade.get('entry_price', 0)
                            if entry_price > 0:
                                if trade.get('order_type') == 'BUY':
                                    profit_loss_pips = ((exit_price - entry_price) / point) / pip_multiplier
                                else:  # SELL
                                    profit_loss_pips = ((entry_price - exit_price) / point) / pip_multiplier
                        
                        # Log the manually closed position
                        account_info = mt5.account_info()
                        success = self.supabase_logger.log_trade_closed(
                            mt5_ticket=ticket,
                            exit_price=exit_price,
                            profit_loss=profit_loss,
                            profit_loss_pips=profit_loss_pips,
                            close_reason='MANUAL',
                            account_balance=account_info.balance if account_info else None,
                            account_equity=account_info.equity if account_info else None
                        )
                        
                        if success:
                            logger.info(f"✅ Manually closed position logged: Ticket {ticket}, P/L: R{profit_loss:.2f}")
                        else:
                            logger.warning(f"⚠️ Failed to log manually closed position: Ticket {ticket}")
                    else:
                        # If we can't find deal history, log with estimated values
                        logger.warning(f"⚠️ Could not find deal history for manually closed position {ticket}, attempting to log with estimated values")
                        
                        # Try to get from position history using history_orders_get
                        orders = mt5.history_orders_get(ticket=ticket)
                        if orders and len(orders) > 0:
                            # Use the last order as reference
                            last_order = orders[-1]
                            # This is a fallback - we don't have exact exit price/profit
                            # But we'll log it anyway so it's recorded
                            account_info = mt5.account_info()
                            # Use entry price as fallback (not ideal, but better than nothing)
                            exit_price = trade.get('entry_price', 0)
                            # We can't calculate profit without exit price, so use 0
                            self.supabase_logger.log_trade_closed(
                                mt5_ticket=ticket,
                                exit_price=exit_price,
                                profit_loss=0.0,  # Unknown profit/loss
                                profit_loss_pips=None,
                                close_reason='MANUAL',
                                account_balance=account_info.balance if account_info else None,
                                account_equity=account_info.equity if account_info else None
                            )
                            logger.warning(f"⚠️ Logged manually closed position {ticket} with estimated values (profit/loss unknown)")
                    
        except Exception as e:
            logger.error(f"Error checking for manually closed positions: {e}")
            import traceback
            logger.error(traceback.format_exc())
    
    def can_place_new_trade(self, symbol: str) -> tuple[bool, str]:
        """
        Check if we can place a new trade (cooldown and drawdown protection).
        Prevents placing trades too close together or when positions are in drawdown.
        
        Returns:
            (can_place, reason)
        """
        try:
            current_time = time.time()
            
            # Check cooldown period - prevent trades too close together
            if symbol in self.last_trade_time:
                time_since_last = current_time - self.last_trade_time[symbol]
                if time_since_last < self.trade_cooldown_seconds:
                    remaining = self.trade_cooldown_seconds - time_since_last
                    return False, f"Cooldown active: {remaining:.1f}s remaining (min {self.trade_cooldown_seconds}s between trades)"
            
            # Check if there are positions currently in significant drawdown - TIGHTENED
            # Block new trades if any position is losing more than R2 (tighter control)
            open_positions = [p for p in self.get_open_positions() if p.symbol == symbol]
            positions_in_drawdown = [p for p in open_positions if p.profit < -2.0]  # Block if loss > R2 (reduced from R5)
            
            if positions_in_drawdown:
                total_drawdown = sum(p.profit for p in positions_in_drawdown)
                count = len(positions_in_drawdown)
                return False, f"Significant drawdown: {count} position(s) with total loss R{total_drawdown:.2f} - waiting for recovery"
            
            return True, "OK"
            
        except Exception as e:
            logger.error(f"Error checking if can place new trade: {e}")
            return True, "Error"  # Allow trade if check fails
    
    def can_afford_trade(self, symbol: str, volume: float) -> tuple[bool, str]:
        """
        Check if account can afford a trade.
        Returns (can_afford, reason)
        """
        try:
            account_info = mt5.account_info()
            if account_info is None:
                return False, "Cannot get account info"
            
            balance = account_info.balance
            equity = account_info.equity
            free_margin = account_info.margin_free
            
            # Get symbol info
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info is None:
                return False, f"Symbol {symbol} not found"
            
            # Calculate margin required for this trade
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                return False, f"Cannot get tick data for {symbol}"
            
            margin_required = mt5.order_calc_margin(
                mt5.ORDER_TYPE_BUY,  # Use BUY as worst case (usually higher margin)
                symbol,
                volume,
                tick.ask
            )
            
            if margin_required is None:
                # Fallback: estimate margin
                margin_required = volume * symbol_info.margin_initial if symbol_info.margin_initial > 0 else volume * 100
            
            # Check if we have enough free margin
            if free_margin < margin_required:
                return False, f"Insufficient margin: Need R{margin_required:.2f}, Have R{free_margin:.2f} (Balance: R{balance:.2f}, Equity: R{equity:.2f})"
            
            # Exposure limit check DISABLED - trading without exposure restrictions
            # max_exposure_percent = TRADING_CONFIG.get('max_exposure_percent', 50.0)  # Default 50%
            # total_exposure = self.get_total_exposure()
            # max_exposure = balance * (max_exposure_percent / 100.0)
            # if total_exposure + margin_required > max_exposure:
            #     return False, f"Exposure limit: Total exposure R{total_exposure + margin_required:.2f} exceeds R{max_exposure:.2f} ({max_exposure_percent}% of balance). Current exposure: R{total_exposure:.2f}"
            
            # Check minimum balance (safety buffer) - More lenient for larger accounts
            min_balance = TRADING_CONFIG.get('min_balance_buffer', 10.0)  # Keep at least R10
            # Only enforce if account is small (< R1000)
            if balance < 1000 and equity - margin_required < min_balance:
                return False, f"Would leave balance below minimum: R{equity - margin_required:.2f} < R{min_balance:.2f}"
            
            return True, "OK"
            
        except Exception as e:
            logger.error(f"Error checking if can afford trade: {e}")
            return False, f"Error: {e}"
    
    def modify_stop_loss(self, ticket: int, new_sl: float) -> bool:
        """
        Modify stop loss for an open position.
        
        Args:
            ticket: Position ticket number
            new_sl: New stop loss price
            
        Returns:
            True if modified successfully, False otherwise
        """
        try:
            position = mt5.positions_get(ticket=ticket)
            if position is None or len(position) == 0:
                return False
            
            pos = position[0]
            symbol = pos.symbol
            
            # Get symbol info
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info is None:
                return False
            
            # Prepare modification request
            request = {
                "action": mt5.TRADE_ACTION_SLTP,
                "symbol": symbol,
                "position": ticket,
                "sl": new_sl,
                "tp": pos.tp,  # Keep existing take profit
            }
            
            # Send modification request
            result = mt5.order_send(request)
            
            if result is None:
                return False
            
            if result.retcode != mt5.TRADE_RETCODE_DONE:
                logger.debug(f"Stop loss modification failed for {ticket}: {result.retcode} - {result.comment}")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Error modifying stop loss for {ticket}: {e}")
            return False
    
    def update_trailing_stop(self, position) -> bool:
        """
        Update trailing stop loss - always update SL to previous high (BUY) or low (SELL) when in profit.
        This locks in profits by moving SL to the highest/lowest price reached.
        
        Also enforces maximum loss limit - close position if loss exceeds threshold.
        
        Args:
            position: MT5 position object
            
        Returns:
            True if stop loss was updated, False otherwise
        """
        try:
            ticket = position.ticket
            current_profit = position.profit
            entry_price = position.price_open
            current_sl = position.sl
            
            # CRITICAL: Enforce maximum loss limit - close position if loss is too large
            max_loss_limit = -5.0  # Close if loss exceeds R5
            if current_profit <= max_loss_limit:
                logger.warning(f"🛑 Maximum loss limit reached: Closing position {ticket} - Loss: R{current_profit:.2f} exceeds limit R{max_loss_limit:.2f}")
                self.close_position(ticket, close_reason="MAX_LOSS_LIMIT")
                return False
            
            # Only activate if trade is in profit
            if current_profit <= 0:
                return False
            
            # Get symbol info
            symbol_info = mt5.symbol_info(position.symbol)
            if symbol_info is None:
                return False
            
            point = symbol_info.point
            digits = symbol_info.digits
            pip_multiplier = 10 if digits == 2 else (10 if digits in [3, 5] else 1)
            
            # Get current price
            tick = mt5.symbol_info_tick(position.symbol)
            if tick is None:
                return False
            
            if position.type == mt5.ORDER_TYPE_BUY:
                current_price = tick.bid  # For BUY, use bid (exit price)
            else:
                current_price = tick.ask  # For SELL, use ask (exit price)
            
            # Track highest/lowest price reached
            if position.type == mt5.ORDER_TYPE_BUY:
                # BUY position: Track highest price reached
                if ticket not in self.position_high_price:
                    self.position_high_price[ticket] = current_price
                else:
                    # Update if current price is higher
                    if current_price > self.position_high_price[ticket]:
                        self.position_high_price[ticket] = current_price
                
                highest_price = self.position_high_price[ticket]
                
                # Set SL to previous high (highest price reached)
                # Add a small buffer (1 pip) below the high to avoid immediate stop
                trailing_buffer = point * pip_multiplier  # 1 pip buffer
                new_sl = highest_price - trailing_buffer
                
                # Ensure SL is at least at entry price (breakeven protection)
                new_sl = max(new_sl, entry_price + (point * 0.5))
                
                # Only update if new SL is higher than current SL (moving up)
                if new_sl > current_sl or current_sl == 0:
                    new_sl = round(new_sl, digits)
                    
                    # Check minimum stop level
                    min_stop_distance = symbol_info.trade_stops_level * point
                    if min_stop_distance > 0:
                        min_sl = current_price - min_stop_distance
                        if new_sl > min_sl:
                            new_sl = min_sl - point  # Adjust to meet broker requirements
                    
                    if self.modify_stop_loss(ticket, new_sl):
                        profit_pips = ((current_price - entry_price) / point) / pip_multiplier
                        if current_sl == 0:
                            logger.info(f"🔒 SL Set to Previous High: Position {ticket} - SL={new_sl:.{digits}f} (High: {highest_price:.{digits}f}), Profit: R{current_profit:.2f}")
                        else:
                            logger.info(f"📈 SL Updated to Previous High: Position {ticket} - SL={new_sl:.{digits}f} (High: {highest_price:.{digits}f}), Profit: R{current_profit:.2f} ({profit_pips:.1f} pips)")
                        return True
            else:
                # SELL position: Track lowest price reached
                if ticket not in self.position_low_price:
                    self.position_low_price[ticket] = current_price
                else:
                    # Update if current price is lower
                    if current_price < self.position_low_price[ticket]:
                        self.position_low_price[ticket] = current_price
                
                lowest_price = self.position_low_price[ticket]
                
                # Set SL to previous low (lowest price reached)
                # Add a small buffer (1 pip) above the low to avoid immediate stop
                trailing_buffer = point * pip_multiplier  # 1 pip buffer
                new_sl = lowest_price + trailing_buffer
                
                # Ensure SL is at most at entry price (breakeven protection)
                new_sl = min(new_sl, entry_price - (point * 0.5))
                
                # Only update if new SL is lower than current SL (moving down for shorts)
                if new_sl < current_sl or current_sl == 0:
                    new_sl = round(new_sl, digits)
                    
                    # Check minimum stop level
                    min_stop_distance = symbol_info.trade_stops_level * point
                    if min_stop_distance > 0:
                        max_sl = current_price + min_stop_distance
                        if new_sl < max_sl:
                            new_sl = max_sl + point  # Adjust to meet broker requirements
                    
                    if self.modify_stop_loss(ticket, new_sl):
                        profit_pips = ((entry_price - current_price) / point) / pip_multiplier
                        if current_sl == 0:
                            logger.info(f"🔒 SL Set to Previous Low: Position {ticket} - SL={new_sl:.{digits}f} (Low: {lowest_price:.{digits}f}), Profit: R{current_profit:.2f}")
                        else:
                            logger.info(f"📈 SL Updated to Previous Low: Position {ticket} - SL={new_sl:.{digits}f} (Low: {lowest_price:.{digits}f}), Profit: R{current_profit:.2f} ({profit_pips:.1f} pips)")
                        return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error updating trailing stop for {ticket}: {e}")
            return False
    
    def check_drawdown(self) -> tuple[bool, str]:
        """
        Check if account drawdown exceeds limits.
        Returns (can_trade, reason)
        """
        try:
            account_info = mt5.account_info()
            if account_info is None:
                return False, "Cannot get account info"
            
            balance = account_info.balance
            equity = account_info.equity
            
            # Initialize tracking on first run
            if self.initial_balance is None:
                self.initial_balance = balance
                self.peak_equity = equity
                logger.info(f"📊 Account tracking initialized: Balance R{balance:.2f}, Equity R{equity:.2f}")
            
            # Update peak equity
            if equity > self.peak_equity:
                self.peak_equity = equity
            
            # Calculate drawdown from peak
            drawdown = self.peak_equity - equity
            drawdown_percent = (drawdown / self.peak_equity * 100) if self.peak_equity > 0 else 0
            
            # Check max drawdown
            if drawdown_percent >= self.max_drawdown_percent:
                return False, f"Max drawdown exceeded: {drawdown_percent:.1f}% from peak (R{self.peak_equity:.2f} -> R{equity:.2f})"
            
            # Reset daily P&L at start of new day
            current_date = datetime.now().date()
            if self.last_reset_date != current_date:
                self.daily_pnl = 0.0
                self.last_reset_date = current_date
                logger.info(f"📅 Daily P&L reset for {current_date}")
            
            # Calculate today's P&L (approximate - sum of open positions profit)
            open_positions = self.get_open_positions()
            today_pnl = sum(p.profit for p in open_positions)
            
            # Check daily loss limit
            if today_pnl <= -self.daily_loss_limit:
                return False, f"Daily loss limit reached: R{today_pnl:.2f} (Limit: R{self.daily_loss_limit:.2f})"
            
            return True, "OK"
            
        except Exception as e:
            logger.error(f"Error checking drawdown: {e}")
            return True, "Error"  # Allow trading if check fails
    
    def run(self):
        """Main trading loop."""
        if not self.is_connected:
            logger.error("Not connected to MT5. Please connect first.")
            return
        
        logger.info("Starting trading bot...")
        logger.info(f"Trading symbols: {TRADING_CONFIG['symbols']}")
        logger.info(f"Timeframe: {TRADING_CONFIG['timeframe']}")
        logger.info(f"Max positions: {TRADING_CONFIG['max_positions']}")
        logger.info(f"Drawdown protection: Max {self.max_drawdown_percent}% from peak, Daily loss limit: R{self.daily_loss_limit:.2f}")
        
        # Verify check_drawdown method exists
        if not hasattr(self, 'check_drawdown'):
            logger.error("ERROR: check_drawdown method not found! Please check the code.")
            return
        
        # Verify symbols are available
        for symbol in TRADING_CONFIG['symbols']:
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info is None:
                logger.error(f"Symbol {symbol} not found in MT5! Please check the symbol name.")
                logger.info("Common gold symbols: XAUUSD, GOLD, XAU/USD")
                # Try to find similar symbols
                symbols = mt5.symbols_get()
                if symbols:
                    gold_symbols = [s.name for s in symbols if 'GOLD' in s.name.upper() or 'XAU' in s.name.upper()]
                    if gold_symbols:
                        logger.info(f"Available gold-related symbols: {gold_symbols[:10]}")
            else:
                if not symbol_info.visible:
                    logger.warning(f"Symbol {symbol} is not visible, attempting to enable...")
                    if mt5.symbol_select(symbol, True):
                        logger.info(f"Symbol {symbol} enabled successfully")
                    else:
                        logger.error(f"Failed to enable symbol {symbol}")
                logger.info(f"Symbol {symbol} verified: {symbol_info.description}")
        
        try:
            while True:
                # Check for manually closed positions (before other checks)
                self.check_manually_closed_positions()
                
                # ENFORCE drawdown protection - pause trading if limits exceeded
                try:
                    can_trade, drawdown_reason = self.check_drawdown()
                    if not can_trade:
                        logger.warning(f"🛑 TRADING PAUSED: {drawdown_reason}")
                        self.trading_paused = True
                        global_can_open_new = False
                        # Wait a bit before checking again
                        time.sleep(10)
                        continue
                    else:
                        self.trading_paused = False
                        global_can_open_new = True
                except AttributeError:
                    # Fallback if method doesn't exist
                    logger.warning("⚠️ check_drawdown method not found, allowing trading without drawdown checks")
                    global_can_open_new = True
                    self.trading_paused = False
                
                # Check each symbol
                for symbol in TRADING_CONFIG['symbols']:
                    try:
                        # Get market data
                        market_data = self.get_market_data(
                            symbol, 
                            TRADING_CONFIG['timeframe'],
                            TRADING_CONFIG['bars_count']
                        )
                        
                        if market_data is None:
                            logger.warning(f"No market data for {symbol}, skipping...")
                            continue
                        
                        # Get current positions for this symbol
                        open_positions = [p for p in self.get_open_positions() if p.symbol == symbol]
                        
                        # Check if we can open new positions (consider both position limit and drawdown)
                        can_open_new = (len(open_positions) < TRADING_CONFIG['max_positions']) and global_can_open_new
                        
                        logger.debug(f"Checking {symbol}: {len(open_positions)} open positions, can_open_new: {can_open_new}")
                        
                        # Get trading signal from strategy
                        signal = self.strategy.get_signal(symbol, market_data, open_positions)
                        
                        if signal:
                            action = signal.get('action')
                            logger.info(f"✅ Signal generated for {symbol}: {action} - {signal.get('comment', '')}")
                            logger.info(f"   Can open new position: {can_open_new}, Current positions: {len(open_positions)}/{TRADING_CONFIG['max_positions']}")
                        else:
                            logger.debug(f"No signal for {symbol}")
                        
                        if signal:
                            action = signal.get('action')
                            
                            if action == 'BUY' and can_open_new:
                                # Check trade spacing and drawdown protection
                                can_place, spacing_reason = self.can_place_new_trade(symbol)
                                if not can_place:
                                    logger.debug(f"⏸️ Trade spacing check: {spacing_reason}")
                                    continue
                                
                                # Get account balance for position sizing
                                account_info = mt5.account_info()
                                account_balance = account_info.balance if account_info else None
                                current_exposure = self.get_total_exposure()
                                
                                # Get risk percent from signal (no SL/TP - auto managed)
                                risk_percent = signal.get('risk_percent', TRADING_CONFIG['risk_percent'])
                                
                                # Use default stop loss pips for position sizing (30 pips for scalping)
                                # This is only for calculating position size, not for actual SL/TP
                                stop_loss_pips_for_sizing = 30  # Default for scalping position sizing
                                
                                # Calculate position size (using default SL distance for sizing only)
                                volume = self.strategy.calculate_position_size(
                                    symbol, 
                                    risk_percent,
                                    account_balance=account_balance,
                                    stop_loss_pips=stop_loss_pips_for_sizing,
                                    current_exposure=current_exposure
                                )
                                
                                if volume <= 0:
                                    logger.warning(f"Invalid volume calculated for {symbol}: {volume}")
                                    continue
                                
                                # Check if we can afford this trade
                                can_afford, reason = self.can_afford_trade(symbol, volume)
                                if not can_afford:
                                    logger.warning(f"⚠️ Cannot afford trade for {symbol}: {reason}")
                                    logger.warning(f"   Volume: {volume}, Account Balance: R{account_balance:.2f}")
                                    continue
                                
                                # Log order details (no SL/TP - auto managed)
                                logger.info(f"Placing BUY order for {symbol}: Volume={volume}, Risk={risk_percent}%, Balance=R{account_balance:.2f} (No SL/TP - Auto-managed)")
                                
                                # Calculate initial stop loss and take profit for protection
                                tick = mt5.symbol_info_tick(symbol)
                                if tick is None:
                                    logger.error(f"Cannot get tick data for {symbol}")
                                    continue
                                
                                entry_price = tick.ask
                                sl, tp = self.strategy.calculate_sl_tp(symbol, entry_price, 'BUY', market_data)
                                
                                # Place buy order with initial stop loss for protection
                                # Use signal comment directly (already sanitized to be MT5-compliant)
                                comment = signal.get('comment', 'BUY')
                                # Ensure comment is max 31 chars and ASCII-only
                                comment = comment[:31] if len(comment) <= 31 else comment[:31]
                                success = self.place_order(
                                    symbol=symbol,
                                    order_type='BUY',
                                    volume=volume,
                                    sl=sl,  # Initial stop loss for protection
                                    tp=tp,  # Initial take profit
                                    comment=comment
                                )
                                
                                if success:
                                    # Update last trade time for cooldown
                                    self.last_trade_time[symbol] = time.time()
                                    logger.info(f"BUY order placed successfully for {symbol}")
                                else:
                                    logger.error(f"Failed to place BUY order for {symbol}")
                                
                            elif action == 'SELL' and can_open_new:
                                # Check trade spacing and drawdown protection
                                can_place, spacing_reason = self.can_place_new_trade(symbol)
                                if not can_place:
                                    logger.debug(f"⏸️ Trade spacing check: {spacing_reason}")
                                    continue
                                
                                # Get account balance for position sizing
                                account_info = mt5.account_info()
                                account_balance = account_info.balance if account_info else None
                                current_exposure = self.get_total_exposure()
                                
                                # Get risk percent from signal (no SL/TP - auto managed)
                                risk_percent = signal.get('risk_percent', TRADING_CONFIG['risk_percent'])
                                
                                # Use default stop loss pips for position sizing (30 pips for scalping)
                                # This is only for calculating position size, not for actual SL/TP
                                stop_loss_pips_for_sizing = 30  # Default for scalping position sizing
                                
                                # Calculate position size (using default SL distance for sizing only)
                                volume = self.strategy.calculate_position_size(
                                    symbol, 
                                    risk_percent,
                                    account_balance=account_balance,
                                    stop_loss_pips=stop_loss_pips_for_sizing,
                                    current_exposure=current_exposure
                                )
                                
                                if volume <= 0:
                                    logger.warning(f"Invalid volume calculated for {symbol}: {volume}")
                                    continue
                                
                                # Check if we can afford this trade
                                can_afford, reason = self.can_afford_trade(symbol, volume)
                                if not can_afford:
                                    logger.warning(f"⚠️ Cannot afford trade for {symbol}: {reason}")
                                    logger.warning(f"   Volume: {volume}, Account Balance: R{account_balance:.2f}")
                                    continue
                                
                                # Log order details (no SL/TP - auto managed)
                                logger.info(f"Placing SELL order for {symbol}: Volume={volume}, Risk={risk_percent}%, Balance=R{account_balance:.2f} (No SL/TP - Auto-managed)")
                                
                                # Calculate initial stop loss and take profit for protection
                                tick = mt5.symbol_info_tick(symbol)
                                if tick is None:
                                    logger.error(f"Cannot get tick data for {symbol}")
                                    continue
                                
                                entry_price = tick.bid
                                sl, tp = self.strategy.calculate_sl_tp(symbol, entry_price, 'SELL', market_data)
                                
                                # Place sell order with initial stop loss for protection
                                # Use signal comment directly (already sanitized to be MT5-compliant)
                                comment = signal.get('comment', 'SELL')
                                # Ensure comment is max 31 chars and ASCII-only
                                comment = comment[:31] if len(comment) <= 31 else comment[:31]
                                success = self.place_order(
                                    symbol=symbol,
                                    order_type='SELL',
                                    volume=volume,
                                    sl=sl,  # Initial stop loss for protection
                                    tp=tp,  # Initial take profit
                                    comment=comment
                                )
                                
                                if success:
                                    # Update last trade time for cooldown
                                    self.last_trade_time[symbol] = time.time()
                                    logger.info(f"SELL order placed successfully for {symbol}")
                                else:
                                    logger.error(f"Failed to place SELL order for {symbol}")
                            
                            elif not can_open_new:
                                logger.warning(f"⚠️ Cannot open new {action} position for {symbol}: max positions reached ({len(open_positions)}/{TRADING_CONFIG['max_positions']})")
                            elif action not in ['BUY', 'SELL', 'CLOSE']:
                                logger.warning(f"⚠️ Unknown action '{action}' for {symbol}, skipping...")
                            
                            elif action == 'CLOSE':
                                # Close all positions for this symbol
                                for pos in open_positions:
                                    self.close_position(pos.ticket)
                        
                        # Update trailing stops - always update SL to previous high/low when in profit
                        for pos in open_positions:
                            self.update_trailing_stop(pos)
                        
                        # Refresh positions list after trailing stop updates
                        open_positions = [p for p in self.get_open_positions() if p.symbol == symbol]
                        
                        # Check for exit signals on open positions
                        for pos in open_positions:
                            exit_signal = self.strategy.check_exit(pos, market_data)
                            if exit_signal:
                                # Determine close reason based on profit status
                                close_reason = "PROFIT_PROTECTION" if pos.profit > 0 else "STRATEGY_EXIT"
                                self.close_position(pos.ticket, close_reason=close_reason)
                                logger.info(f"Exit signal triggered for position {pos.ticket}")
                        
                        # CRITICAL: Refresh positions list immediately after closing to allow new trades
                        open_positions = [p for p in self.get_open_positions() if p.symbol == symbol]
                        logger.debug(f"Positions refreshed after exit checks: {len(open_positions)} open positions for {symbol}")
                        
                    except Exception as e:
                        logger.error(f"Error processing {symbol}: {e}")
                        continue
                
                # Wait before next iteration
                time.sleep(TRADING_CONFIG['check_interval'])
                
        except KeyboardInterrupt:
            logger.info("Trading bot stopped by user")
        except Exception as e:
            logger.error(f"Error in trading loop: {e}")
        finally:
            self.disconnect()


def main():
    """Main entry point."""
    logger.info("Initializing trading bot...")
    bot = MT5TradingBot()
    logger.info("Trading bot instance created, attempting to connect to MT5...")
    
    # Connect to MT5
    logger.info("Calling bot.connect()...")
    if not bot.connect():
        logger.error("Failed to connect to MT5. Exiting.")
        return
    
    logger.info("MT5 connection successful, starting trading loop...")
    # Run the bot
    try:
        bot.run()
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        import traceback
        logger.error(traceback.format_exc())
    finally:
        logger.info("Disconnecting from MT5...")
        bot.disconnect()


if __name__ == "__main__":
    main()

