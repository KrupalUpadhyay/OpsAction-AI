CREATE TABLE public.documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL
        REFERENCES public.organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 120),
    source_filename TEXT NOT NULL,
    file_type TEXT NOT NULL CHECK (file_type IN ('pdf', 'docx')),
    extracted_text TEXT NOT NULL,
    page_count INTEGER CHECK (page_count IS NULL OR page_count > 0),
    character_count INTEGER NOT NULL CHECK (character_count > 0),
    status TEXT NOT NULL DEFAULT 'ready'
        CHECK (status IN ('ready', 'failed')),
    created_by UUID NOT NULL REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (organization_id, id)
);

CREATE INDEX idx_documents_org_created
    ON public.documents (organization_id, created_at DESC);

ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Analysts and managers can read source documents"
ON public.documents FOR SELECT TO authenticated
USING (
    EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = documents.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager', 'analyst')
    )
);

CREATE POLICY "Analysts and managers can add documents"
ON public.documents FOR INSERT TO authenticated
WITH CHECK (
    created_by = (SELECT auth.uid())
    AND EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = documents.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager', 'analyst')
    )
);

GRANT SELECT ON public.documents TO authenticated;
GRANT INSERT (
    id, organization_id, name, source_filename, file_type, extracted_text,
    page_count, character_count, status, created_by
) ON public.documents TO authenticated;

CREATE TABLE public.data_connections (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL
        REFERENCES public.organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 120),
    host TEXT NOT NULL,
    port INTEGER NOT NULL CHECK (port BETWEEN 1 AND 65535),
    database_name TEXT NOT NULL,
    username TEXT NOT NULL,
    encrypted_password TEXT NOT NULL,
    allowed_tables TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    sslmode TEXT NOT NULL DEFAULT 'require'
        CHECK (sslmode IN ('require', 'verify-ca', 'verify-full')),
    status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (status IN ('unverified', 'verified', 'failed')),
    created_by UUID NOT NULL REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (organization_id, name),
    UNIQUE (organization_id, id)
);

CREATE INDEX idx_data_connections_org_created
    ON public.data_connections (organization_id, created_at DESC);

ALTER TABLE public.data_connections ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Organization members can read connection metadata"
ON public.data_connections FOR SELECT TO authenticated
USING (public.is_org_member(organization_id));

CREATE POLICY "Admins and managers can add connections"
ON public.data_connections FOR INSERT TO authenticated
WITH CHECK (
    created_by = (SELECT auth.uid())
    AND EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = data_connections.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager')
    )
);

CREATE POLICY "Admins and managers can update connections"
ON public.data_connections FOR UPDATE TO authenticated
USING (
    EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = data_connections.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager')
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = data_connections.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager')
    )
);

-- Never return the encrypted credential through PostgREST select requests.
REVOKE ALL ON public.data_connections FROM anon, authenticated;
GRANT SELECT (
    id, organization_id, name, host, port, database_name, username,
    allowed_tables, sslmode, status, created_by, created_at, updated_at
) ON public.data_connections TO authenticated;
GRANT INSERT (
    organization_id, name, host, port, database_name, username,
    allowed_tables, encrypted_password, sslmode, status, created_by
) ON public.data_connections TO authenticated;
GRANT UPDATE (
    name, host, port, database_name, username, encrypted_password, sslmode,
    status, updated_at
) ON public.data_connections TO authenticated;
