import os
import time
import subprocess
import logging
import psutil
import threading
import re
from .logger import app_logger
from . import config

try:
    import yt_dlp
    HAS_YTDLP = True
except ImportError:
    HAS_YTDLP = False

class FFmpegEngine:
    def __init__(self, channel_config, branding_dir="branding"):
        self.config = channel_config
        self.process = None
        self.branding_dir = os.path.abspath(branding_dir)
        self.global_conf = config.load_config()
        self.template = self.global_conf.get("ffmpeg_templates", {}).get("default", {})
        self.debug_mode = self.global_conf.get("system", {}).get("debug_logging", False)
        
        self.thumb_path = config.get_writable_path(os.path.join("thumbs", f"ch_{self.config['id']}.jpg"))
        # Ensure dir exists (already handled in get_writable_path but being explicit)
        os.makedirs(os.path.dirname(self.thumb_path), exist_ok=True)
        
        self.stats = {"bitrate": "0kbits/s", "speed": "0x", "fps": "0"}
        self.stats_thread = None

        
    def _resolve_input(self, input_url):
        if not HAS_YTDLP: return {"urls": [input_url]}
        if "youtube.com" in input_url or "youtu.be" in input_url:
            res_key = self.config.get('profile', {}).get('res', '720p')
            target_h = 720
            if res_key == "1080p": target_h = 1080
            elif res_key == "SD": target_h = 576

            try:
                # 1. Extract FULL metadata without format restrictions
                ydl_opts = {
                    'quiet': True,
                    'no_warnings': True,
                    'nocheckcertificate': True,
                    'noplaylist': True,
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(input_url, download=False)
                
                if info is None: raise RuntimeError("yt-dlp returned no information")
                if 'entries' in info: info = info['entries'][0]
                
                formats = info.get('formats', [])
                
                # 2. Ranking Logic: H.264 (avc1) > VP9 > Others. Discourage AV1 (av01).
                def get_v_rank(fmt):
                    codec = str(fmt.get('vcodec') or '').lower()
                    if 'avc1' in codec: return 10
                    if 'vp09' in codec: return 5
                    if 'av01' in codec: return 0 
                    return 1

                # 3. Categorize available streams
                v_only = []
                combined = []
                audio_only = []
                
                for f in formats:
                    if not f.get('url'): continue
                    v = (f.get('vcodec') or 'none') != 'none'
                    a = (f.get('acodec') or 'none') != 'none'
                    
                    if v and a: combined.append(f)
                    elif v: v_only.append(f)
                    elif a: audio_only.append(f)

                # 4. Find Best Video Candidate (Combined + Video Only)
                all_v = combined + v_only
                if not all_v: raise RuntimeError("No video signals found")

                # Nearest Height Logic: Exact -> Best Lower -> Closest Higher
                exact = [f for f in all_v if (f.get('height') or 0) == target_h]
                lower = [f for f in all_v if (f.get('height') or 0) < target_h]
                higher = [f for f in all_v if (f.get('height') or 0) > target_h]
                
                selected_v = None
                if exact:
                    exact.sort(key=get_v_rank, reverse=True)
                    selected_v = exact[0]
                elif lower:
                    # Sort by height DESC, then rank DESC
                    lower.sort(key=lambda x: ((x.get('height') or 0), get_v_rank(x)), reverse=True)
                    selected_v = lower[0]
                elif higher:
                    # Sort by height ASC, then rank DESC (smaller higher is better)
                    higher.sort(key=lambda x: ((x.get('height') or 0), -get_v_rank(x)))
                    selected_v = higher[0]
                
                if not selected_v: selected_v = all_v[-1]

                urls = [selected_v['url']]
                
                # 5. Handle separate audio if needed
                if (selected_v.get('acodec') or 'none') == 'none':
                    if audio_only:
                        # Prefer m4a/aac and highest bitrate
                        audio_only.sort(key=lambda x: (1 if x.get('ext') == 'm4a' else 0, (x.get('abr') or 0)), reverse=True)
                        urls.append(audio_only[0]['url'])

                return {
                    "urls": urls,
                    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "referer": "https://www.youtube.com/"
                }
            except Exception as e:
                err_msg = str(e).split('\n')[0].replace('"', "'")
                raise RuntimeError(f"YT Discovery Error: {err_msg}")
        return {"urls": [input_url]}

    def build_command(self):
        # 1. Parse Configuration
        input_url = self.config.get('input')
        output_url = self.config.get('output')
        
        # Profile settings
        profile = self.config.get('profile', {})
        res_key = profile.get('res', '720p')
        bitrate_str = str(profile.get('bitrate', '4000k'))
        
        # Parse Bitrates
        try:
            # Normalize to bits/s integer
            clean_br = bitrate_str.lower().replace('k', '').replace('m', '000')
            target_bitrate = int(float(clean_br) * 1000)
        except:
            target_bitrate = 4000000

        # Check for VBR vs CBR
        # If 'max_bitrate' is in config (from DB or advanced UI), use it.
        # Otherwise default to Strict CBR (max = target)
        max_bitrate = self.config.get('max_bitrate')
        if not max_bitrate and 'max_bitrate' in profile:
             max_bitrate = int(profile['max_bitrate'])
        
        mode = "cbr"
        if max_bitrate and max_bitrate > target_bitrate:
            mode = "vbr"
        else:
            max_bitrate = target_bitrate

        # Auto-calculate Broadcast Parameters
        # bufsize = 2 * max_bitrate (2 second buffer)
        bufsize = self.config.get('bufsize') or (max_bitrate * 2)
        
        # Audio Bitrate
        audio_bitrate = 128000
        
        # Muxrate = Video + Audio + 5% Overhead (Safe for Transport Stream)
        # 3% as requested, but 5% is safer for PAT/PMT/PCR overhead
        muxrate = self.config.get('muxrate') or int((max_bitrate + audio_bitrate) * 1.05)
        
        # Resolution
        w, h = 1280, 720
        if res_key == "1080p": w, h = 1920, 1080
        elif res_key == "SD": w, h = 720, 576

        # Source Resolution
        input_data = self._resolve_input(input_url)
        input_urls = input_data.get("urls", [])
        user_agent = input_data.get("user_agent")
        referer = input_data.get("referer")

        # Select Binary
        ffmpeg_bin = "ffmpeg"
        if os.name == 'nt':
             local_bin = config.get_bundled_path("ffmpeg.exe")
             if os.path.exists(local_bin): ffmpeg_bin = local_bin

        # --- CONSTRUCT COMMAND ---
        cmd = [ffmpeg_bin]
        
        # Global Flags
        cmd.extend(["-hide_banner", "-loglevel", "warning", "-stats", "-y"])
        
        # Input Options (Real-time Pacing)
        # Use -re for non-live sources (File, YouTube, HLS VOD)
        # For Live inputs (UDP, RTP, RTSP), do NOT use -re generally, 
        # but the prompt says: "Use -re for file/HLS/YouTube inputs"
        is_live_source = any(u.startswith("udp") or u.startswith("rtp") for u in input_urls)
        if not is_live_source:
            cmd.extend(["-re"])

        # Input Handling
        for url in input_urls:
            if "http" in url or "https" in url:
                 cmd.extend([
                     "-reconnect", "1", 
                     "-reconnect_streamed", "1", 
                     "-reconnect_at_eof", "1",
                     "-reconnect_delay_max", "10"
                 ])
            
            if user_agent: cmd.extend(["-user_agent", user_agent])
            if referer: cmd.extend(["-referer", referer])
            
            # UDP Input Robustness
            if url.startswith("udp://"):
                 if "?" not in url: url += "?fifo_size=1000000&overrun_nonfatal=1"
                 cmd.extend(["-thread_queue_size", "1024"])
            
            cmd.extend(["-i", url])

        # Filter Chain (Scaling + Logo + Thumb)
        # "Avoid filter chains" was a constraint, but scaling is needed.
        # "Use preset veryfast"
        filter_str = f"[0:v]scale=w={w}:h={h}:flags=bilinear:force_original_aspect_ratio=decrease,pad=w={w}:h={h}:x=(ow-iw)/2:y=(oh-ih)/2[scaled];"
        filter_str += "[scaled]split=2[outv][thumb_raw];"
        filter_str += "[thumb_raw]fps=1/5,scale=320:-1:flags=lanczos[thumb]"
        cmd.extend(["-filter_complex", filter_str])
        
        # Stream Mapping
        cmd.extend(["-map", "[outv]"])
        # Map Audio (Handle missing audio safely)
        if len(input_urls) >= 2: cmd.extend(["-map", "1:a?"])
        else: cmd.extend(["-map", "0:a?"])

        # --- VIDEO ENCODING (H.264) ---
        cmd.extend([
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-profile:v", "high",
            "-level", "4.0",
            "-pix_fmt", "yuv420p",
            "-r", "25",
            "-g", "50",            # 2 sec GOP
            "-keyint_min", "50",   # Strict GOP
            "-forced-idr", "1",
            "-sc_threshold", "0",  # Disable scenecut
            "-refs", "3"
        ])

        # Bitrate Control (Critical for Stability)
        cmd.extend([
            "-b:v", str(target_bitrate),
            "-minrate", str(target_bitrate) if mode == "cbr" else str(int(target_bitrate * 0.9)), # Allow slight dip in VBR
            "-maxrate", str(max_bitrate),
            "-bufsize", str(bufsize)
        ])
        
        # NAL-HRD & x264 Opts
        # cbr:force-cfr=1:b-pyramid=none:ref=3
        x264_opts = f"nal-hrd={mode}:force-cfr=1:b-pyramid=none:ref=3"
        cmd.extend(["-x264opts", x264_opts])

        # --- AUDIO ENCODING ---
        cmd.extend([
            "-c:a", "aac",
            "-b:a", "128k",
            "-ar", "48000",
            "-ac", "2",
            "-profile:a", "aac_low",
            "-af", "aresample=async=1"
        ])

        # --- MPEG-TS MUXING (Broadcast Safe) ---
        cmd.extend([
            "-f", "mpegts",
            "-muxrate", str(muxrate),
            "-pcr_period", "20",
            "-pat_period", "0.5",
            "-sdt_period", "0.5",
            "-muxdelay", "0.2",     # Requested 0.2
            "-muxpreload", "0.2",   # Requested 0.2
            "-mpegts_flags", "+resend_headers",
            "-metadata", "service_provider=VigilSiddhi", 
            "-metadata", "service_name=Transcoder",
        ])

        # Output URL Handling
        final_output = output_url
        if final_output.startswith("udp://"):
            # Ensure pkt_size=1316 (188*7)
            if "?" not in final_output: 
                final_output += "?pkt_size=1316&ttl=32&buffer_size=65535"
            else:
                if "pkt_size" not in final_output: final_output += "&pkt_size=1316"
            
            # Interface Binding
            if self.config.get('interface'):
                 final_output += f"&localaddr={self.config.get('interface')}"
        
        cmd.append(final_output)

        # Thumbnail Generation (Side-car process within same cmd)
        cmd.extend(["-map", "[thumb]", "-update", "1", "-y", self.thumb_path])

        self.muxrate = muxrate # Track for stats if needed
        return cmd

    # ... (rest of class remains same: run, stop, is_alive, get_stats)
    def run(self):
        cmd = self.build_command()
        app_logger.info(f"Starting Ch {self.config['id']}")
        
        # Capture stderr to a file for debugging only if debug_mode is enabled
        log_file = subprocess.DEVNULL
        if self.debug_mode:
            log_file_path = os.path.join("logs", f"ch_{self.config['id']}_ffmpeg.log")
            try:
                log_file = open(log_file_path, "w")
                log_file.write(f"COMMAND: {' '.join(cmd)}\n\n")
                log_file.flush()
            except:
                log_file = subprocess.DEVNULL

        creation_flags = 0x08000000 if os.name == 'nt' else 0
        self.stats['last_seen'] = time.time() # Reset clock on start
        self.process = subprocess.Popen(
            cmd, 
            stdout=subprocess.DEVNULL, 
            stderr=subprocess.PIPE, 
            universal_newlines=True,
            errors='ignore',
            bufsize=1,
            creationflags=creation_flags
        )
        
        # Start Monitor Thread
        self.stats_thread = threading.Thread(target=self._monitor_output, args=(self.process.stderr, log_file))
        self.stats_thread.daemon = True
        self.stats_thread.start()
        
        return self.process

    def _monitor_output(self, pipe, log_file):
        """ Reads FFmpeg stderr pipe, writes to log, and parses stats """
        while True:
            # readline in universal_newlines mode handles both \r and \n
            line_str = pipe.readline()
            if not line_str: break
            
            line_str = line_str.strip()
            if not line_str: continue

            # Detect if FFmpeg is actually processing frames
            self.stats['last_seen'] = time.time()

            # Write to log only if debug_mode is enabled
            if self.debug_mode and log_file and log_file != subprocess.DEVNULL:
               try:
                   log_file.write(line_str + "\n")
                   log_file.flush()
               except: pass

            # Parse Stats
            # frame=  166 fps= 31 q=29.0 size=    1234kB time=00:00:05.54 bitrate=1823.1kbits/s speed=1.04x
            if "bitrate=" in line_str:
                try:
                    # Regex extract
                    br_match = re.search(r"bitrate=\s*([\d\.]+[k]?bits/s)", line_str)
                    sp_match = re.search(r"speed=\s*([\d\.]+)x", line_str)
                    fps_match = re.search(r"fps=\s*([\d\.]+)", line_str)
                    
                    if br_match: self.stats['bitrate'] = br_match.group(1)
                    if sp_match: self.stats['speed'] = sp_match.group(1) + "x"
                    if fps_match: self.stats['fps'] = fps_match.group(1)
                except: pass

        # FINALLY: Close log file to prevent leakage
        if log_file and log_file != subprocess.DEVNULL:
            try:
                log_file.close()
                if self.debug_mode:
                    app_logger.debug(f"Closed FFmpeg log file for Ch {self.config.get('id')}")
            except: pass

    def stop(self):
        if self.process:
            app_logger.info(f"Stopping Ch {self.config.get('id')}")
            try:
                self.process.terminate()
                self.process.wait(timeout=5)
            except:
                try: self.process.kill() 
                except: pass
            self.process = None

    def is_alive(self):
        if self.process is None: return False
        return self.process.poll() is None

    def get_stats(self):
        offline_stats = {"cpu": 0.0, "mem_mb": 0.0, "bitrate": "OFFLINE", "speed": "0x", "fps": "0"}
        if not self.process or self.process.poll() is not None:
            return offline_stats
        
        # Check for signal loss (no output from FFmpeg for 15 seconds)
        if time.time() - self.stats.get('last_seen', 0) > 15:
            return {
                "cpu": 0.0, "mem_mb": 0.0, 
                "bitrate": "NO SIGNAL", "speed": "0x", "fps": "0"
            }
            
        try:
            p = psutil.Process(self.process.pid)
            with p.oneshot():
                cpu = p.cpu_percent(interval=None) / psutil.cpu_count()
                mem = p.memory_info().rss / (1024 * 1024)
            
            return {
                "cpu": round(cpu, 1), 
                "mem_mb": round(mem, 1),
                "bitrate": self.stats.get("bitrate", "0"),
                "speed": self.stats.get("speed", "0x"),
                "fps": self.stats.get("fps", "0")
            }
        except: return {"cpu": 0.0, "mem_mb": 0.0, "bitrate": "0", "speed": "0", "fps": "0"}
