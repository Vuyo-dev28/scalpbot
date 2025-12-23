-- Create trades_taken table in Supabase
-- Run this SQL in your Supabase SQL Editor

CREATE TABLE IF NOT EXISTS trades_taken (
    id BIGSERIAL PRIMARY KEY,
    mt5_ticket BIGINT NOT NULL,
    mt5_deal_id BIGINT,
    symbol VARCHAR(20) NOT NULL,
    order_type VARCHAR(10) NOT NULL CHECK (order_type IN ('BUY', 'SELL')),
    volume DECIMAL(10, 2) NOT NULL,
    entry_price DECIMAL(15, 5) NOT NULL,
    stop_loss DECIMAL(15, 5),
    take_profit DECIMAL(15, 5),
    exit_price DECIMAL(15, 5),
    profit_loss DECIMAL(15, 2),
    profit_loss_pips DECIMAL(10, 2),
    entry_time TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    exit_time TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed', 'cancelled')),
    close_reason VARCHAR(50),
    comment VARCHAR(100),
    magic_number INTEGER,
    account_balance DECIMAL(15, 2),
    account_equity DECIMAL(15, 2),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Create index on mt5_ticket for fast lookups
CREATE INDEX IF NOT EXISTS idx_trades_mt5_ticket ON trades_taken(mt5_ticket);

-- Create index on symbol and status for filtering
CREATE INDEX IF NOT EXISTS idx_trades_symbol_status ON trades_taken(symbol, status);

-- Create index on entry_time for time-based queries
CREATE INDEX IF NOT EXISTS idx_trades_entry_time ON trades_taken(entry_time);

-- Create index on status for filtering open/closed trades
CREATE INDEX IF NOT EXISTS idx_trades_status ON trades_taken(status);

-- Create a function to automatically update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Create trigger to automatically update updated_at
CREATE TRIGGER update_trades_taken_updated_at 
    BEFORE UPDATE ON trades_taken 
    FOR EACH ROW 
    EXECUTE FUNCTION update_updated_at_column();

-- Enable Row Level Security (RLS) - adjust policies as needed
ALTER TABLE trades_taken ENABLE ROW LEVEL SECURITY;

-- Create a policy that allows all operations (adjust based on your security needs)
-- For production, you should create more restrictive policies
CREATE POLICY "Allow all operations for authenticated users" ON trades_taken
    FOR ALL
    USING (true)
    WITH CHECK (true);

