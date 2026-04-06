# my-claw

Event scraper and viewer for [Spot Tavern](https://www.spotspotspot.com/) in Lafayette, IN. Built with Django 6, SQLite, and uv.

## Testing

**Requirement: 100% line + branch coverage. Tests must pass before committing.**

```bash
uv run pytest                    # runs with --cov --cov-branch automatically (configured in pyproject.toml)
```

57 tests, ~1s. No network calls — scraper tests use a saved JSON fixture (`tests/fixtures/spotspotspot_events.json`).

### What the tests cover well

- **Model behavior**: slug generation, slug collision handling, hash computation, ProcessEvent lifecycle (finish, atexit)
- **Scraper logic**: JSON parsing, timezone conversion, change detection (create/update/unchanged/skip), empty-body and empty-URL edge cases
- **Management command**: success path, error path (records failure in ProcessEvent), idempotency
- **Views**: all three views return 200, contain expected content, handle empty state and 404s
- **Middleware**: request logging, cold start detection, auto-pruning, static path skipping
- **Error handling**: every `except` block is tested and verified to log the correct message via `caplog`

### What the tests don't cover

- **Fixture staleness**: the JSON fixture is a frozen snapshot. If Squarespace changes their API format, all tests pass green while the real scraper breaks. Mitigation: periodic manual scrape or a scheduled smoke test against the live API.
- **Concurrency**: no test for simultaneous writes to SQLite (scraper + web requests). See [Concurrency](#concurrency) below.
- **HTML rendering correctness**: view tests check for string presence, not that events appear in the right order or that the template renders correctly.

## Timezone handling

Spot Tavern is in Lafayette, IN (Eastern time — `America/Indiana/Indianapolis`).

- **Epoch timestamps from the API are UTC.** The scraper converts to Eastern before extracting `date` and `time` fields, so `23:00 UTC` correctly becomes `7:00 PM ET` (not stored as 11 PM).
- **System datetimes** (`scraped_at`, `started_at`, `finished_at` on ProcessEvent) stay in UTC via Django's `USE_TZ = True`.
- **Display** uses Django template filters which respect the `TIME_ZONE` setting.

## Concurrency

### The problem

The current architecture has two separate processes writing to SQLite:

1. **Scraper** — runs every 6 hours via launchd/systemd timer, writes Event rows and a ProcessEvent(kind='scrape')
2. **Web server** — uvicorn, writes ProcessEvent(kind='request') on every web request via middleware

SQLite uses file-level locking. If both processes write simultaneously, one gets `database is locked`. At low traffic this rarely happens, but it's a real bug — and it's untested.

### Proposed solution: single-process event-driven server

Instead of two processes, run one process that handles all events:

```
Timer fires OR request arrives
    → launchd/systemd starts the process (if not running)
    → Process handles the event (scrape or web request)
    → Process idles for N seconds after last activity
    → If no new events, process exits
    → launchd/systemd restarts on next event
```

This eliminates concurrent writes by design — one process, one SQLite connection.

**Implementation approach:**

1. **uvicorn serves web requests normally.** It's the primary process.
2. **The scraper runs inside the same process** as a background task, triggered by:
   - An internal scheduler (e.g., `asyncio` timer in the ASGI app), or
   - An HTTP endpoint (`POST /scrape/`) that the launchd/systemd timer hits via `curl localhost:8000/scrape/` instead of running a separate `manage.py` command
3. **Idle shutdown**: after N seconds with no web requests and no pending scrape, the process signals uvicorn to exit. launchd (KeepAlive) or systemd (socket activation) restarts it on the next event.
4. **All writes are serialized**: web request logging and scrape upserts happen in the same process, on the same thread (or coordinated via Django's ORM connection).

**Why this is better:**
- No concurrent writes → no `database is locked` errors
- One process to monitor, not two
- Energy efficient — process sleeps between events, same as today
- Simpler deployment — one launchd plist / systemd unit instead of three

**What changes:**
- `scrape_events` management command stays for manual/ad-hoc use
- Timer plist/unit changes from running `manage.py scrape_events` to `curl -X POST localhost:8000/scrape/`
- New `/scrape/` endpoint (auth-protected) that triggers the scraper inline
- ASGI app gets an idle-timeout shutdown hook

**Testing concurrent writes (before fixing):**

To validate the problem exists and the fix works:
```python
# Spawn N threads, each writing a ProcessEvent simultaneously
# Assert no "database is locked" errors with the single-process approach
# Assert errors DO occur with the multi-process approach (proving the problem)
```

This can use `threading` within a single test process (simulating concurrent ORM writes) or `subprocess` to simulate the real multi-process scenario.

### Status

The concurrency fix is not yet implemented. The current multi-process architecture works at low traffic but is a known limitation. The single-process approach is the planned solution.
