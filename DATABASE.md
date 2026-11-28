# Database backend and offline migration

SQLite remains the default. PostgreSQL 16 support is opt-in, single-instance and currently private-lab only. It uses a dedicated schema and an explicit migration marker. Do not run two NGEP servers against the same database. No database ports are published by the bundled override.

Before migrating:
1. Upgrade and run the current release with SQLite first, then stop only the studio service. Verify data and the latest CI. Back up the complete SQLite data volume AND vault key volume; restore them together if needed. Also retain .env privately.
2. Set a unique NGEP_POSTGRES_PASSWORD in .env. Do not set NGEP_DATABASE_URL for the bundled service; the override supplies the connection.
3. Start only the new PostgreSQL service, then run the offline migration. Use the same TLS override as before, if applicable.

~~~sh
docker compose stop studio
docker compose -f compose.yaml -f compose.postgres.yaml up -d --wait postgres
docker compose -f compose.yaml -f compose.postgres.yaml run --rm --no-deps --build --entrypoint python studio /app/migrate_database.py migrate --confirm
~~~

The command opens the SQLite source read-only, checks integrity and foreign keys, refuses unknown/old schemas and pre-existing PostgreSQL destination schemas, copies all persistent tables in dependency order, verifies every row via counts and canonical SHA-256, preserves submission ordering/audit sequence, authenticates encrypted vault entries, and commits the destination only after all checks. A failure leaves SQLite untouched. Do not proceed if migration does not report status verified. For a genuinely fresh installation with no SQLite database file, use init instead of migrate.

After verification:

~~~sh
docker compose -f compose.yaml -f compose.postgres.yaml up -d --build --wait
docker compose -f compose.yaml -f compose.postgres.yaml ps
~~~

Verify sign-in, app drafts/published versions, record counts, integrations, audit and automation queue before real use. Keep the same Compose file selection for subsequent updates (add the TLS override if enabled). PostgreSQL and vault backups must match. Never delete the existing SQLite or vault volumes. The migration writes a private backend marker in the existing data volume before copying. It prevents accidental startup on stale SQLite, and binds the PostgreSQL schema to its unique identity. The marker is separate from the unchanged SQLite database. If migration is interrupted, preserve the marker. If PostgreSQL committed successfully, starting with its override promotes the matching pending marker. Otherwise use verified rollback; never delete the marker manually.

For rollback, stop studio and run:

~~~sh
docker compose -f compose.yaml -f compose.postgres.yaml stop studio
docker compose -f compose.yaml -f compose.postgres.yaml run --rm --no-deps --entrypoint python studio /app/migrate_database.py rollback --confirm
~~~

The command checks both backends table-by-table and refuses if any rows, schema or vault key differ. On parity it retires the PostgreSQL destination (without deleting data), unlocks SQLite, and reports rolled_back. A failed initial migration with no destination can report aborted. Only then start SQLite using the base Compose configuration. If PostgreSQL has new writes, including audit records, rollback is deliberately blocked; plan a reverse migration or restore matching backups instead. A retired destination cannot be reused automatically. Reverse migration is not yet implemented.

For an external PostgreSQL database, provision a dedicated database/role with schema creation rights, set NGEP_DATABASE_URL (prefer sslmode=verify-full for remote connections) and NGEP_PG_SCHEMA in .env, and use the same offline command. No automatic migration, fallback or database recreation. Protect DSN credentials. Only PostgreSQL 16 is covered by the CI fixture. Existing logical tables still use validated JSON records, not arbitrary SQL or physical relational schema creation. Optional relations, additive schema evolution and typed record queries are supported from 0.13.2. No arbitrary physical schema changes or reverse migration.
