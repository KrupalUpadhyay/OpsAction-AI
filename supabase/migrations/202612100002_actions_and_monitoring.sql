CREATE TABLE public.action_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL
        REFERENCES public.organizations(id) ON DELETE CASCADE,
    report_id UUID,
    action_type TEXT NOT NULL
        CHECK (action_type IN ('create_follow_up_task')),
    title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 200),
    description TEXT NOT NULL CHECK (length(trim(description)) BETWEEN 1 AND 4000),
    status TEXT NOT NULL DEFAULT 'pending_approval'
        CHECK (status IN ('pending_approval', 'approved', 'rejected', 'completed')),
    requested_by UUID NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id),
    decided_by UUID REFERENCES auth.users(id),
    decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (organization_id, id),
    FOREIGN KEY (organization_id, report_id)
        REFERENCES public.investigation_reports (organization_id, id) ON DELETE CASCADE
);

CREATE INDEX idx_action_requests_org_status_created
    ON public.action_requests (organization_id, status, created_at DESC);
ALTER TABLE public.action_requests ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.action_requests FROM anon, authenticated;

CREATE POLICY "Organization members can read action requests"
ON public.action_requests FOR SELECT TO authenticated
USING (public.is_org_member(organization_id));

CREATE POLICY "Analysts and managers can request actions"
ON public.action_requests FOR INSERT TO authenticated
WITH CHECK (
    status = 'pending_approval'
    AND requested_by = (SELECT auth.uid())
    AND EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = action_requests.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager', 'analyst')
    )
);

GRANT SELECT ON public.action_requests TO authenticated;
GRANT INSERT (
    organization_id, report_id, action_type, title, description, requested_by
) ON public.action_requests TO authenticated;

CREATE TABLE public.follow_up_tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL,
    action_request_id UUID NOT NULL,
    title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 200),
    description TEXT NOT NULL CHECK (length(trim(description)) BETWEEN 1 AND 4000),
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done')),
    created_by UUID NOT NULL REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (organization_id, id),
    UNIQUE (organization_id, action_request_id),
    FOREIGN KEY (organization_id, action_request_id)
        REFERENCES public.action_requests (organization_id, id) ON DELETE CASCADE
);

CREATE INDEX idx_follow_up_tasks_org_created
    ON public.follow_up_tasks (organization_id, created_at DESC);
ALTER TABLE public.follow_up_tasks ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.follow_up_tasks FROM anon, authenticated;
CREATE POLICY "Organization members can read follow-up tasks"
ON public.follow_up_tasks FOR SELECT TO authenticated
USING (public.is_org_member(organization_id));
GRANT SELECT ON public.follow_up_tasks TO authenticated;

CREATE TABLE public.action_executions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL,
    action_request_id UUID NOT NULL,
    task_id UUID NOT NULL,
    idempotency_key TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('completed', 'failed')),
    result JSONB NOT NULL DEFAULT '{}'::JSONB CHECK (jsonb_typeof(result) = 'object'),
    executed_by UUID NOT NULL REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (organization_id, id),
    UNIQUE (organization_id, action_request_id),
    UNIQUE (organization_id, idempotency_key),
    FOREIGN KEY (organization_id, action_request_id)
        REFERENCES public.action_requests (organization_id, id) ON DELETE CASCADE,
    FOREIGN KEY (organization_id, task_id)
        REFERENCES public.follow_up_tasks (organization_id, id) ON DELETE CASCADE
);

CREATE INDEX idx_action_executions_org_created
    ON public.action_executions (organization_id, created_at DESC);
ALTER TABLE public.action_executions ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.action_executions FROM anon, authenticated;
CREATE POLICY "Organization members can read action executions"
ON public.action_executions FOR SELECT TO authenticated
USING (public.is_org_member(organization_id));
GRANT SELECT ON public.action_executions TO authenticated;

CREATE TABLE public.revenue_monitoring_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL,
    dataset_id UUID NOT NULL,
    action_request_id UUID,
    baseline_month TEXT NOT NULL CHECK (baseline_month ~ '^\d{4}-(0[1-9]|1[0-2])$'),
    comparison_month TEXT NOT NULL CHECK (comparison_month ~ '^\d{4}-(0[1-9]|1[0-2])$'),
    baseline_revenue NUMERIC NOT NULL,
    comparison_revenue NUMERIC NOT NULL,
    change_amount NUMERIC NOT NULL,
    change_percent NUMERIC,
    trend TEXT NOT NULL CHECK (trend IN ('increased', 'decreased', 'unchanged')),
    created_by UUID NOT NULL REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (organization_id, id),
    FOREIGN KEY (organization_id, dataset_id)
        REFERENCES public.datasets (organization_id, id) ON DELETE CASCADE,
    FOREIGN KEY (organization_id, action_request_id)
        REFERENCES public.action_requests (organization_id, id) ON DELETE CASCADE
);

