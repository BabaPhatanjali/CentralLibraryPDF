# Broker-Delta - Near-real-time Telegram poller for pulling @btsreports

## Objective

Build a resilient poller that checks Telegram channel btsreports for new messages and attachments, downloads PDFs only, logs structured JSONL metadata, and exits cleanly. Designed for stateless compute, idempotent runs, and compliance-first operation.

## Non-negotiables

- Polling cadence adaptable to 1-minute per-minute capable, default to 5-minute interval.
- Stateless persistence via minimal state: last_seen_message_id and recent file hashes.
- Idempotent: advances state only after all work succeeds.
- Compliance-focused: metadata and hashes only; raw files remain private artifacts.
- Secrets safe: no printing of tokens or session strings to logs.

## Deliverables

- Scripts for generating and rotating Telethon StringSessions.
- Unit tests ensuring state progression, deduplication, query logic, and FloodWait behavior.
- GitHub Actions scheduled workflow for every 5 minutes using repo secrets.
- Dockerfile for minimal Python slim image deployment.
- Cloud Run Job and IAM setup guidance.

## Setup

1. Install Python 3.8+ and pip.
2. Clone the repository: git clone https://github.com/BabaPhatanjali/AgentY.git && cd AgentY.
3. Create and activate Python virtual environment if desired.
4. Install dependencies: pip install telethon python-dotenv cryptg  # (optional: uvloop on Linux/macOS for speedups)
5. Copy .env.sample to .env and populate variables: TG_API_ID, TG_API_HASH, and optionally TG_STRING_SESSION.
6. For CI/Cloud usage, generate TG_STRING_SESSION using the process in scripts/bootstrap_session.md.

## Configuration

See .env.sample for variable details.

| Variable               | Required | Default         | Description                                      |
| ---------------------- | -------- | --------------- | ------------------------------------------------ |
| TG_API_ID              | yes      | -               | Telegram API id                                  |
| TG_API_HASH            | yes      | -               | Telegram API hash                                |
| TG_STRING_SESSION      | no       | -               | Use in CI for headless auth                      |
| CHANNELS               | no       | btsreports      | Comma-separated list (poller)                    |
| OUT_DIR                | no       | data/btsreports | Output directory (poller)                        |
| STATE_DIR              | no       | state           | State directory (poller)                         |
| POLL_LIMIT             | no       | 500             | Max messages scanned per run (poller)            |
| DRY_RUN                | no       | 0               | 1 prints plan, writes nothing (poller)           |
| SLACK_WEBHOOK_URL      | no       | -               | If set, post when downloaded>0 (poller)          |
| TG_CHANNEL             | no       | CentralLibraryPDF| Channel for bulk download (download_all_files.py)|
| TG_OUTDIR              | no       | data/{TG_CHANNEL}| Output directory for bulk downloads              |
| TG_PARALLEL            | no       | 8               | Parallel download threads (6-10 for 50+ MB files)|
| TG_REDOWNLOAD          | no       | 0               | 1 to overwrite existing files                    |

## Running

### Local Execution

Execute: python -m broker_delta.poller

Override env: DRY_RUN=1 python -m broker_delta.poller for dry mode.

### Scheduled Execution

- GitHub Actions: specify cron `*/5 * * * *`, required secrets, and that runs will fail fast on FloodWait and be retried by schedule.
- Cloud Run: document exact env variables to set, required IAM roles for the Scheduler trigger, and regional endpoints. Include a minimal cost note: per-minute schedule is acceptable because jobs run for seconds.
- systemd: Documented for optional always-on listener.

### Bulk Download

To download all media files from a specified Telegram channel (one-time full archive with resumable progress):

- Install additional dependencies: `pip install cryptg` (and `uvloop` on Linux/macOS for speedup)
- Set env vars: TG_API_ID, TG_API_HASH (and optional TG_CHANNEL, TG_OUTDIR, TG_PARALLEL=8, TG_REDOWNLOAD=0)
- Execute: python download_all_files.py

Defaults to "CentralLibraryPDF" channel. Downloads files to `data/CentralLibraryPDF/`, saves resume state in `cursor.json`, and appends metadata to `manifest.jsonl`. Safe to interrupt/restart (uses Takeout for reduced FloodWait).

## Operational Safeguards

- Respects FloodWait: logs and exits non-zero to trigger scheduler retry.
- Idempotent state updates with atomic writes.
- File system hygiene: creates required directories automatically.
- Deduplication by SHA-256 hash with trim to 25k hashes if exceeding 50k.
- Quotas: default slow polling to comply with Telegram limits.
- Logs: structured JSON only, no PII exposure.
- Exit codes: 0 on success, non-zero on exceptions or FloodWait with attempt count summary in stdout.

## Exit codes

* 0 - success
* 10 - FloodWait encountered, no state advance
* 11 - authentication or session error
* 12 - network or Telegram RPC error
* 13 - filesystem or atomic write failure
* 14 - quota or rate limit outside FloodWait
* 15 - unexpected exception

## Logging contract

