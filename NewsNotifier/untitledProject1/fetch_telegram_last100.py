#!/usr/bin/env python3
# Download last N messages from a Telegram channel and save attachments + JSONL metadata.
# Usage: python fetch_telegram_last100.py --channel btsreports --limit 100 --out data/btsreports
import argparse, json, os, sys
from pathlib import Path
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.tl.types import MessageMediaDocument, MessageMediaPhoto

def args_():
    p = argparse.ArgumentParser()
    p.add_argument("--channel", default="btsreports")
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--out", default="data/btsreports")
    return p.parse_args()

def env_():
    load_dotenv()
    api_id = os.getenv("TG_API_ID")
    api_hash = os.getenv("TG_API_HASH")
    if not api_id or not api_hash:
        sys.stderr.write("Missing TG_API_ID or TG_API_HASH in .env\n"); sys.exit(1)
    try: api_id = int(api_id)
    except ValueError: sys.stderr.write("TG_API_ID must be int\n"); sys.exit(1)
    return api_id, api_hash

async def run(channel, limit, out_dir):
    out = Path(out_dir); files = out / "files"; out.mkdir(parents=True, exist_ok=True); files.mkdir(parents=True, exist_ok=True)
    meta_path = out / "messages.jsonl"
    api_id, api_hash = env_()
    session = out / "session_bts"
    client = TelegramClient(str(session), api_id, api_hash)
    if channel.startswith("https://t.me/"): channel = channel.replace("https://t.me/", "").strip("/")
    await client.start()
    processed = 0; downloaded = 0
    async for msg in client.iter_messages(entity=channel, limit=limit):
        processed += 1
        rec = {
            "id": msg.id,
            "date": msg.date.astimezone().isoformat() if msg.date else None,
            "text": msg.message or "",
            "views": msg.views, "forwards": msg.forwards,
            "replies_count": (msg.replies.replies if msg.replies else None),
            "has_document": isinstance(msg.media, MessageMediaDocument),
            "has_photo": isinstance(msg.media, MessageMediaPhoto),
            "file_path": None, "file_name": None, "mime_type": None, "size": None,
            "channel": channel,
        }
        if msg.media and isinstance(msg.media, MessageMediaDocument):
            try:
                suggested = None
                if getattr(msg, "document", None) and getattr(msg.document, "attributes", None):
                    for attr in msg.document.attributes:
                        if getattr(attr, "file_name", None): suggested = attr.file_name; break
                ext = ""
                if suggested and "." in suggested: ext = "." + suggested.split(".")[-1]
                fname = suggested or f"{channel}_{msg.id}{ext}"
                dest = files / fname
                if not dest.exists():
                    await client.download_media(msg, file=str(dest))
                    print(f"Downloaded {fname}")
                rec["file_path"] = str(dest); rec["file_name"] = fname
                rec["mime_type"] = msg.document.mime_type
                rec["size"] = msg.document.size
                downloaded += 1
            except FloodWaitError as fe:
                print(f"Flood wait {fe.seconds}s on message {msg.id}")
            except Exception as e:
                print(f"Download error on {msg.id}: {e}")
        with open(meta_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"Done - messages processed: {processed} - documents downloaded: {downloaded}")
    print(f"Metadata: {meta_path}  Files dir: {files}")

if __name__ == "__main__":
    a = args_()
    import asyncio; asyncio.run(run(a.channel, a.limit, a.out))
