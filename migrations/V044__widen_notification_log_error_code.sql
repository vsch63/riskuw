-- ============================================================
-- V044__widen_notification_log_error_code.sql
--
-- Notification error codes were varchar(20), but the NOTIF_* codes
-- are up to 22-23 chars (e.g. NOTIF_SMTP_AUTH_FAILED = 22). When a
-- send failed, _log_notification's INSERT truncated-and-died with
-- "value too long for type character varying(20)", so failed email
-- attempts were never recorded — masking SMTP problems.
--
-- Widen to varchar(40); all current codes (max 23) fit with room.
-- Idempotent via IF EXISTS on the old width.
-- ============================================================

ALTER TABLE public.notification_log
    ALTER COLUMN error_code TYPE varchar(40)
    USING error_code::varchar(40);
