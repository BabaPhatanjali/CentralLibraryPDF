#!/usr/bin/env python3
# Script to download all files from a specified Telegram channel.

import json
import os
import sys
import asyncio
import hashlib
import logging
import time
from pathlib import Path
from broker_delta.storage import create_storage
from broker_delta.logging_utils import setup_logging, log_struct
from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.tl.types import MessageMediaDocument
from telethon.sessions import StringSession

logger = logging.getLogger()

async def download_all_files():
    # Load environment variables from .env file
    from dotenv import load_dotenv
    load_dotenv()

    # Read env vars
    api_id = int(os.getenv("TG_API_ID", 0))
    api_hash = os.getenv("TG_API_HASH", "")
    session_str = os.getenv("TG_STRING_SESSION", "")
    channel = "CentralLibraryPDF"  # Hardset for this script
    out_dir = Path(os.getenv("OUT_DIR", f"data/{channel}"))
    poll_limit = int(os.getenv("POLL_LIMIT", 10000))  # Increase for all files
    dry_run = os.getenv("DRY_RUN", "0") == "1"

    # Setup dirs
    out_dir.mkdir(parents=True, exist_ok=True)

    # Session
    if session_str:
        session = StringSession(session_str)
    else:
        session = out_dir / "telethon.session"

    client = TelegramClient(session, api_id, api_hash)

    try:
        await client.start()
        log_struct(logger, logging.INFO, "start", f"Downloaded started for {channel}")
    except Exception as e:
        log_struct(logger, logging.ERROR, "error", f"Failed to start client: {e}")
        sys.exit(1)

    storage = create_storage(out_dir)

    chan_downloaded = 0
    start_time = time.time()

    # Files for this channel
    chan_out_dir = out_dir / channel
    chan_out_dir.mkdir(parents=True, exist_ok=True)
    storage_chan = create_storage(chan_out_dir)

    jsonl_path = chan_out_dir / "messages.jsonl"
    jsonl_valid = open(jsonl_path, "a", encoding="utf-8") if not dry_run else None

    try:
        # To get all messages, use pagination since iter_messages limits
        running = True
        offset_id = None  # Start from the most recent
        total_processed = 0

        while running:
            messages = []
            try:
                async for msg in client.iter_messages(channel, limit=poll_limit, offset_id=offset_id, reverse=False):
                    messages.append(msg)
                    if len(messages) >= poll_limit:
                        break
            except Exception as e:
                log_struct(logger, logging.ERROR, "error", f"Failed to fetch messages: {e}")
                running = False
                break

            if not messages:
                running = False
                break

            # Set offset_id to the oldest message ID - 1 for next batch
            offset_id = messages[-1].id - 1

            for msg in messages:
                total_processed += 1
                text_snippet = (msg.message or "")[:512]
                # Same logic as poller for attachments
                attached_docs = []
                if msg.grouped_id:
                    try:
                        async for group_msg in client.iter_messages(channel, min_id=msg.id - 10, max_id=msg.id + 10, limit=21):
                            if (group_msg.grouped_id == msg.grouped_id and
                                group_msg.media and isinstance(group_msg.media, MessageMediaDocument)):
                                attached_docs.append(group_msg)
                    except Exception as e:
                        log_struct(logger, logging.WARNING, "group_fetch_failed", f"{msg.id}: {e}")
                elif msg.media and isinstance(msg.media, MessageMediaDocument):
                    attached_docs.append(msg)

                rec = {
                    "id": msg.id,
                    "date": msg.date.isoformat() if msg.date else None,
                    "channel": channel,
                    "text": text_snippet,
                    "view_count": msg.views,
                    "reply_count": msg.replies.replies if msg.replies else None,
                    "has_document": len(attached_docs) > 0,
                    "has_photo": len(attached_docs) == 0 and msg.photo is not None,
                    "file_names": [],
                    "file_paths": [],
                    "mime_types": [],
                    "sizes": [],
                }

                for attachment_msg in attached_docs:
                    # Parse filename
                    filename = f"{channel}_{attachment_msg.id}"
                    ext = ""
                    if attachment_msg.document and attachment_msg.document.attributes:
                        for attr in attachment_msg.document.attributes:
                            if hasattr(attr, 'file_name') and attr.file_name:
                                suggested = attr.file_name
                                if "." in suggested:
                                    ext = "." + suggested.split(".")[-1]
                                filename = suggested
                                break
                    if not filename.endswith(ext):
                        filename += ext

                    # Download logic same as poller
                    import tempfile
                    temp_fd, temp_dl_path = tempfile.mkstemp(suffix='.tmp', prefix='tg_')
                    os.close(temp_fd)

                    try:
                        downloaded_path = await client.download_media(attachment_msg, file=temp_dl_path)
                        time.sleep(0.2)
                        with open(temp_dl_path, 'rb') as f:
                            content = f.read()
                    except Exception as e:
                        log_struct(logger, logging.WARNING, "download_failed", f"{filename}: {e}")
                        continue
                    finally:
                        try:
                            os.unlink(temp_dl_path)
                        except OSError:
                            pass

                    if not dry_run and content:
                        temp_path = storage_chan.save_file(content, f"temp_{filename}")
                        hash_hex = hashlib.sha256(content).hexdigest()
                        # No deduplication for all download, assuming user wants all
                        final_path = storage_chan.save_file(content, filename)
                        chan_downloaded += 1
                        log_struct(logger, logging.INFO, "file_downloaded", filename)
                        rec["file_names"].append(filename)
                        rec["file_paths"].append(final_path)
                        rec["mime_types"].append(attachment_msg.document.mime_type or "")
                        rec["sizes"].append(attachment_msg.document.size or 0)
                        try:
                            Path(temp_path).unlink()
                        except OSError:
                            pass
                    else:
                        log_struct(logger, logging.INFO, "would_download", filename)
                        chan_downloaded += 1

                line = json.dumps(rec, ensure_ascii=False) + "\n"
                if not dry_run:
                    jsonl_valid.write(line)

            # Check if we have processed enough or hit limit
            if total_processed >= 100000:  # Arbitrary max, can adjust
                log_struct(logger, logging.INFO, "stopping", "Reached message limit")
                running = False

        duration_ms = int((time.time() - start_time) * 1000)
        log_struct(logger, logging.INFO, "done", f"Downloaded {chan_downloaded} files, processed {total_processed} messages in {duration_ms}ms")
        print(f"processed={total_processed} downloaded={chan_downloaded}")
    except FloodWaitError as fe:
        log_struct(logger, logging.WARNING, "floodwait", f"{fe.seconds}s")
        sys.exit(10)
    except Exception as e:
        log_struct(logger, logging.ERROR, "error", str(e))
        sys.exit(1)
    finally:
        if jsonl_valid:
            jsonl_valid.close()

def main():
    setup_logging()
    log_struct(logger, logging.INFO, "start", "Download all files script initializing")
    asyncio.run(download_all_files())

if __name__ == "__main__":
    main()
