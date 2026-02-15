import yt_dlp
import json

url = "https://youtu.be/EQbnJmOqVM0"
ydl_opts = {
    'quiet': True,
    'no_warnings': True,
}

with yt_dlp.YoutubeDL(ydl_opts) as ydl:
    info = ydl.extract_info(url, download=False)
    print(f"Manifest URL: {info.get('manifest_url')}")
    print(f"HLS URL: {info.get('hls_url')}")
    
    # Check if any format has 'protocol' like 'm3u8'
    m3u8_formats = []
    for f in info.get('formats', []):
        if 'm3u8' in f.get('protocol', '').lower():
             m3u8_formats.append({
                 'format_id': f['format_id'],
                 'ext': f['ext'],
                 'height': f.get('height'),
                 'vcodec': f.get('vcodec'),
                 'acodec': f.get('acodec')
             })
    
    print(f"Found {len(m3u8_formats)} m3u8 formats.")
    if m3u8_formats:
        print(json.dumps(m3u8_formats[:5], indent=2))
