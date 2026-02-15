import sys
import os
import time
import json
import base64
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

# MUST MATCH APP CONSTANTS
MASTER_SALT = b'BROADCAST_SYSTEM_SECURE_SALT_2026'
MASTER_PASSWORD = b'SuperSecretMasterKeyForTranscoderApp'

def generate_key():
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=MASTER_SALT,
        iterations=100000,
    )
    return base64.urlsafe_b64encode(kdf.derive(MASTER_PASSWORD))

def create_license(hwid, channels, days=None):
    key = generate_key()
    f = Fernet(key)
    
    payload = {
        "hwid": hwid,
        "channels": int(channels),
        "generated_at": time.time(),
        "expiry": (time.time() + float(days) * 86400) if days else "PERMANENT",
        "type": "TEMPORARY" if days else "PERMANENT"
    }
    
    print(f"\n[INFO] Payload to Encrypt: {payload}")
    
    encrypted = f.encrypt(json.dumps(payload).encode())
    
    fname = f"license_{hwid[:8]}.lic"
    with open(fname, "wb") as file:
        file.write(encrypted)
        
    print(f"[SUCCESS] License created: {fname}")

if __name__ == "__main__":
    print("--- TRANSCODER LICENSE GENERATOR ---")
    t_hwid = input("Target HWID: ").strip()
    t_chan = input("Channels (2/4/8): ").strip()
    t_days = input("Validity Days (Enter for Permanent): ").strip()
    
    create_license(t_hwid, t_chan, t_days if t_days else None)
