import json
import time
import base64
import os
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from .fingerprint import get_sys_info
from ..core import config

MASTER_SALT = b'BROADCAST_SYSTEM_SECURE_SALT_2026' 
MASTER_PASSWORD = b'SuperSecretMasterKeyForTranscoderApp'


# generate_license_file removed and moved to tools/gen_license.py for security.

class LicenseManager:
    def __init__(self, license_path=None):
        if license_path is None:
            self.license_path = config.get_writable_path("license.lic")
        else:
            self.license_path = license_path
            
        self.hwid = get_sys_info()
        self.demo_marker = config.get_writable_path(".sys_cache_d")

    def get_transport_key(self):
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=MASTER_SALT,
            iterations=100000,
        )
        return base64.urlsafe_b64encode(kdf.derive(MASTER_PASSWORD))

    def validate_strict(self):
        """
        Main entry point for license checks.
        Returns dict with keys: valid (bool), msg (str), data (dict)
        """
        # 1. No license file -> Check Demo
        if not os.path.exists(self.license_path):
             return self._check_demo()
             
        # 2. License File exists -> Validate
        try:
            key = self.get_transport_key()
            with open(self.license_path, "rb") as f:
                data = f.read()
            fnet = Fernet(key)
            payload = json.loads(fnet.decrypt(data))
            
            # HWID Check
            if payload.get('hwid') != self.hwid:
                return {"valid": False, "msg": "HWID Mismatch: License belongs to another system.", "data": {}}
            
            # Expiry Check
            expiry = payload.get('expiry')
            if expiry != "PERMANENT":
                if time.time() > float(expiry):
                     return {"valid": False, "msg": "License Expired", "data": payload}
            
            payload['type'] = payload.get('type', 'PERMANENT')
            return {"valid": True, "data": payload, "msg": "Licensed (Professional)"}
            
        except Exception as e:
            return {"valid": False, "msg": f"License Corrupted: {str(e)}", "data": {}}

    def _check_demo(self):
        """
        Manages the 15-day Demo timer.
        """
        current_time = time.time()
        start_time = 0.0
        
        # Check existence
        if not os.path.exists(self.demo_marker):
            # First run
            try:
                # Obfuscate timestamp to prevent easy reset
                val = str(int(current_time * 100))
                obf = base64.b64encode(val.encode()).decode()
                with open(self.demo_marker, "w") as f:
                    f.write(obf)
                start_time = current_time
            except Exception as e:
                return {"valid": False, "msg": f"Filesystem Error: {e}", "data": {}}
        else:
            # Subsequent runs
            try:
                with open(self.demo_marker, "r") as f:
                    obf = f.read().strip()
                    val = base64.b64decode(obf).decode()
                    start_time = float(val) / 100.0
            except:
                # Corrupted marker => Tampering assumed
                return {"valid": False, "msg": "Demo Data Corrupted", "data": {}}

        # Calculate limits
        elapsed = current_time - start_time
        # 10 Days in seconds = 10 * 24 * 60 * 60 = 864,000
        limit = 864000
        
        remaining = limit - elapsed
        
        if remaining > 0:
            expiry_ts = start_time + limit
            return {
                "valid": True, 
                "msg": f"DEMO MODE ({int(remaining/86400)} days left)", 
                "data": {
                    "type": "DEMO", 
                    "channels": 4, # Reduced demo capacity
                    "expiry": expiry_ts
                }
            }
        else:
            return {
                "valid": False, 
                "msg": "DEMO EXPIRED. Please purchase a license.", 
                "data": {
                     "type": "EXPIRED",
                     "channels": 0,
                     "expiry": start_time + limit
                }
            }
