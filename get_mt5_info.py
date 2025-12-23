"""
Helper script to get your MT5 account information
Run this to find your account number and server name
"""

import MetaTrader5 as mt5

# Initialize MT5 (this will use the account you're logged into in MT5 terminal)
if mt5.initialize():
    print("=" * 60)
    print("MT5 Account Information")
    print("=" * 60)
    
    # Get account info
    account_info = mt5.account_info()
    if account_info:
        print(f"Account Number: {account_info.login}")
        print(f"Server: {account_info.server}")
        print(f"Balance: {account_info.balance}")
        print(f"Equity: {account_info.equity}")
        print(f"Company: {account_info.company}")
        print("=" * 60)
        print("\nCopy these values to your config.py file:")
        print(f"  'login': {account_info.login},")
        print(f"  'server': '{account_info.server}',")
        print("\nNote: You'll need to enter your password manually in config.py")
    else:
        print("Failed to get account info")
    
    mt5.shutdown()
else:
    print("Failed to initialize MT5")
    print("Make sure MT5 terminal is running and you're logged in")

