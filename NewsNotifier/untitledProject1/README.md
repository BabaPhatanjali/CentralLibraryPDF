# Telegram Fetch Last 100 Messages

This project downloads the latest 100 messages from theTelegram group/channel @btsreports https://t.me/btsreports, saving any attachments and metadata in a JSONL format.

## Files

- `requirements.txt`: Dependencies (telethon, python-dotenv)
- `.env`: API credentials (TG_API_ID and TG_API_HASH from https://my.telegram.org)
- `fetch_telegram_last100.py`: Main script
- `data/btsreports/messages.jsonl`: Metadata of messages
- `data/btsreports/files/`: Downloaded attachments

## Setup and Run

1. Set up Python venv:
   ```bash
   python -m venv .venv
   ```

2. Activate venv and install:
   ```bash
   `call .venv/Scripts/activate` (Windows)
   pip install -r requirements.txt
   ```

3. Configure `.env` with your API ID and HASH.

4. Run the fetch:
   ```bash
   python fetch_telegram_last100.py --channel https://t.me/btsreports --limit 100 --out data/btsreports
   ```

5. The script will authenticate on first run (input phone and verification code), then fetch the messages and save.

## Note

- The session is saved in `data/btsreports/session_bts.session` for reuse.
- Idempotent re-runs - does not redownload existing attachments.
- Console will show summary like: "Done - messages processed: 100 - attachments downloaded: 5"