CREATE INDEX idx_revenue_monitoring_org_created
    ON public.revenue_monitoring_runs (organization_id, created_at DESC);
ALTER TABLE public.revenue_monitoring_runs ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.revenue_monitoring_runs FROM anon, authenticated;
CREATE POLICY "Organization members can read revenue monitoring runs"
ON public.revenue_monitoring_runs FOR SELECT TO authenticated
USING (public.is_org_member(organization_id));
CREATE POLICY "Analysts and managers can record revenue monitoring runs"
ON public.revenue_monitoring_runs FOR INSERT TO authenticated
WITH CHECK (
    created_by = (SELECT auth.uid())
    AND EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = revenue_monitoring_runs.organization_id
          AND membership.user_id = (SELECT auth.uid())
          AND membership.role IN ('admin', 'manager', 'analyst')
    )
    AND (
        action_request_id IS NULL OR EXISTS (
            SELECT 1 FROM public.action_requests AS action
            WHERE action.organization_id = revenue_monitoring_runs.organization_id
              AND action.id = revenue_monitoring_runs.action_request_id
              AND action.status = 'completed'
        )
    )
);
GRANT SELECT ON public.revenue_monitoring_runs TO authenticated;
GRANT INSERT (
    organization_id, dataset_id, action_request_id, baseline_month,
    comparison_month, baseline_revenue, comparison_revenue, change_amount,
    change_percent, trend, created_by
) ON public.revenue_monitoring_runs TO authenticated;

