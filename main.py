from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
import uvicorn
import logging
import os
import sys
import signal

# Ensure app path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.core import config, logger
from app.api import router
from app.core.supervisor import ChannelSupervisor
from app.security.fingerprint import generate_system_id_file
from app.api.router import init_supervisors
import argparse
import tempfile
import threading
import time
import psutil
import sys

# Remove gen-license import from here if it was dynamic


app = FastAPI()

# Mount Static
static_path = config.get_bundled_path("app/static")
app.mount("/static", StaticFiles(directory=static_path), name="static")

# Mount Dynamic Thumbs (Handled via API for stability)
# thumbs_path = config.get_writable_path("thumbs", is_dir=True)
# app.mount("/thumbs", StaticFiles(directory=thumbs_path), name="thumbs")

# Mount API
app.include_router(router.router, prefix="/api")

@app.get("/")
def root():
    return RedirectResponse(url="/static/index.html")

def bootstrap():
    # 0. Setup Window Hosts (vigilsiddhi.com)
    config.setup_windows_hosts()
    
    # 1. Generate System ID (Hardware Fingerprint)
    hwid_path = config.get_writable_path("system.id")
    hwid = generate_system_id_file(hwid_path)
    logging.info(f"System HWID: {hwid}")
    
    # 2. Init Config
    config.load_config()
    
    # 3. Start Supervisors (Resume State)
    init_supervisors()



if __name__ == "__main__":
    # Fix for PyInstaller --noconsole mode where stdout/stderr are None
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")

    # Single Instance Check
    try:
        # Simple lock file implementation
        lock_file = os.path.join(tempfile.gettempdir(), "vigilsiddhi_transcoder.lock")
        if os.path.exists(lock_file):
            try:
                # Check if process is actually running
                with open(lock_file, 'r') as f:
                    pid = int(f.read().strip())
                if psutil.pid_exists(pid):
                     print(f"Another instance is already running (PID {pid}). Exiting.")
                     sys.exit(1)
                else:
                     print("Found stale lock file. Cleaning up.")
                     os.remove(lock_file)
            except:
                # If we cant read PID or file is weird, try to remove
                try: os.remove(lock_file)
                except: pass
        
        # Create lock
        f = open(lock_file, 'w')
        f.write(str(os.getpid()))
        f.flush()
        
        # Keep file open global ref
        import atexit
        def remove_lock():
            try:
                f.close()
                os.remove(lock_file)
            except: pass
        atexit.register(remove_lock)
        
    except Exception as e:
        print(f"Startup Warning (Lock): {e}")
        # Don't exit on lock fail in dev, just warn
        
    bootstrap()
    
    # Start License Enforcer Background Task
    from app.api.router import license_mgr, supervisors

    def license_enforcer():
        while True:
            try:
                status = license_mgr.validate_strict()
                if not status['valid']:
                    for ch_id, sv in list(supervisors.items()):
                        if sv.status in ["RUNNING", "STARTING"]:
                            logging.warning(f"License Expired/Invalid ({status['msg']}). Stopping Ch {ch_id}")
                            sv.stop_channel()
            except Exception as e:
                logging.error(f"License Enforcer Error: {e}")
            time.sleep(60) # Check every minute

    enforcer_thread = threading.Thread(target=license_enforcer, daemon=True)
    enforcer_thread.start()

    conf = config.load_config()
    port = conf['system'].get('http_port', 8000)
    print(f"WEB UI: http://127.0.0.1:{port}")
    # Signal handling for clean exit
    def graceful_exit(sig, frame):
        print("\nShutting down VigilSiddhi...")
        for ch_id, sv in list(supervisors.items()):
            sv.stop_channel()
        sys.exit(0)

    signal.signal(signal.SIGINT, graceful_exit)
    signal.signal(signal.SIGTERM, graceful_exit)

    uvicorn.run(app, host="0.0.0.0", port=port, log_level="error")
