import json
import os
import sys
import shutil
import logging
import subprocess
import ctypes

def check_gpu_support():
    """ Check if NVIDIA NVENC is available via FFmpeg """
    try:
        from .config import get_bundled_path
        ffmpeg_bin = get_bundled_path("ffmpeg.exe")
        if not os.path.exists(ffmpeg_bin): ffmpeg_bin = "ffmpeg"
        
        # Test for h264_nvenc encoder
        cmd = [ffmpeg_bin, "-encoders"]
        output = subprocess.check_output(cmd, stderr=subprocess.STDOUT).decode()
        return "h264_nvenc" in output
    except:
        return False

def setup_windows_hosts():
    """ Add vigilsiddhi.com to Windows hosts file (requires Admin) """
    if os.name != 'nt': return
    
    host_entry = "127.0.0.1 vigilsiddhi.com\n"
    hosts_path = r"C:\Windows\System32\drivers\etc\hosts"
    
    try:
        with open(hosts_path, "r") as f:
            content = f.read()
        
        if "vigilsiddhi.com" not in content:
            # Check if we have admin rights to write
            if ctypes.windll.shell32.IsUserAnAdmin():
                with open(hosts_path, "a") as f:
                    f.write(f"\n# VigilSiddhi Transcoder Entry\n{host_entry}")
                logging.info("Added vigilsiddhi.com to hosts file.")
            else:
                logging.warning("Not running as Admin. Cannot add vigilsiddhi.com to hosts file.")
    except Exception as e:
        logging.error(f"Failed to update hosts file: {e}")

def get_bundled_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)

def get_writable_path(relative_path, is_dir=False):
    """ Get path to writable file/dir next to EXE or in current dir """
    if getattr(sys, 'frozen', False):
        base_path = os.path.dirname(sys.executable)
    else:
        base_path = os.path.abspath(".")
    
    target = os.path.join(base_path, relative_path)
    
    if is_dir:
        os.makedirs(target, exist_ok=True)
    else:
        # For files, ensure the parent directory exists
        os.makedirs(os.path.dirname(target), exist_ok=True)
        
    return target

def check_debug_config():
    """ 
    Check for logs.json next to EXE. 
    Format: {"level": "debug"}
    """
    debug_file = get_writable_path("logs.json")
    if os.path.exists(debug_file):
        try:
            with open(debug_file, "r") as f:
                data = json.load(f)
                return str(data.get("level", "")).lower() == "debug"
        except:
            pass
    return False

def _init_paths():
    global CONFIG_FILE, STATE_FILE
    CONFIG_FILE = get_writable_path("config.json")
    STATE_FILE = get_writable_path("state.json")

_init_paths()

DEFAULT_CONFIG = {
    "system": {
        "log_level": "INFO",
        "debug_logging": False,
        "http_port": 8000,
        "auto_start": True
    },
    "ffmpeg_templates": {
        "default": {
            "global_opts": ["-hide_banner", "-loglevel", "warning", "-stats"],
            # Input opts handled dynamically based on protocol
            "input_opts": ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"], 
            "filter_complex":  "[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2[outv]",
            "video_codec": "libx264",
            "video_opts": ["-preset", "veryfast", "-profile:v", "high", "-level", "4.1"],
            "audio_codec": "aac",
            "audio_opts": ["-b:a", "128k", "-ac", "2"],
            "output_format": "mpegts"
        }
    },
    "channels": []
}

def load_config():
    if not os.path.exists(CONFIG_FILE):
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG
    
    try:
        with open(CONFIG_FILE, "r") as f:
            data = json.load(f)
            # Ensure templates exist for old configs
            if "ffmpeg_templates" not in data:
                data["ffmpeg_templates"] = DEFAULT_CONFIG["ffmpeg_templates"]
            return data
    except:
        shutil.copy(CONFIG_FILE, CONFIG_FILE + ".bak")
        return DEFAULT_CONFIG

def save_config(data):
    with open(CONFIG_FILE, "w") as f:
        json.dump(data, f, indent=4)

def update_channel_config(channel_id, new_conf):
    data = load_config()
    found = False
    for i, ch in enumerate(data["channels"]):
        if ch["id"] == channel_id:
            data["channels"][i] = new_conf
            found = True
            break
    if not found:
        data["channels"].append(new_conf)
    
    save_config(data)

def delete_channel_config(channel_id):
    data = load_config()
    data["channels"] = [ch for ch in data["channels"] if ch["id"] != channel_id]
    save_config(data)

# -- State Management for Auto-Resume --

def save_running_state(running_ids):
    """
    Saves the IDs of channels that are currently RUNNING.
    This is called whenever a channel is started or stopped.
    """
    try:
        with open(STATE_FILE, "w") as f:
            json.dump(running_ids, f)
    except Exception as e:
        print(f"Failed to save state: {e}")

def load_running_state():
    if not os.path.exists(STATE_FILE):
        return []
    try:
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    except:
        return []
