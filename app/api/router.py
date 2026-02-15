from fastapi import APIRouter, HTTPException, UploadFile, File, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from typing import Dict, Any, Optional
import psutil
import time
import logging
import os
import shutil
import sys
import json

from ..core import config, db
from ..core.supervisor import ChannelSupervisor
from ..security.license import LicenseManager

router = APIRouter()
logger = logging.getLogger("Transcoder")

supervisors = {} 
license_mgr = LicenseManager()

class ChannelConfig(BaseModel):
    id: Optional[int] = None
    name: str = "New Channel"
    input: str
    output: str
    interface: Optional[str] = None
    enabled: bool = False
    profile: Dict[str, Any] = {}
    
    # New fields for advanced control (optional, allows UI expansion)
    max_bitrate: Optional[int] = None
    bitrate_mode: Optional[str] = "cbr"
    bufsize: Optional[int] = None
    muxrate: Optional[int] = None

class SystemConfig(BaseModel):
    http_port: int = 8000
    log_level: str = "INFO"


class SystemStatus(BaseModel):
    cpu: float
    memory: float
    uptime: float
    hwid: str
    license: Dict[str, Any]

def init_supervisors():
    """ Load channels from DB on startup """
    channels = db.get_all_channels()
    for ch_data in channels:
        try:
            # Map DB row to Config Dict for Supervisor
            ch_conf = {
                "id": ch_data['id'],
                "name": ch_data['name'],
                "input": ch_data['input_url'],
                "output": ch_data['output_url'],
                "interface": ch_data['interface'],
                "profile": json.loads(ch_data['profile_json']) if ch_data['profile_json'] else {},
                # Broadcaster params
                "bitrate_mode": ch_data['bitrate_mode'],
                "max_bitrate": ch_data['max_bitrate'],
                "bufsize": ch_data['bufsize'],
                "muxrate": ch_data['muxrate'],
            }
            
            # Start if marked auto_start (Active persistence)
            should_start = ch_data['auto_start']

            sv = ChannelSupervisor(ch_conf)
            supervisors[ch_conf['id']] = sv
            
            if should_start:
                sv.start_channel()
        except Exception as e:
            logger.error(f"Failed to init channel {ch_data.get('id')}: {e}")

@router.get("/status", response_model=SystemStatus)
def get_system_status():
    status = license_mgr.validate_strict()
    # Fallback if in-memory hwid is missing
    current_hwid = license_mgr.hwid
    if not current_hwid:
        try:
            with open("system.id", "r") as f:
                 current_hwid = f.read().strip()
        except:
            current_hwid = "UNKNOWN_HWID_ERROR"
            
    return {
        "cpu": psutil.cpu_percent(),
        "memory": psutil.virtual_memory().percent,
        "uptime": time.time() - psutil.boot_time(),
        "hwid": current_hwid,
        "license": {"valid": status.get('valid'), "msg": status.get('msg'), "data": status.get('data', {})}
    }

@router.get("/channels")
def get_channels():
    # Helper to add thumb url if exists
    results = []
    for sv in supervisors.values():
        st = sv.get_status()
        # Check if thumb exists
        thumb_name = f"ch_{st['id']}.jpg"
        abs_thumb_path = config.get_writable_path(os.path.join("thumbs", thumb_name))
        
        # Check if thumb exists AND is fresh (within 15 seconds)
        if os.path.exists(abs_thumb_path):
            file_age = time.time() - os.path.getmtime(abs_thumb_path)
            if file_age < 8:
                # Fresh frame - serve it with a cache-buster
                st['preview_url'] = f"/api/thumbs/{thumb_name}?t={int(time.time())}"
            else:
                st['preview_url'] = None # Stale frame
        else:
            st['preview_url'] = None
        results.append(st)
    return sorted(results, key=lambda x: x['id'])

@router.get("/thumbs/{filename}")
async def get_thumbnail(filename: str):
    """ Serve thumbnails safely by reading into memory first to avoid Content-Length errors """
    # Security: prevent directory traversal
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(400, "Invalid filename")
        
    path = config.get_writable_path(os.path.join("thumbs", filename))
    if not os.path.exists(path):
        raise HTTPException(404, "Thumb not found")
        
    try:
        with open(path, "rb") as f:
            data = f.read()
        return Response(content=data, media_type="image/jpeg")
    except Exception as e:
        raise HTTPException(500, f"Read error: {e}")

@router.post("/channels")
def create_channel(ch: ChannelConfig):
    status = license_mgr.validate_strict()
    if not status.get("valid"): raise HTTPException(403, "License Invalid")
    
    max_channels = status.get('data', {}).get('channels', 0)
    if len(supervisors) >= max_channels: raise HTTPException(403, "Limit reached")

    # Map Config Model to DB Dict
    db_data = {
        "name": ch.name,
        "input_type": "udp" if "udp" in ch.input else "hls", # Simple guess
        "input_url": ch.input,
        "output_type": "udp" if "udp" in ch.output else "srt",
        "output_url": ch.output,
        "interface": ch.interface,
        "profile": ch.profile,
        "bitrate": ch.profile.get('bitrate', 4000), # Fallback, engine parses str safely
        "auto_start": ch.enabled,
        # Extended
        "max_bitrate": ch.max_bitrate,
        "bitrate_mode": ch.bitrate_mode,
        "bufsize": ch.bufsize,
        "muxrate": ch.muxrate
    }
    
    new_id = db.create_channel(db_data)
    
    # Init Supervisor
    ch_conf = db_data.copy()
    ch_conf['id'] = new_id
    # Ensure profile is dict
    if not isinstance(ch_conf['profile'], dict): ch_conf['profile'] = {}
    
    sv = ChannelSupervisor(ch_conf)
    supervisors[new_id] = sv
    
    if ch.enabled:
        sv.start_channel()
    
    return {"status": "created", "id": new_id}

