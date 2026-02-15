import platform
import subprocess
import hashlib
import os

def get_sys_info():
    """
    Gather HARDWARE identifiers (BIOS UUID / Motherboard Serial) 
    that persist even after OS reinstallation/format.
    """
    hardware_ids = []
    
    if os.name == 'nt':
        try:
            # 1. Motherboard Serial Number
            cmd = "wmic baseboard get serialnumber"
            output = subprocess.check_output(cmd, shell=True).decode()
            serial = output.split('\n')[1].strip()
            if serial and "To be filled" not in serial:
                hardware_ids.append(serial)
            
            # 2. BIOS UUID (Main unique identifier)
            cmd = "wmic csproduct get uuid"
            output = subprocess.check_output(cmd, shell=True).decode()
            uuid = output.split('\n')[1].strip()
            if uuid:
                hardware_ids.append(uuid)
        except: 
            # Fallback to a broader but less stable set if WMIC fails
            hardware_ids.append(platform.node())
            hardware_ids.append(platform.processor())
    else:
        # Linux/Mac fallback (simplified)
        hardware_ids.append(platform.node())
        hardware_ids.append(platform.machine())

    # Create a unique hash
    raw_id = "|".join(hardware_ids)
    if not hardware_ids:
        raw_id = "GENERIC_FALLBACK_ID"
        
    return hashlib.sha256(raw_id.encode()).hexdigest()

def generate_system_id_file(custom_path=None):
    """
    Generates system.id file.
    Returns the calculated HWID.
    """
    hwid = get_sys_info()
    path = custom_path or "system.id"
    try:
        with open(path, "w") as f:
            f.write(hwid)
    except:
        pass
    return hwid
