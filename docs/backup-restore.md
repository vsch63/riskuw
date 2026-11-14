# RiskUW — Backup & Restore Runbook

Operational playbook for database backups, off-site copies, and disaster
recovery. Read this before running anything destructive.

Related reading: `docs/slos.md` (backup failure alerts), `docs/security.md`
(secrets), `docs/compliance.md` (audit-chain verification after restore).

## 1. Daily backups (automatic)

A `backup-cron` container runs `scripts/db/backup.sh` on the
`BACKUP_SCHEDULE` (default `0 2 * * *` — 2:00 AM) inside a cron container.

What it produces, per run:

| Artifact                | Location                                   | Retention            |
| ----------------------- | ------------------------------------------ | -------------------- |
| `riskuw_<ts>.sql.gz`    | `riskuw_backups` Docker volume (`/backups`) | `BACKUP_RETENTION_DAYS` (default 14) |
| `backup.log` lines      | host `./backups/backup.log`                | n/a (rotated by logrotate) |

The script:
- runs `pg_dump <DATABASE_URL> | gzip`,
- **verifies gzip integrity** (`gzip -t`) before accepting the file,
- logs size + duration to `/var/log/riskuw/backup.log`,
- prunes backups older than `BACKUP_RETENTION_DAYS` (default 14),
- optionally uploads to S3 (`S3_BUCKET` set → `aws` or `rclone`),
- **alerts on failure** — POSTs a webhook to `ALERT_WEBHOOK_URL` (and, with
  `NOTIFY_ON_SUCCESS=true`, on success too). Alerting never fails the backup
  itself.

Run one manually at any time:

```sh
# from the host (uses host PostgreSQL client)
make backup

# or inside the cron container
docker compose exec backup-cron sh -c 'DATABASE_URL=postgresql://uw_user:...@postgres:5432/uw_platform BACKUP_DIR=/backups /scripts/backup.sh'
```

## 2. Off-site / S3

Set `S3_BUCKET` in `.env`. Choose one uploader installed in the container,
or use the host CLI:

```sh
S3_BUCKET=my-bucket ./scripts/db/backup.sh
# → s3://my-bucket/backups/riskuw_<ts>.sql.gz
```

**Rule:** the 3-2-1 principle — 3 copies, 2 media, 1 off-site. The S3 copy is
your second medium; treat it as mandatory for an enterprise production DB.

## 3. Restore drill (verifies your backups actually restore)

Never trust a backup you haven't restored. `make restore-drill`:

1. picks the **newest** backup (host `backups/` or the `riskuw_backups` volume),
2. checks gzip integrity,
3. creates a **throwaway** database `riskuw_restore_drill`,
4. restores into it in a single transaction (`ON_ERROR_STOP=1`),
5. prints the restored table count + database size as proof,
6. drops the throwaway database — production is never touched.

```sh
make restore-drill
# == Restore drill ==
# Using volume backup: /backups/riskuw_20260910_020000.sql.gz
#   (integrity check passed)
# Restoring into riskuw_restore_drill (single transaction…)
# Verifying restored database…
#  42
#  12 MB
# ✅  Restore drill PASSED — newest backup restores cleanly.
```

**Ops policy:** run `make restore-drill` at least monthly, and after any schema
migration that touches migrations/V*.sql.

## 4. Real restore (production DR)

Prerequisites:
- a fresh, empty target database (see below), or the exact DB the dump came from with `--truncate`,
- no writers: either gate ingress or stop the app for the duration,
- `DATABASE_URL` pointing at the **target** database.

Create a fresh target (recommended — avoids ping-ponging with the old schema):

```sh
docker exec riskuw_postgres psql -U uw_user -d postgres \
  -c "CREATE DATABASE uw_platform_restored OWNER uw_user;"

export DATABASE_URL="postgresql://uw_user:${DB_PASSWORD}@localhost:5433/uw_platform_restored"
```

Restore the backup you (a) integrity-checked and (b) drilled:

```sh
CONFIRM=1 ./scripts/db/restore.sh backups/riskuw_20260910_020000.sql.gz
```

Full command-line reference:

| Flag            | Meaning                                                        |
| --------------- | -------------------------------------------------------------- |
| `--yes` / `-y`  | Skip the interactive "type `yes`" prompt.                      |
| `--truncate`    | Drop & recreate `public` schema first (re-import over an existing DB). |
| `--help`        | Print embedded usage.                                          |

The restore runs in a **single transaction** with `ON_ERROR_STOP=1`: any error
rolls everything back, so a partial restore can never masquerade as success.

After a successful restore:
1. smoke-test: log in, open a decision, run a report;
2. compare row counts: `SELECT count(*) FROM decisions;` etc. against the
   pre-dump baseline;
3. verify the audit chain (`docs/compliance.md` §2) — a restore rebuilds the
   whole ledger, so re-run `make audit-verify` (exit 1 = breach);
4. point the app at the new DB (`DATABASE_URL` in `.env`) and `make deploy`.

## 5. What NOT to do

- Don't restore into a live production DB while the app is running — the app
  will happily write into the gap between schema creation and the data load.
- Don't store the only copy of a backup on the same disk as the DB.
- Don't skip the drill "because it's expensive" — a 12 MB throwaway restore
  takes seconds; it is your cheapest insurance.