CREATE TABLE public.audit_events (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    actor_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    entity_type TEXT NOT NULL,
    entity_id UUID NOT NULL,
    event_type TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::JSONB CHECK (jsonb_typeof(details) = 'object'),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_events_org_time
    ON public.audit_events (organization_id, occurred_at DESC, id DESC);
ALTER TABLE public.audit_events ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.audit_events FROM anon, authenticated;
CREATE POLICY "Organization members can read audit events"
ON public.audit_events FOR SELECT TO authenticated
USING (public.is_org_member(organization_id));
GRANT SELECT ON public.audit_events TO authenticated;

CREATE OR REPLACE FUNCTION public.record_phase6_audit_event()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    row_data JSONB := to_jsonb(NEW);
    old_data JSONB;
    audit_type TEXT;
    audit_entity TEXT;
    audit_details JSONB;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        old_data := to_jsonb(OLD);
        IF old_data ->> 'status' IS NOT DISTINCT FROM row_data ->> 'status' THEN
            RETURN NEW;
        END IF;
    END IF;

    audit_entity := TG_ARGV[0];
    IF TG_TABLE_NAME = 'action_requests' THEN
        audit_type := CASE
            WHEN TG_OP = 'INSERT' THEN 'action.requested'
            WHEN row_data ->> 'status' = 'completed' THEN 'action.completed'
            WHEN row_data ->> 'status' = 'approved' THEN 'action.approved'
            WHEN row_data ->> 'status' = 'rejected' THEN 'action.rejected'
            ELSE 'action.status_changed'
        END;
        audit_details := jsonb_build_object(
            'action_type', row_data ->> 'action_type',
            'status', row_data ->> 'status',
            'report_id', row_data ->> 'report_id'
        );
    ELSIF TG_TABLE_NAME = 'action_executions' THEN
        audit_type := 'action.execution_recorded';
        audit_details := jsonb_build_object(
            'action_request_id', row_data ->> 'action_request_id',
            'status', row_data ->> 'status',
            'task_id', row_data ->> 'task_id'
        );
    ELSE
        audit_type := 'monitoring.revenue_comparison_recorded';
        audit_details := jsonb_build_object(
            'dataset_id', row_data ->> 'dataset_id',
            'action_request_id', row_data ->> 'action_request_id',
            'baseline_month', row_data ->> 'baseline_month',
            'comparison_month', row_data ->> 'comparison_month',
            'trend', row_data ->> 'trend'
        );
    END IF;

    INSERT INTO public.audit_events (
        organization_id, actor_id, entity_type, entity_id, event_type, details
    ) VALUES (
        (row_data ->> 'organization_id')::UUID,
        auth.uid(),
        audit_entity,
        (row_data ->> 'id')::UUID,
        audit_type,
        audit_details
    );
    RETURN NEW;
END;
$$;

CREATE TRIGGER action_requests_audit
AFTER INSERT OR UPDATE ON public.action_requests
FOR EACH ROW EXECUTE FUNCTION public.record_phase6_audit_event('action_request');
CREATE TRIGGER action_executions_audit
AFTER INSERT ON public.action_executions
FOR EACH ROW EXECUTE FUNCTION public.record_phase6_audit_event('action_execution');
CREATE TRIGGER revenue_monitoring_audit
AFTER INSERT ON public.revenue_monitoring_runs
FOR EACH ROW EXECUTE FUNCTION public.record_phase6_audit_event('revenue_monitoring_run');

REVOKE ALL ON FUNCTION public.record_phase6_audit_event() FROM PUBLIC;

CREATE OR REPLACE FUNCTION public.decide_action_request(
    p_organization_id UUID,
    p_action_id UUID,
    p_approved BOOLEAN
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    action_row public.action_requests%ROWTYPE;
BEGIN
    IF auth.uid() IS NULL THEN
        RAISE EXCEPTION 'Authentication required';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = p_organization_id
          AND membership.user_id = auth.uid()
          AND membership.role IN ('admin', 'manager')
    ) THEN
        RAISE EXCEPTION 'Insufficient organization permissions';
    END IF;

    SELECT * INTO action_row
    FROM public.action_requests
    WHERE organization_id = p_organization_id AND id = p_action_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Action request not found';
    END IF;
    IF action_row.status <> 'pending_approval' THEN
        RAISE EXCEPTION 'Action request is no longer pending';
    END IF;

    UPDATE public.action_requests
    SET status = CASE WHEN p_approved THEN 'approved' ELSE 'rejected' END,
        decided_by = auth.uid(),
        decided_at = NOW(),
        updated_at = NOW()
    WHERE organization_id = p_organization_id AND id = p_action_id
    RETURNING * INTO action_row;

    RETURN to_jsonb(action_row);
END;
$$;

CREATE OR REPLACE FUNCTION public.execute_approved_action(
    p_organization_id UUID,
    p_action_id UUID,
    p_idempotency_key TEXT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    action_row public.action_requests%ROWTYPE;
    task_row public.follow_up_tasks%ROWTYPE;
    execution_row public.action_executions%ROWTYPE;
BEGIN
    IF auth.uid() IS NULL THEN
        RAISE EXCEPTION 'Authentication required';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.organization_memberships AS membership
        WHERE membership.organization_id = p_organization_id
          AND membership.user_id = auth.uid()
          AND membership.role IN ('admin', 'manager')
    ) THEN
        RAISE EXCEPTION 'Insufficient organization permissions';
    END IF;
    IF p_idempotency_key IS NULL OR length(trim(p_idempotency_key)) NOT BETWEEN 1 AND 160 THEN
        RAISE EXCEPTION 'A valid idempotency key is required';
    END IF;

    SELECT * INTO action_row
    FROM public.action_requests
    WHERE organization_id = p_organization_id AND id = p_action_id
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Action request not found';
    END IF;

    SELECT * INTO execution_row
    FROM public.action_executions
    WHERE organization_id = p_organization_id
      AND action_request_id = p_action_id;
    IF FOUND THEN
        IF execution_row.idempotency_key <> p_idempotency_key THEN
            RAISE EXCEPTION 'Action request was already executed with a different key';
        END IF;
        RETURN to_jsonb(execution_row);
    END IF;

    IF action_row.status <> 'approved' THEN
        RAISE EXCEPTION 'Only approved actions can be executed';
    END IF;
    IF action_row.action_type <> 'create_follow_up_task' THEN
        RAISE EXCEPTION 'Unsupported action type';
    END IF;

    INSERT INTO public.follow_up_tasks (
        organization_id, action_request_id, title, description, created_by
    ) VALUES (
        p_organization_id, p_action_id, action_row.title,
        action_row.description, auth.uid()
    ) RETURNING * INTO task_row;

    INSERT INTO public.action_executions (
        organization_id, action_request_id, task_id, idempotency_key,
        status, result, executed_by
    ) VALUES (
        p_organization_id, p_action_id, task_row.id, p_idempotency_key,
        'completed', jsonb_build_object('task_id', task_row.id, 'task_status', task_row.status),
        auth.uid()
    ) RETURNING * INTO execution_row;

    UPDATE public.action_requests
    SET status = 'completed', updated_at = NOW()
    WHERE organization_id = p_organization_id AND id = p_action_id;

    RETURN to_jsonb(execution_row);
END;
$$;

REVOKE ALL ON FUNCTION public.decide_action_request(UUID, UUID, BOOLEAN) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.decide_action_request(UUID, UUID, BOOLEAN) TO authenticated;
REVOKE ALL ON FUNCTION public.execute_approved_action(UUID, UUID, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.execute_approved_action(UUID, UUID, TEXT) TO authenticated;
