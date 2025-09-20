import os
import asyncio
import time
from collections import defaultdict
from telethon import TelegramClient, events
from telethon.errors import FloodWait
from telethon.functions.channels import JoinChannelRequest
from dotenv import load_dotenv

load_dotenv()

API_ID = os.getenv('API_ID')
API_HASH = os.getenv('API_HASH')
STRING_SESSION = os.getenv('STRING_SESSION')
DEST = os.getenv('DEST')
SOURCES = os.getenv('SOURCES', '').split(',')
ALBUM_BUFFER_MS = int(os.getenv('ALBUM_BUFFER_MS', 1500))
AUTO_JOIN_PUBLIC = os.getenv('AUTO_JOIN_PUBLIC', '1') == '1'

if not all([API_ID, API_HASH, STRING_SESSION, DEST]):
    print("Missing required environment variables: API_ID, API_HASH, STRING_SESSION, DEST")
    exit(1)

API_ID = int(API_ID)

client = TelegramClient(TelegramClient.StringSession(STRING_SESSION), API_ID, API_HASH)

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
    dest_entity = await client.get_entity(DEST)

    try:
        await client.forward_messages(dest_entity, messages)
    except FloodWait as e:
        print(f"Flood wait: sleeping {e.seconds}s")
        await asyncio.sleep(e.seconds)
        await client.forward_messages(dest_entity, messages)
    finally:
        del album_groups[group_id]
        if group_id in album_tasks:
            del album_tasks[group_id]

async def forward_single(message):
    dest_entity = await client.get_entity(DEST)

    try:
        await client.forward_messages(dest_entity, message)
    except FloodWait as e:
        print(f"Flood wait: sleeping {e.seconds}s")
        await asyncio.sleep(e.seconds)
        await client.forward_messages(dest_entity, message)

async def main():
    await client.start()
    print("Bot started. Forwarding messages...")

    # Attempt to auto-join public sources
    await auto_join_sources()

    # Keep listening for new messages
    await client.run_until_disconnected()

if __name__ == "__main__":
    asyncio.run(main())
