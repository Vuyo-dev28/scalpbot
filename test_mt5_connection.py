"""
MT5 Connection Diagnostic Script
This script helps troubleshoot MT5 connection issues
"""

import MetaTrader5 as mt5
import sys

print("=" * 60)
print("MT5 Connection Diagnostic")
print("=" * 60)

# Step 1: Check if MT5 package is installed
print("\n1. Checking MetaTrader5 package...")
try:
    print(f"   [OK] MetaTrader5 version: {mt5.__version__}")
except:
    print("   [ERROR] MetaTrader5 package not found")
    sys.exit(1)

# Step 2: Try to initialize MT5
print("\n2. Attempting to initialize MT5...")
result = mt5.initialize()

if not result:
    error = mt5.last_error()
    print(f"   [ERROR] Initialization failed!")
    print(f"   Error code: {error[0]}")
    print(f"   Error message: {error[1]}")
    print("\n   Troubleshooting steps:")
    print("   1. Make sure MT5 terminal is installed")
    print("   2. Make sure MT5 terminal is running")
    print("   3. Try logging into MT5 terminal manually first")
    print("   4. Check if MT5 terminal path is correct")
    
    # Try to get MT5 terminal path
    try:
        terminal_path = mt5.terminal_info()
        if terminal_path:
            print(f"\n   MT5 Terminal Path: {terminal_path.path}")
    except:
        pass
    
    sys.exit(1)
else:
    print("   [OK] MT5 initialized successfully")

# Step 3: Get terminal info
print("\n3. Getting terminal information...")
terminal_info = mt5.terminal_info()
if terminal_info:
    print(f"   [OK] Terminal: {terminal_info.name}")
    print(f"   [OK] Company: {terminal_info.company}")
    print(f"   [OK] Path: {terminal_info.path}")
    print(f"   [OK] Data Path: {terminal_info.data_path}")
    print(f"   [OK] Connected: {terminal_info.connected}")
else:
    print("   [ERROR] Failed to get terminal info")

# Step 4: Get account info
print("\n4. Getting account information...")
account_info = mt5.account_info()
if account_info:
    print(f"   [OK] Account Number: {account_info.login}")
    print(f"   [OK] Server: {account_info.server}")
    print(f"   [OK] Balance: {account_info.balance}")
    print(f"   [OK] Equity: {account_info.equity}")
    print(f"   [OK] Company: {account_info.company}")
    print("\n   [SUCCESS] You are connected to MT5!")
    print("\n   You can use these values in config.py:")
    print(f"   'login': {account_info.login},")
    print(f"   'server': '{account_info.server}',")
else:
    print("   [ERROR] Not logged into any account")
    print("   -> Please log into MT5 terminal first, then run this script again")

# Step 5: Get available symbols
print("\n5. Checking available symbols...")
symbols = mt5.symbols_get()
if symbols:
    print(f"   [OK] Found {len(symbols)} symbols")
    print("   Sample symbols:")
    for i, symbol in enumerate(symbols[:5]):
        print(f"      - {symbol.name}")
else:
    print("   [ERROR] No symbols found")

print("\n" + "=" * 60)
mt5.shutdown()
print("Diagnostic complete!")

