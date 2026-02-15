import threading
import time
from .ffmpeg_engine import FFmpegEngine
from .logger import app_logger
from . import db

class ChannelSupervisor(threading.Thread):
    def __init__(self, channel_config):
        super().__init__()
        self.config = channel_config
        self.engine = FFmpegEngine(channel_config)
        self.should_run = False
        self.status = "STOPPED"
        self.last_error = ""
        self.zero_bitrate_start = 0

    def update_config(self, new_config):
        self.config = new_config
        # Update DB as well (usually handled by caller, but good to be safe)
        db.update_channel(new_config['id'], new_config)
        
        # Always re-init engine so new config (input/output/interface) is ready for next start
        self.engine = FFmpegEngine(new_config)
        if self.should_run:
            self.stop_channel() # Stop old process if running
            self.start_channel() # Start new process with fresh config

    def start_channel(self):
        self.should_run = True
        db.update_channel_status(self.config['id'], True)
        if not self.is_alive():
            try:
                self.start()
            except RuntimeError:
                pass

    def stop_channel(self):
        self.should_run = False
        db.update_channel_status(self.config['id'], False)
        self.engine.stop()
        self.status = "STOPPED"

    def run(self):
        failure_count = 0
        from ..api.router import license_mgr # Delayed import
        
        while True:
            if self.should_run:
                # Security Check: Licensing
                if not license_mgr.validate_strict().get('valid'):
                    app_logger.warning(f"Ch {self.config['id']} stopped: License Invalid.")
                    self.stop_channel()
                    self.status = "LICENSE EXPIRED"
                    time.sleep(5)
                    continue

                if not self.engine.is_alive():
                    self.status = "STARTING"
                    try:
                        self.engine.run()
                        self.status = "RUNNING"
                        failure_count = 0
                        self.zero_bitrate_start = 0
                        time.sleep(2)
                    except Exception as e:
                        self.status = "ERROR"
                        err_str = str(e)
                        self.last_error = err_str
                        app_logger.error(f"Failed Ch {self.config['id']}: {err_str}")
                        failure_count += 1
                        # Restart after 5 seconds logic (capped at 30s)
                        sleep_time = 5 
                        self.status = f"BACKOFF ({sleep_time}s)"
                        time.sleep(sleep_time)
                else:
                    # Monitor Bitrate
                    stats = self.engine.get_stats()
                    bitrate = stats.get('bitrate', '0')
                    
                    try:
                        # Extract number
                        import re
                        br_val = 0
                        match = re.search(r"([\d\.]+)", str(bitrate))
                        if match: 
                            br_val = float(match.group(1))
                        
                        if br_val <= 0.1: # Practically zero
                            if self.zero_bitrate_start == 0:
                                self.zero_bitrate_start = time.time()
                            elif time.time() - self.zero_bitrate_start > 20:
                                app_logger.warning(f"Ch {self.config['id']} - Zero Bitrate for 20s. Restarting.")
                                self.engine.stop() # Force stop to trigger restart loop
                                self.zero_bitrate_start = 0
                        else:
                            self.zero_bitrate_start = 0
                            
                    except Exception as e:
                        pass

                    time.sleep(2)
            else:
                time.sleep(1)

    def get_status(self):
        stats = self.engine.get_stats()
        return {
            "id": self.config['id'],
            "name": self.config.get('name', f"Channel {self.config['id']}"),
            "status": self.status,
            "input": self.config['input'],
            "output": self.config['output'],
            "interface": self.config.get('interface'),
            "profile": self.config.get('profile', {}),
            "last_error": self.last_error, 
            "stats": stats 
        }

