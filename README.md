# VigilSiddhi: Broadcast Encoder

## 1. Installation Setup (Development)

1. **Install Python 3.10+**
2. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
3. **FFmpeg Setup**:
   - Download FFmpeg static build (GPL) for Windows.
   - Place `ffmpeg.exe` and `ffprobe.exe` in the root folder (same level as `main.py`).

## 2. Branding
- Place your logo in the `branding/` folder.
- Rename it to `logo.png` (or .jpg).
- The encoder will automatically pick it up and overlay it on the top-right corner.

## 3. Production Build (Single EXE)

To build the executable for end-users (without admin tools), simply run:

```bash
build.bat
```

Or manually:

```bash
ffmpeg -i branding/logo.png -y branding/logo.ico
pyinstaller --noconsole --onefile --name "VigilSiddhi" --icon "branding/logo.ico" ^
    --add-data "app/static;app/static" ^
    --add-binary "ffmpeg.exe;." ^
    --add-binary "ffprobe.exe;." ^
    --collect-all "yt_dlp" ^
    main.py
```

**Note**: The `tools/` folder (containing `gen_license.py`) is intentionally excluded from the EXE. Keep this script on your secure admin machine only.

## 4. Licensing Process

1. **Get HWID**: Run `VigilSiddhi.exe` on the target machine. Check the **System Status** page or `system.id` for the Hardware ID.
2. **Generate License**: Run `python tools/gen_license.py` on your admin machine.
   - Enter the HWID from the customer.
   - Choose the number of days and max channels allowed.
3. **Deploy**: Place generated `license.lic` next to `VigilSiddhi.exe`.

## 5. Hidden Debug Mode
To enable technical debugging (logs FFmpeg commands and internal errors):
1. Create `logs.json` next to the EXE.
2. Content: `{"level": "debug"}`
3. Restart the application.


