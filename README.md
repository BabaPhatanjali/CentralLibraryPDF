# Telegram Channel Forwarder

A reliable Telegram channel forwarder using Telethon (userbot) that subscribes to source channels and forwards messages to your destination channel with attribution.

## Overview

This solution uses a userbot approach, which allows reading channels you don't own, unlike standard Bot API. It forwards messages with the standard Telegram attribution ("Forwarded from ...") and handles media albums properly by buffering them before forwarding.

## Features

- **Attribution forwarding**: Preserves original sender attribution
- **Album handling**: Buffers album messages for 1.5 seconds before forwarding as a group
- **Rate limit protection**: Includes sane backoff for flood waits
- **Auto-join**: Attempts to auto-join public source channels on startup
- **Private channel support**: Handles both public (@usernames) and private (ID) channels
- **Docker support**: Easy containerized deployment

## Quick Start

1. Get your Telegram API credentials from [my.telegram.org](https://my.telegram.org) → API development tools:
   - `api_id`
   - `api_hash`

2. Set up virtual environment:
   ```bash
   python -m venv .venv && .venv\Scripts\activate  # On Windows
   pip install -r requirements.txt
   ```

3. Generate session string (run once):
   ```bash
   set API_ID=XXXX
   set API_HASH=YYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYY
   python gen_session.py
   ```
   Copy the printed string session.

4. Configure `.env` (copy from `.env.example`):
```
API_ID=XXXX
API_HASH=YYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYY
STRING_SESSION=<<<paste the string here>>>
DEST=@your_destination_channel
SOURCES=@sourceA,@sourceB,-1001234567890
FILTERS=@sourceA:pdf;@sourceB:keyword1,keyword2  # Optional per-source filters (keywords or 'pdf' for attachments)
AUTO_JOIN_PUBLIC=1
ALBUM_BUFFER_MS=1500
```

5. Run the forwarder:
   ```bash
   python forwarder.py
   ```

Or deploy with Docker:
```bash
docker build -t tg-forwarder .
docker run --name tg-forwarder --restart=unless-stopped --env-file .env tg-forwarder
```

## Configuration

| Variable | Description |
|----------|-------------|
| `API_ID` | Your Telegram API ID |
| `API_HASH` | Your Telegram API hash |
| `STRING_SESSION` | Generated session string from `gen_session.py` |
| `DEST` | Destination channel (@username or channel ID) |
| `SOURCES` | Comma-separated list of source channels (@username or -100XXXXXXXXXX for private) |
| `AUTO_JOIN_PUBLIC` | `1` to auto-join public sources, `0` to disable |
| `FILTERS` | Optional per-source filters. Format: @source:keyword1,keyword2 or @source:pdf for PDF attachments only;@source2:other |
| `ALBUM_BUFFER_MS` | Buffer time in milliseconds before forwarding albums (default 1500) |

## Design Choices

* **Why userbot, not Bot API?** Bots can only receive posts from channels where they're explicitly added. User accounts can join and read any accessible channel.
* **Attribution:** Forwarding preserves the "Forwarded from ..." attribution for transparency.
* **Albums:** Albums are buffered for a short time to collect all parts before forwarding as a group, preserving album presentation.
* **No edit mirroring:** Forwarded messages can't be edited by you. If edits are critical, see copy-mode variant.
* **Rate limiting:** Respects Telegram's rate limits with automatic backoff.

## Practical Guardrails

* Make your user account an **admin** in the destination channel to post.
* Manually join each source channel first (script will auto-join public ones if allowed).
* Configure the destination and sources correctly before running.
* Monitor for any flood wait messages and adjust if needed.

## Troubleshooting

- **Cannot join channel:** Check if channel is private or requires approval.
- **Flood wait errors:** Should be handled automatically; reduce forwarding frequency if persistent.
- **Messages not forwarding:** Verify DEST is an @username you own/can post to, and SOURCES are correct.
- **Session expired:** Re-run `gen_session.py` and update STRING_SESSION.

## Alternative

For copy-without-attribution or edit mirroring, contact for a heavier variant that re-uploads content.
