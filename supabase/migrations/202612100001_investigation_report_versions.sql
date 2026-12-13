CREATE TABLE public.investigation_report_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL,
    report_id UUID NOT NULL,
    version_number INTEGER NOT NULL CHECK (version_number > 0),
    report JSONB NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('draft', 'final', 'rejected')),
    changed_by UUID REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (organization_id, report_id, version_number),
    FOREIGN KEY (organization_id, report_id)
        REFERENCES public.investigation_reports (organization_id, id) ON DELETE CASCADE
);

CREATE INDEX idx_investigation_report_versions_report
    ON public.investigation_report_versions (organization_id, report_id, version_number DESC);

ALTER TABLE public.investigation_report_versions ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Organization members can read report versions"
ON public.investigation_report_versions FOR SELECT TO authenticated
USING (public.is_org_member(organization_id));

REVOKE ALL ON public.investigation_report_versions FROM anon, authenticated;
GRANT SELECT ON public.investigation_report_versions TO authenticated;

-- Seed version one for any reports created before this migration.
INSERT INTO public.investigation_report_versions (
    organization_id, report_id, version_number, report, status, changed_by, created_at
)
SELECT organization_id, id, 1, report, status, created_by, created_at
FROM public.investigation_reports;

CREATE OR REPLACE FUNCTION public.snapshot_investigation_report_version()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    next_version INTEGER;
BEGIN
    SELECT COALESCE(MAX(version_number), 0) + 1
      INTO next_version
      FROM public.investigation_report_versions
     WHERE organization_id = NEW.organization_id
       AND report_id = NEW.id;

    INSERT INTO public.investigation_report_versions (
        organization_id, report_id, version_number, report, status, changed_by
    ) VALUES (
        NEW.organization_id, NEW.id, next_version, NEW.report, NEW.status, auth.uid()
    );
    RETURN NEW;
END;
$$;

CREATE TRIGGER investigation_report_version_on_insert
AFTER INSERT ON public.investigation_reports
FOR EACH ROW EXECUTE FUNCTION public.snapshot_investigation_report_version();

CREATE TRIGGER investigation_report_version_on_update
AFTER UPDATE OF report, status ON public.investigation_reports
FOR EACH ROW
WHEN (OLD.report IS DISTINCT FROM NEW.report OR OLD.status IS DISTINCT FROM NEW.status)
EXECUTE FUNCTION public.snapshot_investigation_report_version();
