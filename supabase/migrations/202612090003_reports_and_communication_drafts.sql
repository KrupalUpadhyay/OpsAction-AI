CREATE TABLE public.investigation_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL
        REFERENCES public.organizations(id) ON DELETE CASCADE,
    dataset_id UUID NOT NULL,
    title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 200),
    report JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'final', 'rejected')),
    created_by UUID NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (organization_id, id),
    FOREIGN KEY (organization_id, dataset_id)
        REFERENCES public.datasets (organization_id, id) ON DELETE CASCADE
);

CREATE INDEX idx_investigation_reports_org_created
    ON public.investigation_reports (organization_id, created_at DESC);
ALTER TABLE public.investigation_reports ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Organization members can read reports"
ON public.investigation_reports FOR SELECT TO authenticated
USING (public.is_org_member(organization_id));

CREATE POLICY "Analysts and managers can create reports"
ON public.investigation_reports FOR INSERT TO authenticated
WITH CHECK (
    created_by = (SELECT auth.uid())
    AND EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = investigation_reports.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager', 'analyst')
    )
);

CREATE POLICY "Admins and managers can review reports"
ON public.investigation_reports FOR UPDATE TO authenticated
USING (
    EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = investigation_reports.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager')
    )
)
WITH CHECK (
    status IN ('final', 'rejected')
    AND EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = investigation_reports.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager')
    )
);

GRANT SELECT ON public.investigation_reports TO authenticated;
GRANT INSERT (id, organization_id, dataset_id, title, report, status, created_by)
    ON public.investigation_reports TO authenticated;
GRANT UPDATE (report, status) ON public.investigation_reports TO authenticated;

CREATE TABLE public.communication_drafts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL
        REFERENCES public.organizations(id) ON DELETE CASCADE,
    report_id UUID,
    channel TEXT NOT NULL CHECK (channel IN ('email', 'slack')),
    recipients JSONB NOT NULL CHECK (
        jsonb_typeof(recipients) = 'array'
        AND jsonb_array_length(recipients) BETWEEN 1 AND 20
    ),
    subject TEXT NOT NULL CHECK (length(trim(subject)) BETWEEN 1 AND 200),
    body TEXT NOT NULL CHECK (length(trim(body)) BETWEEN 1 AND 10000),
    status TEXT NOT NULL DEFAULT 'pending_approval'
        CHECK (status IN ('pending_approval', 'approved', 'rejected', 'sent')),
    created_by UUID NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (organization_id, id),
    FOREIGN KEY (organization_id, report_id)
        REFERENCES public.investigation_reports (organization_id, id) ON DELETE CASCADE
);

CREATE INDEX idx_communication_drafts_org_created
    ON public.communication_drafts (organization_id, created_at DESC);
ALTER TABLE public.communication_drafts ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Organization members can read communication drafts"
ON public.communication_drafts FOR SELECT TO authenticated
USING (public.is_org_member(organization_id));

CREATE POLICY "Analysts and managers can create communication drafts"
ON public.communication_drafts FOR INSERT TO authenticated
WITH CHECK (
    status = 'pending_approval'
    AND created_by = (SELECT auth.uid())
    AND EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = communication_drafts.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager', 'analyst')
    )
);

GRANT SELECT ON public.communication_drafts TO authenticated;
GRANT INSERT (
    organization_id, report_id, channel, recipients, subject, body, status, created_by
) ON public.communication_drafts TO authenticated;
