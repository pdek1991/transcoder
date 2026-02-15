# VigilSiddhi Transcoder - User Manual

## 1. Introduction
VigilSiddhi Transcoder is a high-performance, broadcast-grade MPEG-TS transcoding engine designed for reliable 24/7 stream processing. It supports UDP, HTTP, and YouTube inputs with flexible output options and real-time monitoring.

## 2. Getting Started
To start the application, simply run `VigilSiddhi.exe`. Once started, the application will provide a Web UI address (default: `http://127.0.0.1:8000`). Open this address in any modern web browser to manage your channels.

## 3. Managing Channels

### 3.1 Creating a Channel
1. Click the **Add Channel** button (+).
2. **Name**: Provide a friendly name for your stream.
3. **Input URL**: 
   - **UDP**: `udp://239.1.1.1:1234`
   - **HTTP/HLS**: `http://example.com/stream.m3u8`
   - **YouTube**: Paste the full video URL.
4. **Output URL**:
   - **UDP**: `udp://239.1.1.2:5000`
5. **Interface**: (Optional) Specify the IP address of the network interface to use for UDP multicast.
6. **Profile**:
   - **Resolution**: Choose between 1080p, 720p, or SD.
   - **Bitrate**: Set the desired target bitrate (e.g., 4000k for HD).

### 3.2 Starting/Stopping Streams
- Use the **Start/Stop** toggle on each channel card.
- The **Auto-Resume** feature ensures that if the application or computer restarts unexpectedly, all channels that were previously "Started" will automatically resume.

### 3.3 Editing a Channel
To edit a channel, you must first **Stop** the stream. Once stopped, click the **Edit** icon (pencil), make your changes, and save. Then restart the channel.

## 4. System Monitoring
The **Dashboard** provides real-time statistics for each active channel:
- **Bitrate**: Current encoding output speed.
- **FPS**: Frames per second being processed.
- **Speed**: Processing speed relative to real-time (should always be approx 1.0x).
- **CPU/Memory**: Individual resource usage per channel.
- **Preview**: A fresh thumbnail is generated every few seconds to verify video health.

## 5. Licensing & Demo Period
- **Demo Period**: Without a license, the application may operate in a limited demo mode or require a valid license file to start any channels.
- **Activating a License**:
  1. Go to the **System Status** page.
  2. Copy your **Hardware ID (HWID)**.
  3. Send the HWID to your service provider to receive a `license.lic` file.
  4. Upload the license file via the **Upload License** button or place it in the application folder.

## 6. Supported Features
- **Broadcast Standards**: Generates compliant MPEG-TS streams with proper PMT/PCR timing.
- **Auto-Reconnect**: Automatically recovers from source network interruptions.
- **YouTube Discovery**: Dynamically selects the best quality YouTube streams without manual format selection.
- **Glassmorphic UI**: Modern, responsive interface for easy management from any device.
- **Secure Architecture**: Hidden technical logs and sanitized error messages for a clean user experience.

---
*VigilSiddhi Transcoder - Professional Video Processing Made Simple.*
