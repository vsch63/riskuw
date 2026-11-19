"""
RiskUW Custom Prometheus Metrics
──────────────────────────────────
Centralized metric definitions for product extraction, job queue, and business KPIs.
"""
from __future__ import annotations

from prometheus_client import Counter, Histogram, Gauge

# ─── Product Extraction Metrics ────────────────────────────────────────────────

product_extractions_total = Counter(
    "product_extractions_total",
    "Total number of product extraction attempts",
    ["status"],  # success, error
)

product_extraction_duration_seconds = Histogram(
    "product_extraction_duration_seconds",
    "Time spent extracting product configuration from documents",
    buckets=[1, 2, 5, 10, 30, 60, 120, 300],
)

product_extraction_field_confidence = Gauge(
    "product_extraction_field_confidence",
    "Confidence score for each extracted field (0.0-1.0)",
    ["field"],
)

product_drafts_by_status = Gauge(
    "product_drafts_by_status",
    "Number of product drafts by status",
    ["status"],  # pending_review, approved, rejected, archived
)

# ─── Job Queue Metrics ─────────────────────────────────────────────────────────

job_queue_jobs_processed_total = Counter(
    "job_queue_jobs_processed_total",
    "Total number of jobs processed by the worker",
    ["job_type", "status"],  # status: success, failed
)

job_queue_job_duration_seconds = Histogram(
    "job_queue_job_duration_seconds",
    "Time spent processing each job",
    ["job_type"],
    buckets=[0.1, 0.5, 1, 2, 5, 10, 30, 60, 120, 300],
)

job_queue_pending_jobs = Gauge(
    "job_queue_pending_jobs",
    "Number of jobs pending in the queue",
)

job_queue_processing_jobs = Gauge(
    "job_queue_processing_jobs",
    "Number of jobs currently being processed",
)

job_queue_worker_last_heartbeat_timestamp = Gauge(
    "job_queue_worker_last_heartbeat_timestamp",
    "Unix timestamp of last heartbeat from each worker",
    ["worker_id"],
)

# ─── Business KPIs ─────────────────────────────────────────────────────────────

products_total = Gauge(
    "products_total",
    "Total number of active products",
)

products_by_type = Gauge(
    "products_by_type",
    "Number of products by type",
    ["product_type"],
)

uw_evaluations_total = Counter(
    "uw_evaluations_total",
    "Total number of underwriting evaluations",
    ["decision"],  # auto_approve, refer, auto_decline
)

uw_evaluation_duration_seconds = Histogram(
    "uw_evaluation_duration_seconds",
    "Time spent evaluating underwriting applications",
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5],
)

# ─── Helper Functions ──────────────────────────────────────────────────────────

def record_extraction_attempt(success: bool) -> None:
    """Record a product extraction attempt."""
    product_extractions_total.labels(status="success" if success else "error").inc()

def record_extraction_duration(seconds: float) -> None:
    """Record extraction duration."""
    product_extraction_duration_seconds.observe(seconds)

def set_field_confidence(field: str, confidence: float) -> None:
    """Set confidence for an extracted field."""
    product_extraction_field_confidence.labels(field=field).set(confidence)

def set_drafts_by_status(status: str, count: int) -> None:
    """Update draft count by status."""
    product_drafts_by_status.labels(status=status).set(count)

def record_job_processed(job_type: str, success: bool) -> None:
    """Record a job completion."""
    job_queue_jobs_processed_total.labels(
        job_type=job_type,
        status="success" if success else "failed"
    ).inc()

def record_job_duration(job_type: str, seconds: float) -> None:
    """Record job processing duration."""
    job_queue_job_duration_seconds.labels(job_type=job_type).observe(seconds)

def set_pending_jobs(count: int) -> None:
    """Set pending job count."""
    job_queue_pending_jobs.set(count)

def set_processing_jobs(count: int) -> None:
    """Set processing job count."""
    job_queue_processing_jobs.set(count)

def set_worker_heartbeat(worker_id: str) -> None:
    """Update worker heartbeat timestamp."""
    import time
    job_queue_worker_last_heartbeat_timestamp.labels(worker_id=worker_id).set(time.time())

def set_products_total(count: int) -> None:
    """Set total active products."""
    products_total.set(count)

def set_products_by_type(product_type: str, count: int) -> None:
    """Set products by type."""
    products_by_type.labels(product_type=product_type).set(count)

def record_uw_evaluation(decision: str) -> None:
    """Record an underwriting evaluation decision."""
    uw_evaluations_total.labels(decision=decision).inc()

def record_uw_evaluation_duration(seconds: float) -> None:
    """Record underwriting evaluation duration."""
    uw_evaluation_duration_seconds.observe(seconds)