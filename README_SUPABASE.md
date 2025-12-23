# Supabase Integration for Trading Bot

This document explains how to set up and use the Supabase integration for storing trading data.

## Setup Instructions

### 1. Create the Database Table

1. Go to your Supabase project dashboard: https://supabase.com/dashboard
2. Navigate to **SQL Editor**
3. Copy and paste the contents of `supabase_migration.sql`
4. Click **Run** to execute the SQL script

This will create the `trades_taken` table with all necessary columns and indexes.

### 2. Configure Environment Variables

The Supabase client uses environment variables. You can set them in two ways:

#### Option A: Environment Variables (Recommended)

Create a `.env` file in your project root:

```env
NEXT_PUBLIC_SUPABASE_URL=https://llmwmvjmssecnylbbpni.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_DEFAULT_KEY=sb_publishable_fbLSG-OXj94i9wVTLoPwSg_hvnHpEcl
```

#### Option B: Hardcode in supabase_client.py

The credentials are already set as defaults in `supabase_client.py`, but using environment variables is more secure.

### 3. Install Dependencies

Make sure you have the Supabase Python client installed:

```bash
pip install -r requirements.txt
```

This will install `supabase>=2.0.0` along with other dependencies.

## How It Works

### Automatic Trade Logging

The trading bot automatically logs all trades to Supabase:

1. **When a trade is opened:**
   - Trade details are logged immediately after successful order placement
   - Includes: ticket, symbol, order type, volume, entry price, SL/TP, etc.

2. **When a trade is closed:**
   - Trade record is updated with exit price, profit/loss, and close reason
   - Close reasons include: `STOP_LOSS`, `TAKE_PROFIT`, `RSI_EXIT`, `MANUAL`

### Database Schema

The `trades_taken` table includes:

- **Trade Identification**: `id`, `mt5_ticket`, `mt5_deal_id`
- **Trade Details**: `symbol`, `order_type`, `volume`, `entry_price`, `exit_price`
- **Risk Management**: `stop_loss`, `take_profit`
- **Performance**: `profit_loss`, `profit_loss_pips`
- **Timestamps**: `entry_time`, `exit_time`, `created_at`, `updated_at`
- **Status**: `status` (open/closed/cancelled)
- **Metadata**: `comment`, `magic_number`, `close_reason`
- **Account Info**: `account_balance`, `account_equity` (snapshot at trade time)

## Querying Trades

### Using Supabase Dashboard

1. Go to **Table Editor** in Supabase dashboard
2. Select `trades_taken` table
3. View, filter, and sort all trades

### Using Python

```python
from supabase_client import SupabaseTradeLogger

logger = SupabaseTradeLogger()

# Get all open trades
open_trades = logger.get_open_trades()

# Get open trades for specific symbol
xauusd_trades = logger.get_open_trades(symbol='XAUUSD')
```

### Using SQL

```sql
-- Get all closed profitable trades
SELECT * FROM trades_taken 
WHERE status = 'closed' AND profit_loss > 0
ORDER BY entry_time DESC;

-- Get win rate
SELECT 
    COUNT(*) FILTER (WHERE profit_loss > 0) * 100.0 / COUNT(*) as win_rate
FROM trades_taken 
WHERE status = 'closed';

-- Get total profit/loss
SELECT 
    SUM(profit_loss) as total_pnl,
    SUM(profit_loss_pips) as total_pips
FROM trades_taken 
WHERE status = 'closed';
```

## Security Notes

- The table uses Row Level Security (RLS)
- Currently, a permissive policy is set (allows all operations)
- **For production**, you should create more restrictive policies based on your authentication needs
- Consider using service role key for server-side operations instead of anon key

## Troubleshooting

### Trades not being logged

1. Check that Supabase client initialized successfully (check logs)
2. Verify environment variables are set correctly
3. Check Supabase dashboard for any errors in the table
4. Ensure the table was created successfully

### Connection errors

- Verify your Supabase URL and key are correct
- Check your internet connection
- Ensure Supabase project is active

## Next Steps

- Set up proper RLS policies for production
- Create dashboards/visualizations using Supabase data
- Set up alerts for specific trade conditions
- Export data for analysis in other tools

