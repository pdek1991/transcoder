import os
import json
import time
import hashlib
from app.security.fingerprint import get_sys_info
from app.security.license import encrypt_data

print("=========================================")
print("   VIGILSIDDHI LICENSE GENERATOR v1.0    ")
print("=========================================")
print("")

# 1. Read System ID
print("[1] Reading System Fingerprint...")
hwid = ""
if os.path.exists("system.id"):
    with open("system.id", "r") as f:
        hwid = f.read().strip()
    print(f"    > Found system.id: {hwid}")
else:
    print("    > 'system.id' NOT FOUND!")
    print("    > Please run the Main Application once to generate it.")
    manual = input("    > Or enter HWID manually (leave empty to exit): ").strip()
    if not manual:
        exit()
    hwid = manual

print(f"    > Identifiers Used: CPU + Node Name + C: Drive Serial")
print("")

# 2. Ask details
print("[2] Configure License")
try:
    channels = int(input("    > Max Channels allowed (e.g. 4, 8, 16): "))
except:
    channels = 8

type_in = input("    > License Type (p=Permanent, t=Trial) [p]: ").lower()
expiry_ts = "PERMANENT"

if type_in == 't':
    days = int(input("    > Enter valid days (e.g. 30): "))
    # Add to current time
    expiry_ts = time.time() + (days * 86400)
    print(f"    > Expiry set for: {days} days from now")

# 3. Generate
payload = {
    "hwid_hash": hwid, # In real verify, this matches get_sys_info() output which IS the hash
    "channels": channels,
    "expiry": expiry_ts,
    "type": "PERMANENT" if expiry_ts == "PERMANENT" else "TRIAL",
    "created": time.time()
}

print("")
print("[3] Encrypting License...")
try:
    # Using the same encrypt logic from app.security.license
    # We must ensure we can import it. Since this script is in root, it should work via module import.
    enc_data = encrypt_data(json.dumps(payload))
    
    with open("license.lic", "wb") as f:
        f.write(enc_data)
        
    print("    > SUCCESS: 'license.lic' generated.")
    print("    > Copy this file to the target machine folder.")
    
except Exception as e:
    print(f"    > ERROR: {e}")

print("")
input("Press Enter to Exit...")
