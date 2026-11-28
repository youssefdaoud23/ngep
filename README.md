# DXP Studio

An independent, self-hosted low-code application studio. Version 0.1.0 is a **private-lab prototype**, not production software or Neptune feature parity.

## Start

Requirements: Docker Engine and Compose v2. On your server:

```sh
git clone https://github.com/youssefdaoud23/dxp-studio.git
cd dxp-studio
cp .env.example .env
nano .env
docker compose up -d --build
docker compose ps
```

Set DXP_ADMIN_PASSWORD to a unique password of at least 12 characters. Do not commit .env. Default binding is 127.0.0.1:8088. From another computer, use SSH forwarding:
```sh
ssh -L 8088:127.0.0.1:8088 user@your-server
```
Open http://localhost:8088 and log in as admin (or the configured username).
For a LAN-only test, set DXP_BIND to the server's private IP; HTTP exposes credentials on the network, so use a trusted private network or a TLS proxy. Do not expose this prototype to the public internet.

## First application

1. Sign in, create an application, add fields from the component palette.
2. Drag fields to reorder or use the arrows. Edit labels and required options.
3. Save the draft and preview it. Publish a snapshot when satisfied.
4. Open the published runtime, fill the form, submit and view submissions in Studio.
5. Edit the draft again: published version stays unchanged until you publish it again.

## Optional n8n integration

Existing n8n is not changed or bundled. Configure N8N_WEBHOOK_URL in .env to a dedicated **active production webhook** reachable from the DXP container (not localhost inside the container). Use a shared private Docker network or an authenticated HTTPS endpoint. Set N8N_WEBHOOK_TOKEN for a Bearer authorization header if your webhook validates one. Restart with docker compose up -d. Enable workflow delivery in a draft, then publish. Each submission stores a local record and makes one synchronous POST containing app ID, version, submission ID and field values. A delivery failure does not delete the record; it is marked failed. No automatic retries or delivery guarantees yet. Test only with dummy data. The webhook URL and token never reach the browser.

## Update and backup

```sh
git pull --ff-only
docker compose up -d --build
docker compose ps
```

SQLite persists in the named volume dxp-data. Never use docker compose down -v unless you intend to erase all data. To back up, stop the service and archive the volume:
```sh
docker compose stop studio
docker compose run --rm --no-deps --entrypoint python -v "$PWD:/backup" studio -c "import shutil; shutil.copyfile('/data/studio.db','/backup/studio.db.bak')"
docker compose up -d
```
Protect backups as sensitive data. Restore only while stopped, using a validated backup.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

See ARCHITECTURE.md, ROADMAP.md, CHANGELOG.md and AGENTS.md. No real SAP connection is included. No n8n installation is required to use the designer.
