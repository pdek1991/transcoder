import sqlite3
import json
import os
import logging
from datetime import datetime
from .config import get_writable_path
from .models import ChannelModel

DB_PATH = get_writable_path("channels.db")
logger = logging.getLogger("DB")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            input_type TEXT,
            input_url TEXT,
            output_type TEXT,
            output_url TEXT,
            bitrate_mode TEXT,
            bitrate INTEGER,
            max_bitrate INTEGER,
            bufsize INTEGER,
            muxrate INTEGER,
            auto_start BOOLEAN,
            is_running BOOLEAN,
            last_started TIMESTAMP,
            interface TEXT,
            profile_json TEXT
        )
    ''')
    conn.commit()
    conn.close()

def get_all_channels():
    conn = get_db_connection()
    channels = conn.execute('SELECT * FROM channels').fetchall()
    conn.close()
    return [dict(ch) for ch in channels]

def get_channel(ch_id):
    conn = get_db_connection()
    ch = conn.execute('SELECT * FROM channels WHERE id = ?', (ch_id,)).fetchone()
    conn.close()
    return dict(ch) if ch else None

def create_channel(ch_data: dict):
    conn = get_db_connection()
    c = conn.cursor()
    
    # Handle profile dict to json
    profile = ch_data.get('profile', {})
    if isinstance(profile, dict):
        profile = json.dumps(profile)
        
    c.execute('''
        INSERT INTO channels (name, input_type, input_url, output_type, output_url, 
                              bitrate_mode, bitrate, max_bitrate, bufsize, muxrate, 
                              auto_start, is_running, interface, profile_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        ch_data.get('name'), ch_data.get('input_type', 'udp'), ch_data.get('input_url'),
        ch_data.get('output_type', 'udp'), ch_data.get('output_url'),
        ch_data.get('bitrate_mode', 'cbr'), ch_data.get('bitrate'), ch_data.get('max_bitrate'),
        ch_data.get('bufsize'), ch_data.get('muxrate'),
        ch_data.get('auto_start', False), False,
        ch_data.get('interface'), profile
    ))
    new_id = c.lastrowid
    conn.commit()
    conn.close()
    return new_id

def update_channel(ch_id, ch_data: dict):
    conn = get_db_connection()
    c = conn.cursor()
    
    profile = ch_data.get('profile', {})
    if isinstance(profile, dict):
        profile = json.dumps(profile)

    # Dynamic update query
    fields = []
    values = []
    for k, v in ch_data.items():
        if k == 'id': continue
        if k == 'profile': 
            fields.append("profile_json = ?")
            values.append(profile)
        else:
            fields.append(f"{k} = ?")
            values.append(v)
            
    query = f"UPDATE channels SET {', '.join(fields)} WHERE id = ?"
    values.append(ch_id)
    
    c.execute(query, tuple(values))
    conn.commit()
    conn.close()

def update_channel_status(ch_id, is_running):
    conn = get_db_connection()
    c = conn.cursor()
    last_started = datetime.now() if is_running else None
    
    if is_running:
         c.execute('UPDATE channels SET is_running = ?, last_started = ? WHERE id = ?', (True, last_started, ch_id))
    else:
         c.execute('UPDATE channels SET is_running = ? WHERE id = ?', (False, ch_id))
         
    conn.commit()
    conn.close()

def delete_channel(ch_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM channels WHERE id = ?', (ch_id,))
    conn.commit()
    conn.close()

def migrate_legacy_config():
    """ 
    One-time migration: If DB is empty, load from config.json 
    """
    try:
        conn = get_db_connection()
        count = conn.execute("SELECT COUNT(*) FROM channels").fetchone()[0]
        if count == 0:
            # Check for legacy json
            try:
                from . import config
                legacy_data = config.load_config()
                legacy_channels = legacy_data.get("channels", [])
                
                if legacy_channels:
                    logger.info(f"Migrating {len(legacy_channels)} channels from config.json to DB...")
                    for ch in legacy_channels:
                        # Map legacy dict to DB columns
                        create_channel({
                            "name": ch.get("name", "Legacy Channel"),
                            "input_type": "hls" if "http" in ch.get("input", "") else "udp",
                            "input_url": ch.get("input", ""),
                            "output_type": "udp",
                            "output_url": ch.get("output", ""),
                            "interface": ch.get("interface"),
                            "profile": ch.get("profile", {}),
                            "bitrate": ch.get("profile", {}).get("bitrate", 4000),
                            "auto_start": ch.get("enabled", False)
                        })
                    logger.info("Migration complete.")
            except ImportError:
                pass # Config module not ready yet?
            except Exception as e:
                logger.error(f"Migration failed: {e}")
        conn.close()
    except Exception as e:
        logger.error(f"DB Check failed: {e}")

# Initialize and Migrate
init_db()
migrate_legacy_config()
