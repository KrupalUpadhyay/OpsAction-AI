CREATE TABLE public.datasets (
    id UUID PRIMARY KEY,
    organization_id UUID NOT NULL
        REFERENCES public.organizations(id) ON DELETE CASCADE,

    name TEXT NOT NULL,
    source_filename TEXT NOT NULL,
    source_type TEXT NOT NULL
        CHECK (source_type IN ('csv', 'xlsx')),

    row_count BIGINT NOT NULL DEFAULT 0
        CHECK (row_count >= 0),

    column_mapping JSONB NOT NULL DEFAULT '{}'::jsonb,
    validation_summary JSONB NOT NULL DEFAULT '{}'::jsonb,

    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'validated', 'ready', 'failed')),

    created_by UUID NOT NULL REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (organization_id, id)
);

CREATE INDEX idx_datasets_organization_created
    ON public.datasets (organization_id, created_at DESC);

ALTER TABLE public.datasets ENABLE ROW LEVEL SECURITY;

-- All organization members can view dataset metadata.
CREATE POLICY "Organization members can view datasets"
ON public.datasets
FOR SELECT
TO authenticated
USING (public.is_org_member(organization_id));

-- Admins, managers, and analysts can register datasets.
CREATE POLICY "Authorized members can create datasets"
ON public.datasets
FOR INSERT
TO authenticated
WITH CHECK (
    created_by = (SELECT auth.uid())
    AND EXISTS (
        SELECT 1
        FROM public.organization_memberships AS membership
        WHERE membership.organization_id = datasets.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager', 'analyst')
    )
);

-- Admins, managers, and analysts can update dataset metadata.
CREATE POLICY "Authorized members can update datasets"
ON public.datasets
FOR UPDATE
TO authenticated
USING (
    EXISTS (
        SELECT 1
        FROM public.organization_memberships AS membership
        WHERE membership.organization_id = datasets.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager', 'analyst')
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1
        FROM public.organization_memberships AS membership
        WHERE membership.organization_id = datasets.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager', 'analyst')
    )
);

GRANT SELECT, INSERT, UPDATE
ON public.datasets
TO authenticated;
