# tg_bulk_all.py
# Downloads all media from a Telegram channel with parallelism and resume.
# Requirements: pip install telethon cryptg (uvloop optional)

import asyncio, os, json, re, signal
from pathlib import Path
from telethon import TelegramClient, errors

API_ID   = int(os.environ.get("TG_API_ID") or 0)
API_HASH = os.environ.get("TG_API_HASH") or ""
CHANNEL  = os.environ.get("TG_CHANNEL") or "CentralLibraryPDF"     # @channel, t.me/..., or ID
OUTDIR   = Path(os.environ.get("TG_OUTDIR") or f"data/{CHANNEL}")
PARALLEL = int(os.environ.get("TG_PARALLEL") or 8)
REDOWN   = bool(int(os.environ.get("TG_REDOWNLOAD") or "0"))
STATE    = OUTDIR / "cursor.json"
MANIFEST = OUTDIR / "manifest.jsonl"

SAFE = re.compile(r"[^A-Za-z0-9._-]+")

def sanitize(name: str) -> str:
    n = SAFE.sub("_", name).strip("._-")
    return n or "file"

def load_cursor() -> int:
    if STATE.exists():
        try:
            return json.loads(STATE.read_text()).get("last_id", 0)
        except Exception:
            return 0
    return 0

def save_cursor(mid: int) -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"last_id": mid}, ensure_ascii=False))

def log_manifest(msg, path: Path) -> None:
    rec = {
        "id": msg.id,
        "date": msg.date.isoformat() if getattr(msg, "date", None) else None,
        "file": str(path.name),
        "size": getattr(getattr(msg, "file", None), "size", None),
        "mime": getattr(getattr(msg, "file", None), "mime_type", None),
        "reply_to": getattr(getattr(msg, "reply_to", None), "reply_to_msg_id", None),
    }
    with MANIFEST.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

def filename_for(msg) -> str:
    # Prefer original filename; suffix with msg.id to avoid collisions
    try:
        if msg.file and msg.file.name:
            stem = sanitize(Path(msg.file.name).stem)
            ext  = Path(msg.file.name).suffix or ".bin"
            return f"{stem}__{msg.id}{ext}"
        # Photos/voice/etc. without a name
        return f"{msg.date:%Y%m%d-%H%M%S}_{msg.id}.bin"
    except Exception:
        return f"{msg.id}.bin"

async def download_one(sema: asyncio.Semaphore, client: TelegramClient, entity, msg):
    async with sema:
        if not msg.media:
            return msg.id  # skip non-media messages

        dest = OUTDIR / filename_for(msg)
        if dest.exists() and not REDOWN:
            # Already have it; still record in manifest for accounting
            log_manifest(msg, dest)
            return msg.id

        # Two attempts: respect FloodWait; refresh expired refs
        for _ in range(2):
            try:
                path = await client.download_media(msg, file=str(dest))
                if path:
                    log_manifest(msg, Path(path))
                    return msg.id
            except errors.FloodWaitError as e:
                await asyncio.sleep(e.seconds)
            except errors.FileReferenceExpiredError:
                fresh = await client.get_messages(entity, ids=msg.id)
                path = await client.download_media(fresh, file=str(dest))
                if path:
                    log_manifest(msg, Path(path))
                    return msg.id
            except Exception as ex:
                # Soft-fail; keep moving
                print(f"skip {msg.id}: {ex}")
                return msg.id
        return msg.id

async def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    try:
        import uvloop
        uvloop.install()
    except Exception:
        pass

    client = TelegramClient("session", API_ID, API_HASH, flood_sleep_threshold=60)
    await client.start()

    entity  = await client.get_entity(CHANNEL)
    last_id = load_cursor()
    sema    = asyncio.Semaphore(PARALLEL)

    print(f"Starting from last_id={last_id}, parallel={PARALLEL}, redownload={REDOWN}")
    async with client.takeout():
        tasks = []
        # reverse=True = oldest→newest, so progress is monotonic
        async for msg in client.iter_messages(entity, limit=None, reverse=True, offset_id=last_id):
            tasks.append(asyncio.create_task(download_one(sema, client, entity, msg)))

            # Flush progress in chunks so restarts are cheap
            if len(tasks) >= PARALLEL * 10:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.ALL_COMPLETED)
                for d in done:
                    mid = d.result()
                    if mid and mid > last_id:
                        last_id = mid
                save_cursor(last_id)
                tasks = []

        # Drain remaining
        for t in asyncio.as_completed(tasks):
            mid = await t
            if mid and mid > last_id:
                last_id = mid
        save_cursor(last_id)

    await client.disconnect()
    print("Done.")

if __name__ == "__main__":
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: exit(0))
    asyncio.run(main())