@router.put("/channels/{ch_id}")
def update_channel(ch_id: int, ch: ChannelConfig):
    if ch_id not in supervisors: raise HTTPException(404, "Not Found")
    sv = supervisors[ch_id]
    if sv.status in ["RUNNING", "STARTING"]: raise HTTPException(400, "Stop channel first")

    # Update DB
    db_data = {
        "name": ch.name,
        "input_url": ch.input,
        "output_url": ch.output,
        "interface": ch.interface,
        "profile": ch.profile,
        "auto_start": ch.enabled,
        "max_bitrate": ch.max_bitrate,
        "bitrate_mode": ch.bitrate_mode,
        "bufsize": ch.bufsize,
        "muxrate": ch.muxrate
    }
    
    db.update_channel(ch_id, db_data)
    
    # Update Supervisor Config
    new_conf = db_data.copy()
    new_conf['id'] = ch_id
    new_conf['input'] = ch.input
    new_conf['output'] = ch.output
    # Fix profile if needed (db layer handles json conversion)
    
    sv.update_config(new_conf)
    return {"status": "updated"}

@router.delete("/channels/{ch_id}")
def delete_channel(ch_id: int):
    if ch_id not in supervisors: raise HTTPException(404, "Not Found")
    sv = supervisors[ch_id]
    if sv.status in ["RUNNING", "STARTING"]: raise HTTPException(400, "Stop channel first")
    
    # Remove thumb
    thumb_path = config.get_writable_path(os.path.join("thumbs", f"ch_{ch_id}.jpg"))
    if os.path.exists(thumb_path): os.remove(thumb_path)
    
    # Remove from memory and DB
    del supervisors[ch_id]
    db.delete_channel(ch_id)
    return {"status": "deleted"}

@router.post("/channels/{ch_id}/control")
def control_channel(ch_id: int, action: str):
    if ch_id not in supervisors: raise HTTPException(404, "Not Found")
    try:
        sv = supervisors[ch_id]
        if action == "start":
            if not license_mgr.validate_strict().get('valid'): raise HTTPException(403, "License Invalid")
            sv.start_channel()
        elif action == "stop":
            sv.stop_channel()
        elif action == "restart":
            if not license_mgr.validate_strict().get('valid'): raise HTTPException(403, "License Invalid")
            sv.stop_channel()
            time.sleep(1)
            sv.start_channel()
        
        # Persist desired state (Auto Restart)
        # Using custom SQL to avoid overwriting other fields
        is_enabled = (action in ["start", "restart"])
        conn = db.get_db_connection()
        conn.execute("UPDATE channels SET auto_start = ? WHERE id = ?", (is_enabled, ch_id))
        conn.commit()
        conn.close()
        
        sv.config['auto_start'] = is_enabled
        
        return {"status": "ok"}
    except Exception as e:
         raise HTTPException(500, str(e))

@router.get("/branding/logo")
def get_branding_logo():
    # Logic to find logo in SAME folder as EXE (sys.executable)
    # or current working dir fallback
    base_dirs = [os.getcwd()]
    if getattr(sys, 'frozen', False):
        base_dirs.insert(0, os.path.dirname(sys.executable))
    
    for base in base_dirs:
        # Check root or branding subfolder
        paths = [
            os.path.join(base, "branding"), 
            base 
        ]
        
        for p in paths:
             if os.path.exists(p):
                 for ext in [".png", ".jpg", ".jpeg", ".svg"]:
                     possible = os.path.join(p, "logo" + ext)
                     if os.path.exists(possible):
                         return FileResponse(possible)
    
    # Fallback to internal static if bundled? Or 404
    raise HTTPException(404, "Logo not found")

@router.post("/license/upload")
async def upload_license(file: UploadFile = File(...)):
    try:
        dest_path = config.get_writable_path("license.lic")
            
        with open(dest_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        license_mgr.license_path = dest_path # Update path ref
        status = license_mgr.validate_strict()
    except Exception as e:
        raise HTTPException(500, f"Upload failed: {e}")

@router.get("/settings", response_model=SystemConfig)
def get_settings():
    conf = config.load_config()
    sys_conf = conf.get("system", {})
    return {
        "http_port": sys_conf.get("http_port", 8000),
        "log_level": sys_conf.get("log_level", "INFO")
    }

@router.post("/settings")
def update_settings(settings: SystemConfig):
    conf = config.load_config()
    conf["system"]["http_port"] = settings.http_port
    conf["system"]["log_level"] = settings.log_level
    config.save_config(conf)
    return {"status": "updated", "msg": "Restart required for port change."}

@router.get("/interfaces")
def get_interfaces():
    try:
        data = []
        # Add 0.0.0.0 (All)
        data.append({"name": "All Interfaces (0.0.0.0)", "ip": "0.0.0.0"})
        
        # Get machine interfaces
        addrs = psutil.net_if_addrs()
        for name, snics in addrs.items():
            for snic in snics:
                if snic.family == 2: # AF_INET (IPv4)
                    data.append({"name": f"{name} ({snic.address})", "ip": snic.address})
        return data
    except Exception as e:
        return [{"name": "Error fetching interfaces", "ip": ""}]

