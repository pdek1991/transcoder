# VigilSiddhi Transcoder - System Architecture & Design

## 1. High Level Architecture

The system follows a micro-service inspired monolithic architecture optimized for low-latency video processing.

### Components
1.  **FastAPI Backend (Control Plane)**
    *   REST API for UI and Management.
    *   Process Orchestration.
    *   State Management (SQLite).
    *   System Health Monitoring.

2.  **FFmpeg Engine (Data Plane)**
    *   Independent process per channel.
    *   High-priority real-time thread.
    *   Direct Hardware interaction (if NVENC is enabled).
    *   Output: UDP/MPEG-TS (Multicast) or SRT.

3.  **Watchdog & Supervisor (Reliability Plane)**
    *   **Channel Supervisor**: Thread-per-channel monitor embedded in Backend. Handles restart loops and smooth error recovery.
    *   **Bitrate Guard**: Monitors FFmpeg stderr in real-time. If bitrate drops to 0 for 20s, forcibly restarts the specific channel.
    *   **System Watchdog**: Background service ensuring the Supervisor threads themselves are alive.

4.  **Database (Persistence)**
    *   SQLite based `channels.db`.
    *   Stores configuration, runtime state (`auto_start`), and last known errors.
    *   Zero-config, serverless, file-based persistence for easy backup.

## 2. Low Level Design (LLD)

### Class Structure
*   **`FFmpegEngine` (app/core/ffmpeg_engine.py)**:
    *   Encapsulates the `subprocess.Popen` logic.
    *   Parses configuration into complex command-line arguments.
    *   Implements the "Strict CBR" and "Controlled VBR" logic.
    *   Parses stdout/stderr for stats (`bitrate=... speed=...`).

*   **`ChannelSupervisor` (app/core/supervisor.py)**:
    *   Managed by `router.py` (Lifecycle: Create, Start, Stop, Update).
    *   Runs a permanent loop `run()` as a `threading.Thread`.
    *   State Machine: `STOPPED` -> `STARTING` -> `RUNNING` -> `ERROR` -> `BACKOFF`.
    *   Directly updates `db.py` when state changes.

*   **`SystemWatchdog` (app/core/watchdog.py)**:
    *   Singleton thread.
    *   Scanning registry of Supervisors.
    *   Last line of defense against code errors in Supervisors.

### Data Flow
1.  **Start Request**: User (UI) -> API -> `db.update(running=True)` -> `Supervisor.start()` -> `FFmpegEngine.run()`.
2.  **Monitoring**: FFmpeg Process (Stderr) -> `FFmpegEngine` (Regex Parse) -> `Supervisor` (Threshold Check) -> API Polling Endpoint.
3.  **Crash Recovery**: FFmpeg Dies -> `Supervisor` detects `process.poll() is not None` -> Logic waits 5s -> `FFmpegEngine.run()`.

## 3. Burst Smoothing & Bitrate Stabilization

### Why Bitrate Fluctuates?
Standard FFmpeg (without tuning) is aggressive. It buffers frames and flushes them in bursts to maximize CPU efficiency. This causes:
*   **Microbursts**: 100Mbps spike for 10ms, then 0mbps for 90ms.
*   **Switch Buffer Overflow**: Network switches drop packets during the 100Mbps spike.
*   **PCR Jitter**: Timeing information (PCR) fluctuates, causing TV decoders to lose sync (lip-sync issues).

### How We Fix It (The "Broadcast Safe" Recipe)

1.  **Constant Mux Rate (`-muxrate`)**:
    We force the Output Transport Stream (TS) to *always* be generated at a fixed rate (e.g., 6.5Mbps for a 6Mbps video).
    *   *Effect*: If video is low motion (low size), FFmpeg inserts **Null Packets** (stuffing) to fill the void. The network sees a flat line.

2.  **Video Buffering Verifier (`-bufsize` & `-maxrate`)**:
    We limit the decoder buffer size (`nal-hrd=cbr`).
    *   *Effect*: forces the encoder to drop quality slightly in high-motion scenes to stay strictly below the limit, preventing "I-Frame Spikes".

3.  **Real-Time Pacing (`-re`)**:
    For file/YouTube inputs, we read the input at 1x speed.
    *   *Effect*: Prevents FFmpeg from transcoding a 1-hour file in 5 minutes (which would flood the network).

4.  **Mux Delay & Preload (`-muxdelay 0.2`)**:
    We tell the Multiplexer to hold data for 0.2s before sending.
    *   *Effect*: Matches standard hardware encoder latency, allowing for smoother packet pacing.

5.  **Packet Size 1316**:
    MPEG-TS packets are 188 bytes. 7 x 188 = 1316 bytes.
    *   *Effect*: Fits perfectly in a standard Ethernet MTU (1500), preventing IP Fragmentation which causes packet loss on UDP.

6.  **PCR Period (`-pcr_period 20`)**:
    We re-stamp the clock every 20ms.
    *   *Effect*: Decoders lock their clock faster and don't drift (avoids AV sync issues).

## 4. Deployment Instructions (Linux Systemd)

For a production Indian Cable Headend environment (Ubuntu 22.04 LTS recommended):

1.  **Install Dependencies**:
    ```bash
    sudo apt update && sudo apt install -y python3-pip python3-venv ffmpeg
    ```

2.  **Setup Application**:
    ```bash
    mkdir -p /opt/vigilsiddhi
    cd /opt/vigilsiddhi
    # Copy source code here...
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    ```

3.  **Create Systemd Service**:
    File: `/etc/systemd/system/transcoder.service`

    ```ini
    [Unit]
    Description=VigilSiddhi Broadcast Transcoder
    After=network-online.target
    Wants=network-online.target

    [Service]
    User=root
    WorkingDirectory=/opt/vigilsiddhi
    ExecStart=/opt/vigilsiddhi/venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
    Restart=always
    RestartSec=5
    
    # Increase Open File Limits for High Channel Count
    LimitNOFILE=65535
    
    # Real-time priority (optional, careful with CPU starvation)
    # CPUSchedulingPolicy=fifo
    # CPUSchedulingPriority=10

    [Install]
    WantedBy=multi-user.target
    ```

4.  **Enable & Start**:
    ```bash
    sudo systemctl daemon-reload
    sudo systemctl enable transcoder
    sudo systemctl start transcoder
    sudo systemctl status transcoder
    ```

5.  **Tuning Network (Sysctl)**:
    Add to `/etc/sysctl.conf`:
    ```
    net.core.rmem_max=26214400
    net.core.rmem_default=26214400
    net.core.wmem_max=26214400
    net.core.wmem_default=26214400
    ```
    Run `sudo sysctl -p`.
