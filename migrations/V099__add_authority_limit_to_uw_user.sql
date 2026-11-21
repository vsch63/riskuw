-- V099: Add authority_limit column to uw_user for agent authority enforcement
-- This allows agents to have a maximum face amount they can submit without referral

ALTER TABLE public.uw_user
ADD COLUMN IF NOT EXISTS authority_limit numeric(15,2);

COMMENT ON COLUMN public.uw_user.authority_limit IS 'Maximum face amount (sum assured) this agent can submit. NULL = unlimited. Only applies to role=agent.';

-- Create index for faster lookups
CREATE INDEX IF NOT EXISTS idx_uw_user_authority_limit
ON public.uw_user (authority_limit)
WHERE authority_limit IS NOT NULL;