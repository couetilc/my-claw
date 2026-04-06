# my-claw

Django 6 event scraper for Spot Tavern (spotspotspot.com). Uses the "claw" pattern: timer-triggered observation + socket-driven web activation.

## Quick commands

```bash
uv run manage.py runserver          # dev server on :8000
uv run manage.py scrape_events      # scrape events from Spot Tavern
uv run pytest --cov --cov-report=term-missing  # run tests (must be 100% coverage)
./run.sh uv run manage.py <cmd>     # run with PROCESS_BIRTH_NS instrumentation
```

## Architecture

An energy-efficient, event-driven, well-monitored program designed for low request volume. Everything sleeps until triggered — a timer fires the scraper every 6 hours, a socket activates the web server on first request. On macOS, this runs natively via launchd (no Docker VM overhead). Every execution is instrumented: process lifecycle, scrape runs, and web requests all flow into a single `ProcessEvent` model with a `kind` discriminator and `tags` JSONField.

- `my_claw/` — Django project: settings, urls, asgi, middleware, `_startup.py` (process lifecycle instrumentation)
- `events/` — Django app: models, views, scraper, management commands, templates
- `service/` — Platform service configs: launchd plists + sandbox profile (macOS), systemd units (Linux)
- `run.sh` — Shell entrypoint that captures `PROCESS_BIRTH_NS` before Python starts
- `tests/` — pytest suite with JSON API fixture snapshots
- `Dockerfile` / `docker-compose.yml` — Container deployment (Linux preferred, macOS optional)

## Development

```bash
uv sync                             # install all deps (including dev)
uv run manage.py migrate            # apply migrations
uv run manage.py scrape_events      # populate DB with events
uv run manage.py runserver           # http://localhost:8000
```

Dev loop: edit code, run `uv run pytest --cov --cov-report=term-missing`, verify 100% coverage, check the app in browser. Use `uv run manage.py createsuperuser` to access `/admin/`.

To test lifecycle instrumentation (birth timing, cold start), use the `run.sh` wrapper:
```bash
./run.sh uv run manage.py runserver
```

## Deployment

### macOS (native, recommended for energy efficiency)

Install:
```bash
mkdir -p ~/Library/LaunchAgents logs
cp service/macos/com.my-claw.*.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.my-claw.scrape.plist
launchctl load ~/Library/LaunchAgents/com.my-claw.web.plist
```

Uninstall:
```bash
launchctl unload ~/Library/LaunchAgents/com.my-claw.scrape.plist
launchctl unload ~/Library/LaunchAgents/com.my-claw.web.plist
rm ~/Library/LaunchAgents/com.my-claw.*.plist
```

To run sandboxed: `sandbox-exec -f service/macos/my-claw.sb <command>`

### Linux (systemd)

Install:
```bash
sudo cp service/linux/my-claw-*.service service/linux/my-claw-*.timer service/linux/my-claw-*.socket /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now my-claw-scrape.timer
sudo systemctl enable --now my-claw-web.socket
```

Uninstall:
```bash
sudo systemctl disable --now my-claw-scrape.timer my-claw-web.socket my-claw-web.service
sudo rm /etc/systemd/system/my-claw-*
sudo systemctl daemon-reload
```

### Docker

```bash
mkdir -p data
docker compose up --build           # start
docker compose down                 # stop
docker compose down -v              # stop and remove volume
```

## Testing

Target: 100% coverage. Tests must pass before committing.

```bash
uv run pytest --cov --cov-report=term-missing
```

- Fixtures in `tests/fixtures/spotspotspot_events.json` (saved API snapshot)
- Mock `fetch_events_json` in command tests — no network calls in CI
- DB tests use `@pytest.mark.django_db`

## Conventions

- All timestamps stored as nanoseconds when possible (PROCESS_BIRTH_NS), milliseconds for durations (duration_ms, init_ms, cold_start_ms)
- Scraper uses SHA-256 `source_hash` on Event for change detection — skip if hash matches, update if changed, insert if new
- ProcessEvent.tags holds kind-specific metadata — don't add new model fields, extend tags instead
- Skip DB writes in AppConfig.ready() during makemigrations/migrate (checked via sys.argv)
