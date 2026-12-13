-- Re-apply the narrow table grants after creating the Phase 6 tables.
-- This is safe both after 202612100002 and on a fresh database.
REVOKE ALL ON public.action_requests FROM anon, authenticated;
GRANT SELECT ON public.action_requests TO authenticated;
GRANT INSERT (
    organization_id, report_id, action_type, title, description, requested_by
) ON public.action_requests TO authenticated;

REVOKE ALL ON public.follow_up_tasks FROM anon, authenticated;
GRANT SELECT ON public.follow_up_tasks TO authenticated;

REVOKE ALL ON public.action_executions FROM anon, authenticated;
GRANT SELECT ON public.action_executions TO authenticated;

REVOKE ALL ON public.revenue_monitoring_runs FROM anon, authenticated;
GRANT SELECT ON public.revenue_monitoring_runs TO authenticated;
GRANT INSERT (
    organization_id, dataset_id, action_request_id, baseline_month,
    comparison_month, baseline_revenue, comparison_revenue, change_amount,
    change_percent, trend, created_by
) ON public.revenue_monitoring_runs TO authenticated;

REVOKE ALL ON public.audit_events FROM anon, authenticated;
GRANT SELECT ON public.audit_events TO authenticated;

REVOKE ALL ON FUNCTION public.record_phase6_audit_event() FROM PUBLIC;
