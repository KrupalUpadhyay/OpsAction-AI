CREATE OR REPLACE FUNCTION public.add_organization_member(
    p_org_id UUID,
    p_user_id UUID,
    p_role TEXT
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    actor_role TEXT;
BEGIN
    PERFORM 1
    FROM public.organizations
    WHERE id = p_org_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Organization not found';
    END IF;

    SELECT role INTO actor_role
    FROM public.organization_memberships
    WHERE organization_id = p_org_id
      AND user_id = auth.uid();

    IF actor_role IS NULL OR actor_role NOT IN ('admin', 'manager') THEN
        RAISE EXCEPTION 'Insufficient permissions';
    END IF;

    IF p_role IS NULL
        OR p_role NOT IN ('admin', 'manager', 'analyst', 'viewer') THEN
        RAISE EXCEPTION 'Invalid role';
    END IF;

    IF actor_role = 'manager'
       AND p_role NOT IN ('analyst', 'viewer') THEN
        RAISE EXCEPTION 'Managers can only add analysts or viewers';
    END IF;

    INSERT INTO public.organization_memberships (
        organization_id, user_id, role
    )
    VALUES (p_org_id, p_user_id, p_role);
END;
$$;


CREATE OR REPLACE FUNCTION public.update_organization_member_role(
    p_org_id UUID,
    p_user_id UUID,
    p_new_role TEXT
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    actor_role TEXT;
    target_role TEXT;
    admin_count INTEGER;
BEGIN

    PERFORM 1
    FROM public.organizations
    WHERE id = p_org_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Organization not found';
    END IF;

    SELECT role INTO actor_role
    FROM public.organization_memberships
    WHERE organization_id = p_org_id
      AND user_id = auth.uid();

    IF actor_role IS NULL OR actor_role NOT IN ('admin', 'manager') THEN
        RAISE EXCEPTION 'Insufficient permissions';
    END IF;

    IF p_new_role IS NULL
        OR p_new_role NOT IN ('admin', 'manager', 'analyst', 'viewer') THEN
        RAISE EXCEPTION 'Invalid role';
    END IF;

    SELECT role INTO target_role
    FROM public.organization_memberships
    WHERE organization_id = p_org_id
      AND user_id = p_user_id;

    IF target_role IS NULL THEN
        RAISE EXCEPTION 'Member not found';
    END IF;

    IF actor_role = 'manager'
       AND (target_role IN ('admin', 'manager')
            OR p_new_role IN ('admin', 'manager')) THEN
        RAISE EXCEPTION 'Managers cannot modify admin or manager roles';
    END IF;

    IF target_role = 'admin' AND p_new_role <> 'admin' THEN
        SELECT COUNT(*) INTO admin_count
        FROM public.organization_memberships
        WHERE organization_id = p_org_id
          AND role = 'admin';

        IF admin_count <= 1 THEN
            RAISE EXCEPTION 'Organization must retain at least one admin';
        END IF;
    END IF;

    UPDATE public.organization_memberships
    SET role = p_new_role
    WHERE organization_id = p_org_id
      AND user_id = p_user_id;
END;
$$;


CREATE OR REPLACE FUNCTION public.remove_organization_member(
    p_org_id UUID,
    p_user_id UUID
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    actor_role TEXT;
    target_role TEXT;
    admin_count INTEGER;
BEGIN

    PERFORM 1
    FROM public.organizations
    WHERE id = p_org_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Organization not found';
    END IF;

    SELECT role INTO actor_role
    FROM public.organization_memberships
    WHERE organization_id = p_org_id
      AND user_id = auth.uid();

    IF actor_role IS NULL OR actor_role NOT IN ('admin', 'manager') THEN
        RAISE EXCEPTION 'Insufficient permissions';
    END IF;

    SELECT role INTO target_role
    FROM public.organization_memberships
    WHERE organization_id = p_org_id
      AND user_id = p_user_id;

    IF target_role IS NULL THEN
        RAISE EXCEPTION 'Member not found';
    END IF;

    IF actor_role = 'manager'
       AND target_role IN ('admin', 'manager') THEN
        RAISE EXCEPTION 'Managers cannot remove admins or managers';
    END IF;

    IF target_role = 'admin' THEN
        SELECT COUNT(*) INTO admin_count
        FROM public.organization_memberships
        WHERE organization_id = p_org_id
          AND role = 'admin';

        IF admin_count <= 1 THEN
            RAISE EXCEPTION 'Organization must retain at least one admin';
        END IF;
    END IF;

    DELETE FROM public.organization_memberships
    WHERE organization_id = p_org_id
      AND user_id = p_user_id;
END;
$$;


REVOKE ALL ON FUNCTION public.add_organization_member(UUID, UUID, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.update_organization_member_role(UUID, UUID, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.remove_organization_member(UUID, UUID) FROM PUBLIC;

GRANT EXECUTE ON FUNCTION public.add_organization_member(UUID, UUID, TEXT) TO authenticated;
GRANT EXECUTE ON FUNCTION public.update_organization_member_role(UUID, UUID, TEXT) TO authenticated;
GRANT EXECUTE ON FUNCTION public.remove_organization_member(UUID, UUID) TO authenticated;