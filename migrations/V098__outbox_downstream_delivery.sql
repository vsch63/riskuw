-- V098: Outbox table for reliable downstream delivery
CREATE TABLE outbox (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    aggregate_type varchar(50) NOT NULL,  -- 'policy', 'case', 'decision'
    aggregate_id uuid NOT NULL,
    event_type varchar(100) NOT NULL,     -- 'policy.created', 'case.referred', etc.
    payload jsonb NOT NULL,
    idempotency_key varchar(200) NOT NULL, -- e.g., 'policy:created:<policy_id>'
    status varchar(20) NOT NULL DEFAULT 'pending', -- 'pending', 'processing', 'completed', 'dead_letter'
    retry_count int NOT NULL DEFAULT 0,
    next_retry_at timestamptz DEFAULT now(),
    last_error text,
    created_at timestamptz DEFAULT now(),
    processed_at timestamptz,
    UNIQUE (tenant_id, idempotency_key)
);
CREATE INDEX idx_outbox_pending ON outbox(tenant_id, status, next_retry_at)
    WHERE status IN ('pending', 'processing');

-- RLS policy
ALTER TABLE outbox ENABLE ROW LEVEL SECURITY;
CREATE POLICY outbox_isolation ON outbox
    USING (tenant_id = current_setting('app.current_tenant_id')::uuid);