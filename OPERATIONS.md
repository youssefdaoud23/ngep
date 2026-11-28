# Operations and recovery

NGEP remains a private-lab prototype. Preserve the Compose project, data volume and vault volume across upgrades. Back up before changing releases or database backends. Do not use docker compose down -v, volume prune or forced Git resets on an existing installation.

## Routine checks
- docker compose ps; check the studio health status.
- GET /health checks process liveness; GET /ready checks initialization and database access. Compose uses readiness.
- Administration → Diagnostics reports aggregate request counts/status, mean latency (not a percentile), uptime, overload/audit failures and automation delivery states. Counters reset on restart. It is not an external monitoring system.
- Inspect docker compose logs --tail=100 studio for errors. Do not share .env, keys or customer data.
- Investigate uncertain workflow/SAP demo receipts manually; do not blindly retry.

## SQLite backup
Stop only NGEP Studio. Choose a private host destination outside the application repository; use an encrypted host volume or encrypted backup storage. The directory must be writable by container UID 10001 and not by other users. Example as root (replace the path to suit your host):

~~~sh
install -d -m 700 -o 10001 -g 10001 /srv/backup/ngep
docker compose stop studio
docker compose run --rm --no-deps -v /srv/backup/ngep:/backup --entrypoint python studio /app/backup.py create --backup /backup/snapshot-2026-11-28 --confirm
docker compose run --rm --no-deps -v /srv/backup/ngep:/backup --entrypoint python studio /app/backup.py verify --backup /backup/snapshot-2026-11-28
docker compose up -d --wait studio
~~~

Use the same Compose overrides as the running deployment. Use a new snapshot name each time. The offline backup refuses a running instance, frozen SQLite after a PostgreSQL migration, missing or mismatched key, and an existing destination. A verified snapshot contains studio.db, master.key and manifest.json. Checksums, SQLite integrity, foreign keys, counts and authenticated encrypted credential records are checked. The backup is NOT encrypted as a bundle: it contains customer records and the key needed to decrypt the vault. Restrict access, encrypt storage, copy off-host securely and retain private backups of .env and certificates separately.

Restore rehearsal (does not modify live volumes):
~~~sh
docker compose run --rm --no-deps -v /srv/backup/ngep:/backup --entrypoint python studio /app/backup.py stage-restore --backup /backup/snapshot-2026-11-28 --destination /backup/restore-check-2026-11-28 --confirm
~~~

The command verifies the source and staged copy and refuses to overwrite an existing directory. Use a separate test deployment with the staged database and matching key, integrations disabled, before a real cutover. Actual live restore is an operator-approved maintenance operation: stop NGEP, preserve existing volumes, restore the matched database and key into new volumes, ensure ownership/mode and point a separate Compose project at those volumes. Verify login, version history, records, credentials and queued jobs with outbound integrations disabled before enabling production connectivity. Do not overwrite or delete original volumes until accepted.

## PostgreSQL backup
The SQLite utility explicitly refuses PostgreSQL mode. Use a version-compatible pg_dump/pg_restore against the dedicated database/schema and stop NGEP for a coordinated snapshot of PostgreSQL, the separate vault volume and the data-volume backend identity marker. Include protected .env/certificates. Restore to a separate PostgreSQL database and separate data/vault volumes, keeping the same backend identity. Rehearse with outbound integrations disabled and verify record counts, versions, application access, decrypted credential validity and workflow reconciliation. No automated PostgreSQL disaster recovery or production restore certification yet.

## Production acceptance gates
Independent security review and penetration test; dependency/SBOM review; real workload load/soak test with explicit latency/concurrency targets; verified backup retention/off-host restore; real IdP, SAP and automation acceptance; monitoring/alerts; incident response and operational ownership. No public exposure before these gates.
