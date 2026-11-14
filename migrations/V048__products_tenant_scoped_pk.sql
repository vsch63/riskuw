-- ============================================================
-- V048__products_tenant_scoped_pk.sql
-- Change products PK from (product_code) to (tenant_id, product_code)
-- to allow same product_code across multiple tenants.
-- Must run after V042 which added tenant_id column.
-- ============================================================

-- Drop the old primary key constraint
ALTER TABLE public.products
    DROP CONSTRAINT IF EXISTS products_pkey;

-- Add new composite primary key
ALTER TABLE public.products
    ADD CONSTRAINT products_pkey PRIMARY KEY (tenant_id, product_code);

-- The existing index idx_products_tenant (tenant_id, product_code) now serves the PK
-- No additional index needed