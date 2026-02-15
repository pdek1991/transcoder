import yt_dlp
import json

url = "https://youtu.be/EQbnJmOqVM0"
ydl_opts = {
    'quiet': True,
    'no_warnings': True,
}

with yt_dlp.YoutubeDL(ydl_opts) as ydl:
    info = ydl.extract_info(url, download=False)
    formats = info.get('formats', [])
    print(f"Total formats: {len(formats)}")
    
    combined = []
    for f in formats:
        if f.get('vcodec') != 'none' and f.get('acodec') != 'none':
            combined.append({
                'format_id': f['format_id'],
                'ext': f['ext'],
                'height': f.get('height'),
                'url': 'EXISTS' if f.get('url') else 'MISSING'
            })
    
    print("Combined Formats found:")
    print(json.dumps(combined, indent=2))
