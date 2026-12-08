"""
job_queue.py — RiskUW background worker
Consumes jobs from Redis queue and processes notifications / async tasks.
Features:
  - Idempotency via Redis SETNX (job_id deduplication)
  - Dead-letter queue (DLQ) for failed jobs after max retries
  - Exponential backoff retry logic
  - Structured JSON logging with correlation IDs
Auto-installs redis if missing.
"""
import os
import sys
import json
import time
import logging
import hashlib
import subprocess
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import smtplib
import ssl

# ── Structured logging ─────────────────────────────────────────────────────────
try:
    import structlog
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer()
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    )
    log = structlog.get_logger("job_queue")
except ImportError:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [WORKER] %(levelname)s %(message)s"
    )
    log = logging.getLogger("job_queue")

# ── Auto-install redis if missing ──────────────────────────────────────────────
try:
    import redis
except ImportError:
    log.info("redis module not found — installing...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "redis", "-q"])
    import redis
    log.info("redis installed OK")

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:
    log.info("psycopg2 not found — installing...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "psycopg2-binary", "-q"])
    import psycopg2
    from psycopg2.extras import RealDictCursor
    log.info("psycopg2 installed OK")

# ── Configuration ──────────────────────────────────────────────────────────────
REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")
DATABASE_URL = os.environ.get("DATABASE_URL", "")
MAX_RETRIES = int(os.environ.get("JOB_MAX_RETRIES", "3"))
BASE_RETRY_DELAY = int(os.environ.get("JOB_BASE_RETRY_DELAY", "5"))  # seconds
IDEMPOTENCY_TTL = int(os.environ.get("JOB_IDEMPOTENCY_TTL", "86400"))  # 24 hours
QUEUE_NAME = "riskuw:jobs"
DLQ_NAME = "riskuw:jobs:dlq"
HEARTBEAT_KEY = "riskuw:worker:heartbeat"

# Import metrics (lazy to avoid issues if not available)
try:
    from backend.services.metrics import (
        record_job_processed,
        record_job_duration,
        set_pending_jobs,
        set_processing_jobs,
        set_worker_heartbeat,
    )
    METRICS_AVAILABLE = True
except ImportError:
    METRICS_AVAILABLE = False
    def record_job_processed(*args, **kwargs): pass
    def record_job_duration(*args, **kwargs): pass
    def set_pending_jobs(*args, **kwargs): pass
    def set_processing_jobs(*args, **kwargs): pass
    def set_worker_heartbeat(*args, **kwargs): pass

# ── DB helper ──────────────────────────────────────────────────────────────────
def get_db_conn():
    try:
        return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    except Exception as e:
        log.warning("DB connect failed", error=str(e))
        return None

def log_notification(event, recipient, status, error_code=None, error_msg=None):
    conn = get_db_conn()
    if not conn:
        return
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO notification_log (event, recipient, status, error_code, error_msg, sent_at)
            VALUES (%s, %s, %s, %s, %s, now())
        """, (event, recipient, status, error_code, error_msg))
        conn.commit()
        cur.close()
    except Exception as e:
        log.warning("notification_log write failed", error=str(e))
    finally:
        conn.close()

# ── Idempotency ────────────────────────────────────────────────────────────────
def compute_job_hash(job: dict) -> str:
    """Compute deterministic hash for job deduplication."""
    # Use stable JSON serialization for consistent hashing
    content = json.dumps(job, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(content.encode()).hexdigest()[:32]

def try_acquire_idempotency(r: redis.Redis, job_hash: str) -> bool:
    """
    Try to acquire idempotency lock.
    Returns True if this worker should process the job, False if duplicate.
    """
    key = f"idempotency:{job_hash}"
    # SET NX EX - only set if not exists, with TTL
    acquired = r.set(key, "1", nx=True, ex=IDEMPOTENCY_TTL)
    return bool(acquired)

def release_idempotency(r: redis.Redis, job_hash: str):
    """Release idempotency lock (called on successful completion)."""
    key = f"idempotency:{job_hash}"
    r.delete(key)

# ── Retry & DLQ ────────────────────────────────────────────────────────────────
def get_retry_count(job: dict) -> int:
    return job.get("_retry_count", 0)

def increment_retry(job: dict) -> dict:
    job["_retry_count"] = get_retry_count(job) + 1
    return job

def calculate_backoff(retry_count: int) -> int:
    """Exponential backoff: 5s, 10s, 20s, 40s..."""
    return BASE_RETRY_DELAY * (2 ** (retry_count - 1))

def requeue_with_delay(r: redis.Redis, job: dict, delay: int):
    """Requeue job with a delay using a sorted set (delayed queue)."""
    delayed_queue = "riskuw:jobs:delayed"
    score = time.time() + delay
    r.zadd(delayed_queue, {json.dumps(job): score})

def move_to_dlq(r: redis.Redis, job: dict, error: str):
    """Move job to dead-letter queue with error context."""
    dlq_entry = {
        **job,
        "_dlq_reason": error,
        "_dlq_timestamp": time.time(),
        "_retry_count": get_retry_count(job),
    }
    r.lpush(DLQ_NAME, json.dumps(dlq_entry))
    log.error("Job moved to DLQ", job_id=job.get("job_id"), error=error, retry_count=get_retry_count(job))

def process_delayed_queue(r: redis.Redis):
    """Move ready jobs from delayed queue back to main queue."""
    delayed_queue = "riskuw:jobs:delayed"
    now = time.time()
    # Get jobs with score <= now
    ready = r.zrangebyscore(delayed_queue, 0, now, start=0, num=100)
    for job_json in ready:
        r.zrem(delayed_queue, job_json)
        r.lpush(QUEUE_NAME, job_json)

# ── Email sender ───────────────────────────────────────────────────────────────
def send_email(job: dict):
    host     = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port     = int(os.environ.get("SMTP_PORT", 587))
    user     = os.environ.get("SMTP_USER", "")
    password = os.environ.get("SMTP_PASSWORD", "")
    frm      = os.environ.get("SMTP_FROM", user)
    to       = job.get("to", "")
    subject  = job.get("subject", "RiskUW Notification")
    body     = job.get("body", "")
    event    = job.get("event", "DECISION_EMAIL")

    if not to:
        log.warning("send_email: no recipient — skipping")
        return

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = frm
        msg["To"]      = to
        msg.attach(MIMEText(body, "html"))

        ctx = ssl.create_default_context()
        with smtplib.SMTP(host, port, timeout=15) as s:
            s.ehlo()
            s.starttls(context=ctx)
            s.login(user, password)
            s.sendmail(frm, to, msg.as_string())

        log.info("Email sent", to=to, subject=subject)
        log_notification(event, to, "SENT")

    except Exception as e:
        log.error("Email failed", to=to, error=str(e))
        log_notification(event, to, "FAILED", "NOTIF_SEND_FAILED", str(e)[:500])
        raise

# ── Job processors ─────────────────────────────────────────────────────────────
def process_send_email(job: dict):
    send_email(job)

def process_ping(job: dict):
    log.info("Pong — worker is alive")

JOB_PROCESSORS = {
    "send_email": process_send_email,
    "ping": process_ping,
}

def process_job(job: dict):
    jtype = job.get("type")
    log.info("Job received", type=jtype, job_id=job.get("job_id"))

    processor = JOB_PROCESSORS.get(jtype)
    if not processor:
        log.warning("Unknown job type — skipping", type=jtype)
        return

    processor(job)

# ── Main loop ──────────────────────────────────────────────────────────────────
def main():
    log.info("RiskUW worker starting", redis_url=REDIS_URL)

    # Retry Redis connection on startup
    r = None
    for attempt in range(10):
        try:
            r = redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=30)
            r.ping()
            log.info("Connected to Redis")
            break
        except Exception as e:
            log.warning("Redis not ready", attempt=attempt+1, error=str(e))
            time.sleep(3)

    if not r:
        log.error("Could not connect to Redis after 10 attempts — exiting")
        sys.exit(1)

    log.info("Worker ready", queue=QUEUE_NAME)

    # Periodic SLA breach scan
    from backend.services.inapp_notify import check_sla_breaches
    scan_every = 6
    scan_ticks = 0
    worker_id = f"worker-{os.getpid()}"

    while True:
        try:
            # Heartbeat
            r.set(HEARTBEAT_KEY, str(time.time()), ex=60)
            if METRICS_AVAILABLE:
                set_worker_heartbeat(worker_id)

            # Process delayed queue
            process_delayed_queue(r)

            # Update queue depth metrics
            if METRICS_AVAILABLE:
                pending = r.llen(QUEUE_NAME)
                set_pending_jobs(pending)

            # Get job from main queue
            item = r.blpop(QUEUE_NAME, timeout=10)
            if item:
                _, raw = item
                try:
                    job = json.loads(raw)
                except json.JSONDecodeError as e:
                    log.error("Invalid JSON in job", error=str(e), raw=raw[:200])
                    continue

                # Idempotency check
                job_hash = compute_job_hash(job)
                if not try_acquire_idempotency(r, job_hash):
                    log.info("Duplicate job skipped", job_hash=job_hash, job_id=job.get("job_id"))
                    continue

                jtype = job.get("type", "unknown")
                job_start = time.time()
                try:
                    if METRICS_AVAILABLE:
                        set_processing_jobs(1)
                    process_job(job)
                    if METRICS_AVAILABLE:
                        record_job_processed(jtype, True)
                        record_job_duration(jtype, time.time() - job_start)
                    release_idempotency(r, job_hash)
                except Exception as e:
                    if METRICS_AVAILABLE:
                        record_job_processed(jtype, False)
                        record_job_duration(jtype, time.time() - job_start)
                    retry_count = get_retry_count(job)
                    if retry_count >= MAX_RETRIES:
                        move_to_dlq(r, job, str(e))
                        release_idempotency(r, job_hash)  # Allow future retries after manual intervention
                    else:
                        increment_retry(job)
                        delay = calculate_backoff(retry_count + 1)
                        log.warning("Job failed, requeueing", job_id=job.get("job_id"), retry_count=retry_count+1, delay=delay, error=str(e))
                        release_idempotency(r, job_hash)
                        requeue_with_delay(r, job, delay)
                finally:
                    if METRICS_AVAILABLE:
                        set_processing_jobs(0)

            # SLA breach scan
            scan_ticks += 1
            if scan_ticks >= scan_every:
                scan_ticks = 0
                try:
                    emitted = check_sla_breaches()
                    if emitted:
                        log.info("SLA scan emitted breach notifications", count=emitted)
                except Exception as e:
                    log.warning("SLA scan failed", error=str(e))

        except redis.exceptions.ConnectionError as e:
            log.error("Redis connection lost, reconnecting", error=str(e))
            time.sleep(5)
            try:
                r = redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=30)
            except Exception:
                pass
        except KeyboardInterrupt:
            log.info("Worker stopped")
            break
        except Exception as e:
            log.error("Unexpected error", error=str(e))
            time.sleep(2)

if __name__ == "__main__":
    main()