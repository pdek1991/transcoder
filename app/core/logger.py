import logging
import logging.handlers
import os
from . import config

LOG_DIR = config.get_writable_path("logs", is_dir=True)

def setup_logger():
    conf = config.load_config()
    sys_conf = conf.get("system", {})
    log_level_str = sys_conf.get("log_level", "INFO").upper()
    
    # Check for external logs.json override (Priority)
    debug_mode = config.check_debug_config()
    if not debug_mode:
        debug_mode = sys_conf.get("debug_logging", False)
    
    # If debug_logging is enabled, we override levels to DEBUG
    if debug_mode:
        log_level = logging.DEBUG
    else:
        log_level = getattr(logging, log_level_str, logging.INFO)

    logger = logging.getLogger("Transcoder")
    logger.setLevel(log_level)

    # Console Handler
    ch = logging.StreamHandler()
    ch.setLevel(log_level)
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    ch.setFormatter(formatter)
    
    # File Handler (Rotating)
    fh = logging.handlers.RotatingFileHandler(
        os.path.join(LOG_DIR, "app.log"), maxBytes=5*1024*1024, backupCount=7
    )
    fh.setLevel(log_level)
    fh.setFormatter(formatter)

    # Filter to remove ffmpeg commands from logs if not in debug mode
    class FFmpegSanitizer(logging.Filter):
        def filter(self, record):
            if not debug_mode and isinstance(record.msg, str):
                # Simple replacement for common ffmpeg signs if they leak
                if "ffmpeg" in record.msg.lower():
                    # Mask potential commands/paths
                    record.msg = record.msg.replace("ffmpeg.exe", "Engine").replace("ffmpeg", "Engine")
            return True

    sanitizer = FFmpegSanitizer()
    logger.addFilter(sanitizer)
    logging.getLogger().addFilter(sanitizer)
    
    logger.addHandler(ch)
    logger.addHandler(fh)
    
    return logger

app_logger = setup_logger()
