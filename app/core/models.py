from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from datetime import datetime

class ChannelModel(BaseModel):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = "New Channel"
    input_type: str = "udp"  # udp, srt, hls, youtube
    input_url: str
    output_type: str = "udp" # udp, srt
    output_url: str
    bitrate_mode: str = "cbr" # cbr, vbr
    bitrate: int = 4000000 # in bps
    max_bitrate: Optional[int] = None
    bufsize: Optional[int] = None
    muxrate: Optional[int] = None
    auto_start: bool = False
    is_running: bool = False
    last_started: Optional[datetime] = None
    interface: Optional[str] = None
    
    # Legacy support
    profile: Optional[Dict[str, Any]] = {}

    class Config:
        orm_mode = True
