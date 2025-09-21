import os
import asyncio
import time
from collections import defaultdict
from datetime import datetime, timezone
from telethon import TelegramClient, events
from telethon.errors import FloodError as FloodWait
from telethon.tl.functions.channels import JoinChannelRequest
from telethon.sessions import StringSession
from dotenv import load_dotenv
import atexit

load_dotenv()

API_ID = os.getenv('API_ID')
API_HASH = os.getenv('API_HASH')
STRING_SESSION = os.getenv('STRING_SESSION')
DEST = os.getenv('DEST')
SOURCES = os.getenv('SOURCES', '').split(',')
FILTERS = os.getenv('FILTERS', '')
filters = {}
if FILTERS:
    for filter_str in FILTERS.split(';'):
        if ':' in filter_str:
            source, keywords = filter_str.split(':', 1)
            kw_list = keywords.split(',')
            if len(kw_list) == 1 and kw_list[0].strip().lower() == 'pdf':
                filters[source.strip()] = 'pdf'
            else:
                filters[source.strip()] = set(k.lower().strip() for k in kw_list)
ALBUM_BUFFER_MS = int(os.getenv('ALBUM_BUFFER_MS', 1500))
AUTO_JOIN_PUBLIC = os.getenv('AUTO_JOIN_PUBLIC', '1') == '1'

if not all([API_ID, API_HASH, STRING_SESSION, DEST]):
    print("Missing required environment variables: API_ID, API_HASH, STRING_SESSION, DEST")
    exit(1)

API_ID = int(API_ID)

start_date = datetime(2025, 1, 1, tzinfo=timezone.utc)

forwarded_ids_file = 'forwarded_ids.txt'
forwarded_ids = set()
if os.path.exists(forwarded_ids_file):
    with open(forwarded_ids_file, 'r') as f:
        forwarded_ids = set(line.strip() for line in f if line.strip())

def save_forwarded_ids():
    with open(forwarded_ids_file, 'w') as f:
        f.write('\n'.join(str(msg_id) for msg_id in forwarded_ids))

atexit.register(save_forwarded_ids)

client = TelegramClient(StringSession(STRING_SESSION), API_ID, API_HASH)

album_groups = defaultdict(list)  # group_id: list of messages
album_tasks = {}  # group_id: task for delayed forwarding

async def auto_join_sources():
    if AUTO_JOIN_PUBLIC:
        for source in SOURCES:
            source = source.strip()
            if source.startswith('@'):
                try:
                    channel = await client.get_entity(source)
                    await client(JoinChannelRequest(channel))
                    print(f"Joined {source}")
                except Exception as e:
                    print(f"Could not join {source}: {e}")

@client.on(events.NewMessage)
async def handler(event):
    chat = await event.get_chat()
    sender_id = chat.id

    # Check if message is from a source channel
    found_source = None
    for source in SOURCES:
        source = source.strip()
        if source.startswith('@'):
            source_id = (await client.get_entity(source)).id
        else:
            source_id = int(source)
        if sender_id == source_id:
            found_source = source
            break

    if not found_source:
        return

    message = event.message

    # Filter messages before Jan 1, 2025
    if message.date < start_date:
        return

    # Apply filters if set for this source
    if found_source in filters:
        filter_type = filters[found_source]
        if filter_type == 'pdf':
            if not (message.document and message.document.mime_type == "application/pdf"):
                return
        elif isinstance(filter_type, set):
            msg_text = message.text or ""
            if not any(kw in msg_text.lower() for kw in filter_type):
                return

    # Handle albums
    group_id = message.grouped_id

    if group_id:
        if group_id in album_groups:
            # New message in ongoing album, cancel previous delay
            if group_id in album_tasks:
                album_tasks[group_id].cancel()
        else:
            # First message in album
            album_groups[group_id] = []

        album_groups[group_id].append(message)

        # Schedule delayed forward
        async def delayed_forward():
            await asyncio.sleep(ALBUM_BUFFER_MS / 1000.0)
            if group_id in album_groups:
                await forward_album(group_id)

        album_tasks[group_id] = asyncio.create_task(delayed_forward())
    else:
        await forward_single(message)

