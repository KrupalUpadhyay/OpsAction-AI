ALTER TABLE public.datasets
    DROP CONSTRAINT IF EXISTS datasets_source_type_check;

ALTER TABLE public.datasets
    ADD CONSTRAINT datasets_source_type_check
    CHECK (source_type IN ('csv', 'xlsx', 'demo'));
