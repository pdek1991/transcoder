import time
import os
import threading
import logging

logger = logging.getLogger("Watchdog")

class SecurityWatchdog:
    def __init__(self, check_interval=300):
        self.check_interval = check_interval
        self.last_known_time_file = ".sys_time_cache"
        self.running = False
        self.lock_func = None

    def start(self, on_tamper_callback):
        self.lock_func = on_tamper_callback
        self.running = True
        self.thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.thread.start()

    def _monitor_loop(self):
        while self.running:
            self._check_time_integrity()
            time.sleep(self.check_interval)

    def _check_time_integrity(self):
        """
        Ensures the system clock hasn't been moved backwards to extend a license.
        """
        current_time = time.time()
        last_time = 0.0

        if os.path.exists(self.last_known_time_file):
            try:
                with open(self.last_known_time_file, "r") as f:
                    # Simple obfuscation could be added here
                    last_time = float(f.read().strip())
            except:
                pass # file corrupted, reset might be safe or alert

        # Allow a small buffer for clock drift or restart inconsistencies (e.g. 60 seconds)
        if current_time < (last_time - 300): 
            logger.critical("TIME TAMPERING DETECTED! System clock moved backwards.")
            if self.lock_func:
                self.lock_func("Time Tampering Detected. Application Locked.")
        
        # Update file
        try:
            with open(self.last_known_time_file, "w") as f:
                f.write(str(current_time))
        except Exception as e:
            logger.error(f"Failed to update security timestamp: {e}")