async def forward_album(group_id):
    messages = album_groups[group_id]
    # Filter out already forwarded messages
    messages = [m for m in messages if m.id not in forwarded_ids]
    if not messages:
        # All messages already forwarded
        del album_groups[group_id]
        if group_id in album_tasks:
            del album_tasks[group_id]
        return

    dest_entity = await client.get_entity(DEST)

    try:
        await client.forward_messages(dest_entity, messages)
        # Add forwarded message IDs
        for m in messages:
            forwarded_ids.add(m.id)
    except FloodWait as e:
        print(f"Flood wait: sleeping {e.seconds}s")
        await asyncio.sleep(e.seconds)
        await client.forward_messages(dest_entity, messages)
        # Add forwarded message IDs even after flood recovery
        for m in messages:
            forwarded_ids.add(m.id)
    finally:
        del album_groups[group_id]
        if group_id in album_tasks:
            del album_tasks[group_id]

async def forward_single(message):
    if message.id in forwarded_ids:
        return

    dest_entity = await client.get_entity(DEST)

    try:
        await client.forward_messages(dest_entity, message)
        forwarded_ids.add(message.id)
    except FloodWait as e:
        print(f"Flood wait: sleeping {e.seconds}s")
        await asyncio.sleep(e.seconds)
        await client.forward_messages(dest_entity, message)
        forwarded_ids.add(message.id)

async def forward_historical():
    dest_entity = await client.get_entity(DEST)
    total_sources = len(SOURCES)
    for i, source in enumerate(SOURCES, 1):
        source = source.strip()
        print(f"[{i}/{total_sources}] Processing {source}...")
        try:
            if source.startswith('@'):
                entity = await client.get_entity(source)
            else:
                entity = int(source)
            print(f"Fetching historical messages from {source} since Jan 1, 2025...")

            # Get messages from Jan 1, 2025 onwards (oldest to newest)
            history = await client.get_messages(entity, limit=None, offset_date=start_date, reverse=True)
            total_messages = len(history)
            count = 0
            for msg in reversed(history):  # reversed to do oldest first
                if msg.date < start_date:
                    continue
                # Skip if already forwarded
                if msg.id in forwarded_ids:
                    continue
                # Apply filters if set
                if source in filters:
                    filter_type = filters[source]
                    if filter_type == 'pdf':
                        if not (msg.document and msg.document.mime_type == "application/pdf"):
                            continue
                    elif isinstance(filter_type, set):
                        msg_text = msg.text or ""
                        if not any(kw in msg_text.lower() for kw in filter_type):
                            continue
                try:
                    await client.forward_messages(dest_entity, msg)
                    count += 1
                    forwarded_ids.add(msg.id)  # Add to forwarded set
                    # Progress update every 10 messages
                    if count % 10 == 0:
                        progress = (count / total_messages) * 100 if total_messages > 0 else 0
                        print(f"  [{source}] Progress: {count}/{total_messages} messages ({progress:.1f}%)")
                    await asyncio.sleep(0.5)  # small delay to avoid flood
                except FloodWait as e:
                    print(f"Flood wait during historical: sleeping {e.seconds}s")
                    await asyncio.sleep(e.seconds)
                    forwarded_ids.add(msg.id)  # Add to forwarded set even after flood
            print(f"✓ [{source}] Completed: {count}/{total_messages} messages forwarded")
        except Exception as e:
            print(f"✗ Error fetching from {source}: {e}")
        print()  # Empty line between sources

def print_summary(total_forwarded, total_errors):
    print("\n" + "="*60)
    print("📊 HISTORICAL FORWARDING SUMMARY")
    print("="*60)
    print(f"✅ Total messages forwarded: {total_forwarded}")
    print(f"🔧 Channels processed: {len(SOURCES)}")
    print(f"⚠️  Errors encountered: {total_errors}")
    print(f"📁 IDs saved to: forwarded_ids.txt")
    print("="*60)
    print("🔄 Switching to real-time monitoring...")
    print("Forwarder will now monitor for new PDF messages")
    print("="*60 + "\n")

async def main():
    await client.start()
    print("Bot started. Forwarding messages...")

    # Attempt to auto-join public sources
    await auto_join_sources()

    # Forward historical messages since Jan 1, 2025
    await forward_historical()

    # Print summary (we'd need to track counts across the function)
    # For now, just a simple message
    print("\n✅ Historical forwarding completed!")
    print("🔄 Starting real-time monitoring for new PDF messages...")

    # Keep listening for new messages
    await client.run_until_disconnected()

if __name__ == "__main__":
    asyncio.run(main())
