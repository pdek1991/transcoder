import threading
import time
import logging
from typing import Dict
from .supervisor import ChannelSupervisor

logger = logging.getLogger("Watchdog")

class SystemWatchdog(threading.Thread):
    def __init__(self, supervisors: Dict[int, ChannelSupervisor]):
        super().__init__()
        self.supervisors = supervisors
        self.daemon = True
        self.running = True

    def run(self):
        logger.info("System Watchdog Started")
        while self.running:
            try:
                # Check for dead supervisor threads
                for ch_id, sv in list(self.supervisors.items()):
                    if sv.should_run and not sv.is_alive():
                        logger.critical(f"Supervisor thread for Ch {ch_id} died unexpectedly. Restarting.")
                        try:
                            # Re-create supervisor to clear state
                            current_conf = sv.config
                            new_sv = ChannelSupervisor(current_conf)
                            new_sv.should_run = True # Preserve intent
                            
                            # Update reference in dict
                            self.supervisors[ch_id] = new_sv
                            
                            # Start
                            new_sv.start_channel()
                        except Exception as e:
                            logger.error(f"Failed to revive Ch {ch_id}: {e}")
                
            except Exception as e:
                logger.error(f"Watchdog Loop Error: {e}")
            
            time.sleep(10)

def start_watchdog(supervisors):
    wd = SystemWatchdog(supervisors)
    wd.start()
    return wd