* All logs single-line JSON. Required keys: `ts`, `level`, `event`, `channel`, `run_id`.
* Summary event at end per channel: `{"event":"done","processed":N,"downloaded":M,"last_id":K,"duration_ms":T}`.
* Sensitive fields are never printed. Env key names can be logged, not values.

## FloodWait behavior

* On first FloodWait in a run: log `event="floodwait"`, `seconds`, exit code 10, do not update state, no sleeps. Scheduler retries next minute.

## Operational Runbook

- On first run: scans up to POLL_LIMIT messages, advances last_id to newest processed ID.
- Subsequent runs: scans from min_id = last_id + 1, advances state post-success.
- If no new messages: processed count >0 (scanned), downloaded count 0, last_id unchanged.
- Duplicate handling: compute SHA-256 after download, delete the file if hash already present, do not count as downloaded.
- MIME filter: accept only `application/pdf`. Log and skip all other media.
- Limits: scanned up to POLL_LIMIT newest, stops on error.

## JSONL schema

* File: `OUT_DIR/messages.jsonl`
* One object per line, UTF-8, no pretty print.
* Required fields:

  * `id:int`, `channel:str`, `iso_datetime:str (RFC3339)`, `has_document:bool`, `has_photo:bool`
* Optional fields:

  * `text_snippet:str<=512`, `views:int`, `replies:int`, `file_names:[str]`, `file_paths:[str]`, `mime_types:[str]`, `sizes:[int]`
* Notes:

  * File fields are now arrays to support multiple attachments per message (e.g., grouped media).
  * If no attachments, arrays will be empty.
  * For single attachments, arrays will contain one element.
* Example:

```
{"id":12345,"channel":"btsreports","iso_datetime":"2025-09-20T19:58:10+05:30","text_snippet":"HDFC Securities - Sun Pharma - TP raised...","views":982,"replies":2,"has_document":true,"has_photo":false,"file_names":["SunPharma_Update_HDFC.pdf"],"file_paths":["data/btsreports/files/SunPharma_Update_HDFC.pdf"],"mime_types":["application/pdf"],"sizes":[1048576]}
```

## State file schema and atomicity

* File: `STATE_DIR/<channel>.json`
* JSON object: `{"last_id": <int>, "hashes": [<sha256 str>...]}`
* Write protocol: write `.tmp` then atomic rename.
* Progress rule: only update `last_id` after all downloads and writes succeed.
* Dedupe window: keep last 25k hashes, trim when length exceeds 50k.

## Quotas and Limitations

- Concrete limits: POLL_LIMIT = 500 messages max per run, downloads capped by state hashes capacity (25k active).
- File storage: local filesystem by default; placeholder for cloud extensions.
- Channel focus: single channel default, comma-separated support.
- Session expiry: rotate via scripts/rotate_session.md (rare, typically months).
- Processing speed: 1-5 minutes per run depending on message count.
- State trimming: hashes list pruned to last 25k when over 50k to manage memory.
- Extensions pending: pluggable storage layers, inter-threaded extraction, per-channel auth.

## Tests

Run unit tests: python -m unittest discover tests or python -m pytest.

Coverage:
- State advancement only after success.
- Duplicate detection by hash, no re-recruiting saving.
- min_id logic pulls correct window.
- FloodWait triggers non-zero exit and no state progress.
- E2E: two runs on same window assert zero re-downloads and unchanging last_id.
- Dry run: prints operations without writing state or files.

## Troubleshooting

- Session database locked: due to corrupted or locked session.session file. Kill any python.exe processes and delete session.session and session.session-journal files to regenerate.
- Authentication issues: verify .env values or regenerate StringSession.
- FloodWait: scheduler will retry; monitor logs for 'floodwait' event.
- Duplicate or missing files: review hashes in state and ensure OUT_DIR clean.
- Session conflicts: use TG_STRING_SESSION for CI, state/ for local.

## Retention policy

* Metadata JSONL: retain 365 days.
* State files: retain indefinitely.
* Raw PDFs: retain 90 days by default. Location must be private storage.
* Provide `scripts/retention.md` with delete commands and safety checks.

## Security notes

* Treat Telethon sessions as credentials. Store only in local `STATE_DIR` or CI secrets.
* Rotate StringSession on suspected compromise. Document rotation in `scripts/rotate_session.md`.
* Never commit downloaded files or state into git. `.gitignore` must include `OUT_DIR/**` and `STATE_DIR/**`.

## Acceptance criteria

* Two consecutive runs on a quiet channel: processed>=0, downloaded=0, `last_id` unchanged.
* On a new message with a PDF: `downloaded` increments by 1, file saved under `OUT_DIR/files/`, JSONL line appended, `last_id` updated.
* On duplicate repost of the same PDF: file is deleted after hash check, downloaded does not increment, `last_id` advances.
* On FloodWait: run exits with code 10, state unchanged, summary log emitted.

## Compliance Notes

- No leaking of raw file contents or personal data.
- Public metadata in JSONL; private files in OUT_DIR.
- Logs contain event fields only; no secrets.
- Advised: treat OUT_DIR as secure, replace with encrypted storage if desired.
