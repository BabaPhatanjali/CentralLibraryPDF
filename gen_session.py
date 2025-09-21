import os
import sys
from telethon import TelegramClient
from telethon.sessions import StringSession
from dotenv import load_dotenv

load_dotenv()

try:
    api_id = int(os.environ['API_ID'])
    api_hash = os.environ['API_HASH']
except KeyError as e:
    print(f"Environment variable {e} is not set. Please set API_ID and API_HASH.")
    sys.exit(1)

async def main():
    client = TelegramClient(StringSession(), api_id, api_hash)
    await client.start()

    if not await client.is_user_authorized():
        print("You are not authorized. Starting login process...")
    else:
        print("Already authorized!")

    session_string = client.session.save()
    print(f"Your STRING_SESSION is: {session_string}")
    print("Copy this string and paste it into your .env file.")

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
