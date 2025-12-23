"""
Supabase client for storing trading data
"""

import os
from supabase import create_client, Client
from typing import Optional, Dict, Any
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class SupabaseTradeLogger:
    """Handles logging trades to Supabase database."""
    
    def __init__(self):
        """Initialize Supabase client."""
        self.supabase_url = os.getenv('NEXT_PUBLIC_SUPABASE_URL', 'https://llmwmvjmssecnylbbpni.supabase.co')
        self.supabase_key = os.getenv('NEXT_PUBLIC_SUPABASE_PUBLISHABLE_DEFAULT_KEY', 'sb_publishable_fbLSG-OXj94i9wVTLoPwSg_hvnHpEcl')
        
        try:
            self.client: Optional[Client] = create_client(self.supabase_url, self.supabase_key)
            logger.info("Supabase client initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Supabase client: {e}")
            self.client = None
    
    def log_trade_opened(self, 
                        mt5_ticket: int,
                        mt5_deal_id: Optional[int],
                        symbol: str,
                        order_type: str,
                        volume: float,
                        entry_price: float,
                        stop_loss: Optional[float],
                        take_profit: Optional[float],
                        comment: Optional[str] = None,
                        magic_number: Optional[int] = None,
                        account_balance: Optional[float] = None,
                        account_equity: Optional[float] = None) -> bool:
        """
        Log a newly opened trade to Supabase.
        
        Args:
            mt5_ticket: MT5 position ticket number
            mt5_deal_id: MT5 deal ID
            symbol: Trading symbol (e.g., 'XAUUSD')
            order_type: 'BUY' or 'SELL'
            volume: Lot size
            entry_price: Entry price
            stop_loss: Stop loss price
            take_profit: Take profit price
            comment: Trade comment
            magic_number: Magic number
            account_balance: Account balance at time of trade
            account_equity: Account equity at time of trade
            
        Returns:
            True if logged successfully, False otherwise
        """
        if self.client is None:
            logger.warning("Supabase client not initialized, skipping trade log")
            return False
        
        try:
            trade_data = {
                'mt5_ticket': mt5_ticket,
                'mt5_deal_id': mt5_deal_id,
                'symbol': symbol,
                'order_type': order_type.upper(),
                'volume': float(volume),
                'entry_price': float(entry_price),
                'stop_loss': float(stop_loss) if stop_loss else None,
                'take_profit': float(take_profit) if take_profit else None,
                'status': 'open',
                'comment': comment,
                'magic_number': magic_number,
                'account_balance': float(account_balance) if account_balance else None,
                'account_equity': float(account_equity) if account_equity else None,
                'entry_time': datetime.utcnow().isoformat()
            }
            
            response = self.client.table('trades_taken').insert(trade_data).execute()
            
            if response.data:
                logger.info(f"Trade logged to Supabase: Ticket {mt5_ticket}, ID {response.data[0].get('id')}")
                return True
            else:
                logger.error(f"Failed to log trade to Supabase: No data returned")
                return False
                
        except Exception as e:
            logger.error(f"Error logging trade to Supabase: {e}")
            return False
    
    def log_trade_closed(self,
                        mt5_ticket: int,
                        exit_price: float,
                        profit_loss: float,
                        profit_loss_pips: Optional[float] = None,
                        close_reason: Optional[str] = None,
                        account_balance: Optional[float] = None,
                        account_equity: Optional[float] = None) -> bool:
        """
        Update a trade record when it's closed.
        
        Args:
            mt5_ticket: MT5 position ticket number
            exit_price: Exit price
            profit_loss: Profit/loss amount
            profit_loss_pips: Profit/loss in pips
            close_reason: Reason for closing (e.g., 'SL', 'TP', 'RSI_EXIT', 'MANUAL')
            account_balance: Account balance at time of close
            account_equity: Account equity at time of close
            
        Returns:
            True if updated successfully, False otherwise
        """
        if self.client is None:
            logger.warning("Supabase client not initialized, skipping trade update")
            return False
        
        try:
            update_data = {
                'exit_price': float(exit_price),
                'profit_loss': float(profit_loss),
                'profit_loss_pips': float(profit_loss_pips) if profit_loss_pips else None,
                'status': 'closed',
                'exit_time': datetime.utcnow().isoformat(),
                'close_reason': close_reason,
                'account_balance': float(account_balance) if account_balance else None,
                'account_equity': float(account_equity) if account_equity else None
            }
            
            # Find the trade by mt5_ticket and update it
            response = self.client.table('trades_taken')\
                .update(update_data)\
                .eq('mt5_ticket', mt5_ticket)\
                .eq('status', 'open')\
                .execute()
            
            if response.data:
                logger.info(f"Trade updated in Supabase: Ticket {mt5_ticket}, P/L: {profit_loss:.2f}")
                return True
            else:
                logger.warning(f"No open trade found with ticket {mt5_ticket} to update")
                return False
                
        except Exception as e:
            logger.error(f"Error updating trade in Supabase: {e}")
            return False
    
    def get_open_trades(self, symbol: Optional[str] = None) -> list:
        """
        Get all open trades from Supabase.
        
        Args:
            symbol: Optional symbol filter
            
        Returns:
            List of open trades
        """
        if self.client is None:
            return []
        
        try:
            query = self.client.table('trades_taken').select('*').eq('status', 'open')
            
            if symbol:
                query = query.eq('symbol', symbol)
            
            response = query.execute()
            return response.data if response.data else []
            
        except Exception as e:
            logger.error(f"Error fetching open trades from Supabase: {e}")
            return []

