-- V086__copilot_fixes.sql
-- This migration is a no-op - all copilot tables and functions are created in V084 and V085.
-- This file exists to maintain migration sequence compatibility.
-- If any future fixes are needed, they can be added here.

-- Ensure pgvector extension exists (already created in V084)
CREATE EXTENSION IF NOT EXISTS vector;

-- No-op: tables copilot_run, copilot_feedback, copilot_guideline_document,
-- copilot_guideline_chunk, copilot_override_analytics, and function
-- search_guideline_chunks are all created in V084 and V085.

-- Grant permissions (idempotent)
GRANT SELECT, INSERT, UPDATE, DELETE ON copilot_guideline_chunk TO riskuw_app;
GRANT SELECT ON copilot_override_analytics TO riskuw_app;