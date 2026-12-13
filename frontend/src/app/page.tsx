"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import type { ButtonHTMLAttributes } from "react";
import type { Session } from "@supabase/supabase-js";
import { api } from "@/lib/api";
import { getSupabase } from "@/lib/supabase";

type Org = { id: string; name: string; slug: string; role?: string };
type Dataset = { id: string; name: string; source_filename?: string; row_count: number; status: string; created_at: string };
type Report = { id: string; title: string; status: string; report: Record<string, unknown>; created_at: string };
type Action = { id: string; title: string; description: string; status: string; report_id?: string | null; created_at: string };
type Tab = "Overview" | "Investigations" | "Data" | "Reports" | "Approvals" | "Monitoring" | "Settings";
const tabs: Tab[] = ["Overview", "Investigations", "Data", "Reports", "Approvals", "Monitoring", "Settings"];
const roles = ["admin", "manager", "analyst", "viewer"];

function pretty(value: unknown) {
  if (value == null) return "—";
  if (typeof value === "number") return new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value);
  if (typeof value === "string") return value.replaceAll("_", " ");
  return JSON.stringify(value);
}
function Button({ children, ...props }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button {...props} className={`button ${props.className ?? ""}`}>{children}</button>;
}
function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}</label>;
}
function Card({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return <section className="card"><div className="card-heading"><h2>{title}</h2>{action}</div>{children}</section>;
}

export default function Home() {
  const supabase = useMemo(() => getSupabase(), []);
  const [session, setSession] = useState<Session | null>(null);
  const [authReady, setAuthReady] = useState(() => !(process.env.NEXT_PUBLIC_SUPABASE_URL && process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY));
  const [authMode, setAuthMode] = useState<"signin" | "signup">("signin");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authMessage, setAuthMessage] = useState("");
  const [orgs, setOrgs] = useState<Org[]>([]);
  const [orgId, setOrgId] = useState("");
  const [orgName, setOrgName] = useState("");
  const [tab, setTab] = useState<Tab>("Overview");
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [reports, setReports] = useState<Report[]>([]);
  const [focusedReportId, setFocusedReportId] = useState("");
  const [actions, setActions] = useState<Action[]>([]);
  const [tasks, setTasks] = useState<Record<string, unknown>[]>([]);
  const [docs, setDocs] = useState<Record<string, unknown>[]>([]);
  const [connections, setConnections] = useState<Record<string, unknown>[]>([]);
  const [monitoring, setMonitoring] = useState<Record<string, unknown>[]>([]);
  const [members, setMembers] = useState<Record<string, unknown>[]>([]);
  const [auditEvents, setAuditEvents] = useState<Record<string, unknown>[]>([]);
  const [kpis, setKpis] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [question, setQuestion] = useState("");
  const [docQuery, setDocQuery] = useState("");
  const [memberUserId, setMemberUserId] = useState("");
  const [memberRole, setMemberRole] = useState("analyst");
  const refreshSequence = useRef(0);

  useEffect(() => {
    if (!supabase) return;
    supabase.auth.getSession().then(({ data }) => { setSession(data.session); setAuthReady(true); });
    const { data } = supabase.auth.onAuthStateChange((_event, next) => setSession(next));
    return () => data.subscription.unsubscribe();
  }, [supabase]);

  const loadOrgs = useCallback(async (current: Session) => {
    const rows = await api<Org[]>("organizations", current);
    setOrgs(rows);
    setOrgId((previous) => rows.some((row) => row.id === previous) ? previous : rows[0]?.id ?? "");
  }, []);
  useEffect(() => {
    if (!session) return;
    const timer = setTimeout(() => { loadOrgs(session).catch((e) => setError(e.message)); }, 0);
    return () => clearTimeout(timer);
  }, [session, loadOrgs]);
  useEffect(() => {
    if (!session || !orgId) return;
    api<Org>(`organizations/${orgId}`, session).then((detail) => setOrgs((current) => current.map((org) => org.id === detail.id ? { ...org, role: detail.role } : org))).catch(() => undefined);
  }, [orgId, session]);

  const refresh = useCallback(async () => {
    if (!session || !orgId) return;
    const sequence = ++refreshSequence.current;
    setError("");
    setKpis(null);
    const base = `organizations/${orgId}`;
    const requests = await Promise.allSettled([
      api<Dataset[]>(`${base}/datasets`, session), api<Report[]>(`${base}/reports`, session),
      api<Action[]>(`${base}/actions`, session), api<Record<string, unknown>[]>(`${base}/tasks`, session),
      api<Record<string, unknown>[]>(`${base}/documents`, session), api<Record<string, unknown>[]>(`${base}/connections`, session),
      api<Record<string, unknown>[]>(`${base}/monitoring/revenue`, session), api<Record<string, unknown>[]>(`${base}/members`, session),
      api<Record<string, unknown>[]>(`${base}/audit-events`, session),
    ]);
    if (sequence !== refreshSequence.current) return;
    const setters = [setDatasets, setReports, setActions, setTasks, setDocs, setConnections, setMonitoring, setMembers, setAuditEvents] as const;
    requests.forEach((result, i) => { setters[i](result.status === "fulfilled" ? result.value as never : [] as never); });
    const firstReady = requests[0].status === "fulfilled" ? (requests[0].value as Dataset[]).find((d) => d.status === "ready") : undefined;
    if (firstReady) {
      try {
        const latestKpis = await api<Record<string, unknown>>(`${base}/datasets/${firstReady.id}/kpis`, session);
        if (sequence === refreshSequence.current) setKpis(latestKpis);
      } catch { if (sequence === refreshSequence.current) setKpis(null); }
    } else setKpis(null);
  }, [orgId, session]);
  useEffect(() => {
    const timer = setTimeout(() => { void refresh(); }, 0);
    return () => clearTimeout(timer);
  }, [refresh]);

  async function perform(task: () => Promise<unknown>, message?: string) {
    setBusy(true); setError(""); setNotice("");
    try { await task(); if (message) setNotice(message); await refresh(); }
    catch (e) { setError(e instanceof Error ? e.message : "Something went wrong"); }
    finally { setBusy(false); }
  }
  async function authSubmit(event: FormEvent) {
    event.preventDefault(); setAuthMessage("");
    if (!supabase) return;
    const result = authMode === "signin"
      ? await supabase.auth.signInWithPassword({ email: authEmail, password: authPassword })
      : await supabase.auth.signUp({ email: authEmail, password: authPassword });
    if (result.error) setAuthMessage(result.error.message);
    else if (authMode === "signup" && !result.data.session) setAuthMessage("Check your email to confirm your account, then sign in.");
  }
  async function createOrg(event: FormEvent) {
    event.preventDefault(); if (!session) return;
    const slug = orgName.toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    await perform(async () => { const created = await api<{ organization_id: string }>("organizations", session, { method: "POST", body: JSON.stringify({ name: orgName, slug }) }); await loadOrgs(session); setOrgId(created.organization_id); }, "Organization created.");
  }
  async function upload(event: FormEvent<HTMLFormElement>, endpoint: "datasets" | "documents") {
    event.preventDefault(); if (!session || !orgId) return;
    const formElement = event.currentTarget;
    const form = new FormData(formElement); const file = form.get("file");
    if (!(file instanceof File) || !file.size) throw new Error("Choose a file first.");
    await perform(async () => { await api(`organizations/${orgId}/${endpoint}`, session, { method: "POST", body: form }); formElement.reset(); }, endpoint === "datasets" ? "Dataset uploaded." : "Document uploaded.");
  }
  async function downloadReport(id: string, title: string) {
    if (!session || !orgId) return;
    try {
      const blob = await api<Blob>(`organizations/${orgId}/reports/${id}/pdf`, session);
      const url = URL.createObjectURL(blob); const link = document.createElement("a"); link.href = url; link.download = `${title || "report"}.pdf`; link.click(); URL.revokeObjectURL(url);
    } catch (e) { setError(e instanceof Error ? e.message : "PDF export failed"); }
  }
  async function submitInvestigation(event: FormEvent) {
    event.preventDefault(); if (!session || !orgId) return;
    if (!datasets.some((item) => item.status === "ready")) { setError("Add a ready dataset before investigating."); return; }
    setBusy(true); setError(""); setNotice(""); setFocusedReportId("");
    try {
      const result = await api<{ report_id: string }>(`organizations/${orgId}/investigations`, session, { method: "POST", body: JSON.stringify({ question }) });
      setFocusedReportId(result.report_id);
      setNotice("Investigation complete. Review the evidence and report below.");
      await refresh();
    } catch (e) { setError(e instanceof Error ? e.message : "Investigation failed"); }
    finally { setBusy(false); }
  }
  const activeOrg = orgs.find((item) => item.id === orgId);
  const focusedReport = reports.find((report) => report.id === focusedReportId);
  const canManageData = ["admin", "manager", "analyst"].includes(activeOrg?.role ?? "");
  const canManageIntegrations = ["admin", "manager"].includes(activeOrg?.role ?? "");
  const canRunInvestigations = canManageData;
  const canRequestActions = canManageData;

  if (!authReady) return <main className="auth-page"><div className="auth-card">Loading secure workspace…</div></main>;
  if (!session) return <main className="auth-page"><form className="auth-card" onSubmit={authSubmit}>
    <div className="brand-mark">O</div><p className="eyebrow">OPSAction AI</p><h1>{authMode === "signin" ? "Welcome back" : "Create your account"}</h1>
    <p className="muted">Sign in to your organization’s evidence-backed operations workspace.</p>
    {!supabase && <div className="alert">Add NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY to frontend/.env.local to enable sign-in.</div>}
    <Field label="Email"><input type="email" required autoComplete="email" value={authEmail} onChange={(e) => setAuthEmail(e.target.value)} /></Field>
    <Field label="Password"><input type="password" required minLength={8} autoComplete={authMode === "signin" ? "current-password" : "new-password"} value={authPassword} onChange={(e) => setAuthPassword(e.target.value)} /></Field>
    {authMessage && <p className="form-message">{authMessage}</p>}
    <Button type="submit" disabled={!supabase}>{authMode === "signin" ? "Sign in" : "Create account"}</Button>
    <button className="text-button" type="button" onClick={() => { setAuthMode(authMode === "signin" ? "signup" : "signin"); setAuthMessage(""); }}>{authMode === "signin" ? "New to OpsAction? Create an account" : "Already registered? Sign in"}</button>
    <p className="fine-print">Your company data stays separated by organization. Access is checked by the API on every request.</p>
  </form></main>;

  return <main className="app-shell">
    <aside className="sidebar"><a className="brand" href="#overview"><span className="brand-mark">O</span><span>OpsAction <b>AI</b></span></a>
      <p className="nav-label">WORKSPACE</p><nav>{tabs.map((name, i) => <button key={name} className={`nav-item ${tab === name ? "selected" : ""}`} onClick={() => setTab(name)}><span className="nav-icon">{["⌂", "◷", "▤", "▧", "✓", "⌁", "⚙"][i]}</span>{name}{name === "Approvals" && actions.filter((a) => a.status === "pending_approval").length > 0 && <em>{actions.filter((a) => a.status === "pending_approval").length}</em>}</button>)}</nav>
      <div className="sidebar-bottom"><div className="avatar">{session.user.email?.slice(0, 1).toUpperCase()}</div><div className="profile"><strong>{session.user.email}</strong><span>{activeOrg?.role ?? "Member"}</span></div><button aria-label="Sign out" className="signout" onClick={() => supabase?.auth.signOut()}>↗</button></div>
    </aside>
    <section className="main-area"><header className="topbar"><div className="breadcrumb">Workspace <span>/</span> <b>{tab}</b></div><div className="org-select-wrap"><span>Organization</span><select value={orgId} onChange={(e) => setOrgId(e.target.value)} aria-label="Select organization">{orgs.map((org) => <option key={org.id} value={org.id}>{org.name}</option>)}</select></div></header>
      <div className="content"><div className="page-title"><div><p className="eyebrow">BUSINESS OPERATIONS</p><h1>{tab === "Overview" ? "Good work starts with evidence." : tab}</h1><p className="muted">{activeOrg ? `${activeOrg.name} · ${activeOrg.role ?? "member"}` : "Create an organization to get started."}</p></div><Button className="secondary" onClick={() => void refresh()} disabled={busy}>↻ Refresh</Button></div>
      {error && <div className="alert error" role="alert">{error}<button onClick={() => setError("")}>Dismiss</button></div>}{notice && <div className="alert success" role="status">{notice}</div>}
      {!orgId ? <div className="empty-layout"><Card title="Set up your organization"><p className="muted">Create the private workspace where your team’s data and reports will live.</p><form className="inline-form" onSubmit={createOrg}><Field label="Organization name"><input required maxLength={120} value={orgName} onChange={(e) => setOrgName(e.target.value)} placeholder="e.g. Northstar Retail" /></Field><Button disabled={busy}>Create organization</Button></form></Card></div> : <>
        {tab === "Overview" && <>
          <div className="metric-grid">{[["Ready datasets", datasets.filter((d) => d.status === "ready").length], ["Investigations", reports.length], ["Pending approvals", actions.filter((a) => a.status === "pending_approval").length], ["Follow-up tasks", tasks.length]].map(([name, val]) => <div className="metric card" key={name}><span>{name}</span><strong>{val}</strong><small>Current organization</small></div>)}</div>
          <div className="split-grid"><Card title="Revenue snapshot" action={<span className="tag">Latest ready dataset</span>}>{kpis ? <><div className="metric-inline"><strong>{pretty((kpis.overview as Record<string, unknown> | undefined)?.net_revenue)}</strong><span>Net revenue</span></div><MiniTrend rows={(kpis.monthly_trend as Record<string, unknown>[] | undefined) ?? []} /></> : <Empty text={datasets.length ? "No KPI summary is available for this dataset." : "Add a dataset to see your revenue trend."} />}</Card><Card title="Recent investigations" action={<button className="text-button" onClick={() => setTab("Reports")}>View reports →</button>}>{reports.slice(0, 4).length ? reports.slice(0, 4).map((r) => <ReportRow key={r.id} report={r} onOpen={() => setTab("Reports")} />) : <Empty text="Your evidence-backed reports will appear here." />}</Card></div>
          <div className="step-grid">{[["01", "Connect data", "Upload a sales file or create a demo dataset."], ["02", "Investigate", "Ask a question about two periods in your data."], ["03", "Review & act", "Inspect report evidence and route follow-up actions for approval."]].map(([n, title, copy]) => <div className="step card" key={n}><span>{n}</span><h3>{title}</h3><p>{copy}</p></div>)}</div>
        </>}
        {tab === "Data" && <div className="stack"><Card title="Retail datasets" action={<Button className="secondary" disabled={busy || !canManageData} onClick={() => void perform(() => api(`organizations/${orgId}/datasets/demo`, session, { method: "POST" }), "Synthetic demo dataset created.")}>Create synthetic demo</Button>}>
          <form className="upload-form" onSubmit={(e) => void upload(e, "datasets")}><Field label="Dataset name"><input name="name" required maxLength={120} placeholder="October sales" /></Field><Field label="CSV or Excel file"><input name="file" type="file" required accept=".csv,.xlsx,.xls" /></Field><Button disabled={busy || !canManageData}>Upload dataset</Button></form>
          <div className="table-wrap"><table><thead><tr><th>Name</th><th>Source</th><th>Rows</th><th>Status</th><th>Added</th><th /></tr></thead><tbody>{datasets.map((d) => <tr key={d.id}><td className="strong-cell">{d.name}</td><td>{d.source_filename ?? "Synthetic"}</td><td>{d.row_count}</td><td><span className={`tag ${d.status === "ready" ? "green" : "amber"}`}>{d.status}</span></td><td>{new Date(d.created_at).toLocaleDateString()}</td><td>{d.status !== "ready" && <button className="text-button" onClick={() => void perform(() => api(`organizations/${orgId}/datasets/${d.id}/reconcile`, session, { method: "POST" }), "Dataset reconciled.")}>Reconcile</button>}</td></tr>)}</tbody></table>{!datasets.length && <Empty text="Upload a retail file or create a fictional sample dataset." />}</div>
        </Card><Card title="Source documents"><form className="upload-form" onSubmit={(e) => void upload(e, "documents")}><Field label="Document name"><input name="name" required maxLength={120} placeholder="Returns policy" /></Field><Field label="PDF or DOCX file"><input name="file" type="file" required accept=".pdf,.docx" /></Field><Button disabled={busy || !canManageData}>Upload document</Button></form><div className="inline-form search-row"><Field label="Filter documents"><input value={docQuery} onChange={(e) => setDocQuery(e.target.value)} placeholder="Filter names and metadata" /></Field></div><Rows rows={docs.filter((item) => JSON.stringify(item).toLowerCase().includes(docQuery.toLowerCase()))} empty="No matching documents uploaded." /></Card><Card title="PostgreSQL connections"><p className="muted">Connections are saved with encrypted passwords and restricted table allowlists. Hostnames must be permitted by the server configuration.</p><ConnectionForm busy={busy || !canManageIntegrations} onSave={(value) => void perform(() => api(`organizations/${orgId}/connections`, session, { method: "POST", body: JSON.stringify(value) }), "Connection saved.")} />{connections.map((connection, i) => <div className="action-row" key={String(connection.id ?? i)}><div className="row-main"><strong>{String(connection.name ?? connection.host)}</strong><p>{String(connection.database_name)} · Tables: {Array.isArray(connection.allowed_tables) ? connection.allowed_tables.join(", ") : "—"}</p><small>{String(connection.status ?? "unverified")}</small></div><Button className="secondary" disabled={busy || !canManageIntegrations} onClick={() => void perform(() => api(`organizations/${orgId}/connections/${String(connection.id)}/test`, session, { method: "POST" }), "Connection test passed.")}>Test connection</Button></div>)}{!connections.length && <Empty text="No saved connections." />}</Card></div>}
        {tab === "Investigations" && <>
          <div className="split-grid"><Card title="Ask about your data"><p className="muted">Describe the business question in your own words. The AI can choose tenant datasets, relevant analysis tools, time periods, and report visuals.</p><form className="form-stack" onSubmit={submitInvestigation}><Field label="What would you like to understand?"><textarea rows={5} maxLength={2000} required value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="For example: Compare our last two quarters, explain which categories drove the change, and show a chart." /></Field><small>{datasets.filter((d) => d.status === "ready").length} ready dataset(s) available to this organization.</small>{!datasets.some((d) => d.status === "ready") && <small>Upload or create a ready dataset first.</small>}<Button disabled={busy || !canRunInvestigations || !datasets.some((d) => d.status === "ready")}>{busy ? "Investigating with AI…" : "Investigate"}</Button></form></Card><Card title="How the investigation works"><div className="explain-list"><p><b>01</b><span>The model interprets your request and chooses from approved read-only MCP tools.</span></p><p><b>02</b><span>Tools return tenant-scoped calculations or relevant document excerpts.</span></p><p><b>03</b><span>The report adapts its time range, charts, findings, and next checks to your request.</span></p><p><b>04</b><span>Evidence links are checked, and an authorized admin or manager reviews the draft.</span></p></div></Card></div>
        {focusedReport && <Card title="Your investigation report" action={<Button className="secondary" onClick={() => setTab("Reports")}>All reports</Button>}><ReportDetail report={focusedReport} actions={actions} busy={busy} canRequestActions={canRequestActions} onRequestTask={(step, reportId) => void perform(() => api(`organizations/${orgId}/actions`, session, { method: "POST", body: JSON.stringify({ title: step.slice(0, 200), description: `Follow up on this recommendation from the report “${focusedReport.title}”.\n\n${step}`, action_type: "create_follow_up_task", report_id: reportId }) }), "Follow-up task request sent for approval. Review its status under Approvals.")} onDownload={() => void downloadReport(focusedReport.id, focusedReport.title)} onReview={(investigationId, approved) => void perform(() => api(`organizations/${orgId}/investigations/${investigationId}/review`, session, { method: "POST", body: JSON.stringify({ approved }) }), approved ? "Report approved." : "Report rejected.")} /></Card>}
          {!focusedReport && reports.length > 0 && <Card title="Recent investigations" action={<Button className="secondary" onClick={() => setTab("Reports")}>Browse all reports</Button>}><div className="report-list">{reports.slice(0, 3).map((report) => <ReportRow key={report.id} report={report} onOpen={() => setFocusedReportId(report.id)} />)}</div></Card>}
        </>}
        {tab === "Reports" && <Card title="Investigation reports"><div className="report-list">{reports.map((report) => <ReportDetail key={report.id} report={report} actions={actions} busy={busy} canRequestActions={canRequestActions} onRequestTask={(step, reportId) => void perform(() => api(`organizations/${orgId}/actions`, session, { method: "POST", body: JSON.stringify({ title: step.slice(0, 200), description: `Follow up on this recommendation from the report “${report.title}”.\n\n${step}`, action_type: "create_follow_up_task", report_id: reportId }) }), "Follow-up task request sent for approval. Review its status under Approvals.")} onDownload={() => void downloadReport(report.id, report.title)} onReview={(investigationId, approved) => void perform(() => api(`organizations/${orgId}/investigations/${investigationId}/review`, session, { method: "POST", body: JSON.stringify({ approved }) }), approved ? "Report approved." : "Report rejected.")} />)}{reports.length > 0 && <div className="history-list"><h3>Report version history</h3>{reports.map((report) => <ReportHistory key={report.id} reportId={report.id} reportTitle={report.title} session={session} orgId={orgId} />)}</div>}{!reports.length && <Empty text="Run an investigation to generate your first report." />}</div></Card>}
        {tab === "Approvals" && <div className="stack"><Card title="Action requests"><p className="muted">Report recommendations become internal follow-up tasks after an admin or manager approves them.</p>{actions.map((a) => <div className="action-row" key={a.id}><div className="action-icon">✓</div><div className="row-main"><strong>{a.title}</strong><p>{a.description}</p><small>{a.status.replaceAll("_", " ")} · {new Date(a.created_at).toLocaleString()}</small></div>{a.status === "pending_approval" && (activeOrg?.role === "admin" || activeOrg?.role === "manager") && <div className="row-actions"><Button className="secondary" disabled={busy} onClick={() => void perform(() => api(`organizations/${orgId}/actions/${a.id}/decision`, session, { method: "POST", body: JSON.stringify({ approved: false }) }), "Action rejected.")}>Reject</Button><Button disabled={busy} onClick={() => void perform(async () => { await api(`organizations/${orgId}/actions/${a.id}/decision`, session, { method: "POST", body: JSON.stringify({ approved: true }) }); await api(`organizations/${orgId}/actions/${a.id}/execute`, session, { method: "POST" }); }, "Approved action executed as an internal task.")}>Approve & create task</Button></div>}</div>)}{!actions.length && <Empty text="Request a task from any recommendation in a report." />}</Card><Card title="Created tasks"><Rows rows={tasks} empty="Approved tasks will appear here." /></Card></div>}
        {tab === "Monitoring" && <div className="stack"><Card title="Compare revenue outcome"><p className="muted">Save a monthly outcome check. Link a completed action when you want to measure its before and after periods.</p><MonitoringForm datasets={datasets} actions={actions} busy={busy} onSubmit={(value) => void perform(() => api(`organizations/${orgId}/monitoring/revenue`, session, { method: "POST", body: JSON.stringify(value) }), "Monitoring result saved.")} /></Card><Card title="Monitoring history"><Rows rows={monitoring} empty="No outcome checks have been recorded." /></Card></div>}
        {tab === "Settings" && <div className="stack"><Card title="Team members"><p className="muted">Add a member using their Supabase user ID. Share the ID securely with your workspace administrator.</p><form className="inline-form" onSubmit={(e) => { e.preventDefault(); void perform(() => api(`organizations/${orgId}/members`, session, { method: "POST", body: JSON.stringify({ user_id: memberUserId, role: memberRole }) }), "Member added."); }}><Field label="Supabase user ID"><input required value={memberUserId} onChange={(e) => setMemberUserId(e.target.value)} placeholder="UUID" /></Field><Field label="Role"><select value={memberRole} onChange={(e) => setMemberRole(e.target.value)}>{roles.map((r) => <option key={r}>{r}</option>)}</select></Field><Button disabled={busy || activeOrg?.role !== "admin"}>Add member</Button></form>{members.map((member, i) => <div className="action-row" key={String(member.user_id ?? i)}><div className="row-main"><strong>{String(member.user_id)}</strong><small>Joined {String(member.created_at ?? "")}</small></div><select aria-label={`Role for ${String(member.user_id)}`} disabled={busy || activeOrg?.role !== "admin"} value={String(member.role)} onChange={(e) => void perform(() => api(`organizations/${orgId}/members/${String(member.user_id)}`, session, { method: "PATCH", body: JSON.stringify({ role: e.target.value }) }), "Member role updated.")}>{roles.map((r) => <option key={r}>{r}</option>)}</select><Button className="secondary" disabled={busy || activeOrg?.role !== "admin" || String(member.user_id) === session.user.id} onClick={() => void perform(() => api(`organizations/${orgId}/members/${String(member.user_id)}`, session, { method: "DELETE" }), "Member removed.")}>Remove</Button></div>)}{!members.length && <Empty text="Member list unavailable or empty." />}</Card><Card title="Workspace access"><p className="muted">Your current role is <b>{activeOrg?.role ?? "member"}</b>. Every data operation is authorized by the FastAPI service and tenant policies. Only admins can manage membership; administrators and managers can review actions.</p><div className="settings-summary"><span>Signed in as</span><strong>{session.user.email}</strong><span>Organization ID</span><code>{orgId}</code><span>Warehouse boundary</span><strong>Organization-scoped</strong></div></Card><Card title="Recent audit events"><Rows rows={auditEvents.slice(0, 25)} empty="No audit events are available for this organization." /></Card></div>}
      </>}
      <footer className="footer">OpsAction AI <span>·</span> Evidence-backed business operations</footer></div>
    </section>
  </main>;
}

function Empty({ text }: { text: string }) { return <div className="empty-state"><span className="empty-symbol">⌁</span><p>{text}</p></div>; }
function MiniTrend({ rows }: { rows: Record<string, unknown>[] }) {
  if (!rows.length) return <Empty text="No monthly trend returned." />;
  const vals = rows.map((r) => Number(r.revenue ?? 0)); const max = Math.max(...vals, 1);
  return <div className="trend">{rows.slice(-8).map((r) => <div className="trend-column" key={String(r.month)} title={`${r.month}: ${pretty(r.revenue)}`}><div style={{ height: `${Math.max(8, Number(r.revenue) / max * 100)}%` }} /><span>{String(r.month).slice(5)}</span></div>)}</div>;
}
function ReportRow({ report, onOpen }: { report: Report; onOpen: () => void }) { return <button className="report-row" onClick={onOpen}><span className="report-dot">▧</span><span><strong>{report.title}</strong><small>{new Date(report.created_at).toLocaleDateString()}</small></span><span className="tag">{report.status}</span></button>; }
function ReportHistory({ reportId, reportTitle, session, orgId }: { reportId: string; reportTitle: string; session: Session; orgId: string }) {
  const [open, setOpen] = useState(false);
  const [versions, setVersions] = useState<Record<string, unknown>[]>([]);
  const [error, setError] = useState("");
  async function toggle() {
    const show = !open; setOpen(show);
    if (show && !versions.length) {
      try { setVersions(await api<Record<string, unknown>[]>(`organizations/${orgId}/reports/${reportId}/versions`, session)); }
      catch (e) { setError(e instanceof Error ? e.message : "Could not load report history."); }
    }
  }
  return <div className="history-item"><button className="text-button" onClick={() => void toggle()}>{open ? "Hide" : "Show"} history · {reportTitle}</button>{open && (error ? <p className="form-message">{error}</p> : versions.length ? versions.map((version, i) => <p className="muted" key={String(version.id ?? i)}>Version {pretty(version.version_number)} · {pretty(version.status)} · {pretty(version.created_at)}</p>) : <p className="muted">No saved versions returned.</p>)}</div>;
}
function ReportDetail({ report, actions, busy, canRequestActions, onRequestTask, onDownload, onReview }: { report: Report; actions: Action[]; busy: boolean; canRequestActions: boolean; onRequestTask: (step: string, reportId: string) => void; onDownload: () => void; onReview: (investigationId: string, approved: boolean) => void }) {
  const value = report.report as Record<string, unknown>;
  const evidence = Array.isArray(value.evidence) ? value.evidence as Record<string, unknown>[] : [];
  const findings = Array.isArray(value.findings) ? value.findings as Record<string, unknown>[] : [];
  const sections = Array.isArray(value.sections) ? value.sections as Record<string, unknown>[] : [];
  const investigationPlan = Array.isArray(value.investigation_plan) ? value.investigation_plan as string[] : [];
  const nextSteps = Array.isArray(value.next_steps) ? value.next_steps as string[] : [];
  const pendingReview = report.status === "draft" && typeof value.investigation_id === "string";
  const evidenceById = new Map(evidence.map((item) => [String(item.source_id), item]));
  return <article className="report-card">
    <div className="report-card-head"><div><span className={`tag ${report.status === "final" ? "green" : "amber"}`}>{pendingReview ? "Awaiting review" : report.status}</span><h3>{report.title}</h3><p className="muted">{new Date(report.created_at).toLocaleString()} · {pretty(value.report_format)} · AI selected scope</p></div><div className="row-actions"><Button className="secondary" onClick={onDownload}>Export PDF</Button></div></div>
    <div className="report-question"><span className="eyebrow">YOUR QUESTION</span><p>{pretty(value.question)}</p></div>
    <section className="report-summary-block"><span className="eyebrow">EXECUTIVE SUMMARY</span><p className="report-summary">{pretty(value.executive_summary ?? value.summary ?? value.conclusion)}</p></section>
    {sections.length > 0 && <div className="report-dynamic-sections">{sections.map((section, i) => { const kind = String(section.section_type ?? "narrative"); const items = Array.isArray(section.items) ? section.items as string[] : []; const rows = Array.isArray(section.rows) ? section.rows as unknown[][] : []; const columns = Array.isArray(section.columns) ? section.columns as string[] : []; return <section className="report-section report-dynamic-section" key={String(section.section_id ?? i)}><h4>{String(section.heading ?? "Analysis")}</h4>{kind === "bullets" ? <ul>{items.map((item, j) => <li key={j}>{item}</li>)}</ul> : kind === "table" ? <div className="table-wrap"><table><thead><tr>{columns.map((column, j) => <th key={j}>{column}</th>)}</tr></thead><tbody>{rows.map((row, j) => <tr key={j}>{row.map((cell, k) => <td key={k}>{String(cell)}</td>)}</tr>)}</tbody></table></div> : <p>{String(section.content ?? "")}</p>}</section>; })}</div>}
    {Array.isArray(value.chart_series) && (value.chart_series as Record<string, unknown>[]).length > 0 && <section className="report-section"><h4>Visual analysis</h4><div className="report-chart-grid">{(value.chart_series as Record<string, unknown>[]).map((series, i) => <ReportChart key={String(series.series_id ?? i)} series={series} />)}</div></section>}
    {findings.length > 0 && <section className="report-section"><h4>What the data shows</h4><div className="report-findings">{findings.map((finding, i) => { const sourceIds = Array.isArray(finding.evidence_source_ids) ? finding.evidence_source_ids as string[] : []; return <div className="report-finding" key={String(finding.finding_id ?? i)}><span className={`tag finding-${String(finding.label ?? "fact")}`}>{pretty(finding.label)}</span><p>{pretty(finding.statement)}</p>{sourceIds.length > 0 && <small>Evidence: {sourceIds.map((id) => { const source = evidenceById.get(id); return source ? String(source.source_name ?? source.metric ?? id) : id; }).join("; ")}</small>}</div>; })}</div></section>}
    {investigationPlan.length > 0 && <section className="report-next-steps"><h4>How the assistant investigated</h4><ol>{investigationPlan.map((step, i) => <li key={i}>{step}</li>)}</ol></section>}
    {evidence.length > 0 && <section className="report-section"><h4>Evidence sources</h4><div className="report-findings">{evidence.map((item, i) => <details className="report-finding" key={String(item.source_id ?? i)}><summary>{String(item.source_name ?? item.metric ?? "Analysis result")} <small>{String(item.source_id ?? "")}</small></summary><pre>{JSON.stringify(item.details ?? item, null, 2)}</pre></details>)}</div></section>}
    {nextSteps.length > 0 && <section className="report-next-steps"><h4>Recommended next checks</h4><p className="muted">Turn a recommendation into a team task. An admin or manager must approve it before the task is created.</p><ol>{nextSteps.map((step, i) => { const existing = actions.find((action) => action.report_id === report.id && action.title === step.slice(0, 200)); const status = existing?.status; const label = status === "completed" ? "Task created" : status === "pending_approval" ? "Awaiting approval" : status === "approved" ? "Approved · task pending" : status === "rejected" ? "Request again" : "Request task"; return <li className="next-step-item" key={i}><span>{step}</span>{existing && status !== "rejected" ? <span className={`step-status ${status === "completed" ? "done" : ""}`}>{label}</span> : <Button className="secondary step-action" disabled={busy || !canRequestActions} onClick={() => onRequestTask(step, report.id)}>{canRequestActions ? label : "Ask an analyst to request"}</Button>}</li>; })}</ol></section>}
    {Array.isArray(value.limitations) && value.limitations.length > 0 && <div className="caveat"><b>What this report cannot tell you</b><ul>{(value.limitations as unknown[]).map((item, i) => <li key={i}>{pretty(item)}</li>)}</ul></div>}
    {typeof value.methodology === "string" && <details className="methodology-details"><summary>How the numbers were calculated</summary><p>{value.methodology}</p></details>}
    {pendingReview && <div className="report-review-actions"><span>Review the evidence before approving this report.</span><div className="row-actions"><Button className="secondary" disabled={busy} onClick={() => onReview(String(value.investigation_id), false)}>Reject report</Button><Button disabled={busy} onClick={() => onReview(String(value.investigation_id), true)}>Approve report</Button></div></div>}
  </article>;
}
function ReportChart({ series }: { series: Record<string, unknown> }) {
  const points = (Array.isArray(series.points) ? series.points : []) as Record<string, unknown>[];
  const values = points.map((point) => Number(point.y)).filter(Number.isFinite);
  if (!points.length || !values.length) return null;
  const low = Math.min(0, ...values); const high = Math.max(...values, 1); const span = high - low || 1;
  const coords = points.map((point, index) => ({ x: 42 + (points.length === 1 ? 0 : index * 276 / (points.length - 1)), y: 154 - ((Number(point.y) - low) / span) * 126, label: String(point.x ?? ""), value: Number(point.y) }));
  const type = String(series.chart_type ?? "bar");
  return <div className="report-chart"><strong>{String(series.label ?? "Analysis")} <small>{String(series.unit ?? "")}</small></strong>
    {type === "table" ? <table><thead><tr><th>Category</th><th>Value</th></tr></thead><tbody>{coords.map((p, i) => <tr key={i}><td>{p.label}</td><td>{pretty(p.value)}</td></tr>)}</tbody></table> :
      <svg viewBox="0 0 360 205" role="img" aria-label={`${String(series.label)} ${type} chart`}>
        <line x1="34" y1="160" x2="332" y2="160" stroke="currentColor" opacity=".2" />
        {type === "line" ? <><polyline fill="none" stroke="#237a78" strokeWidth="3" points={coords.map((p) => `${p.x},${p.y}`).join(" ")} />{coords.map((p, i) => <circle key={i} cx={p.x} cy={p.y} r="4" fill="#237a78" />)}</> : coords.map((p, i) => <rect key={i} x={p.x - Math.min(18, 100 / coords.length) / 2} y={Math.min(p.y, 160)} width={Math.min(18, 100 / coords.length)} height={Math.max(2, Math.abs(160 - p.y))} rx="3" fill="#237a78" />)}
        {coords.map((p, i) => <g key={`label-${i}`}><text x={p.x} y="180" textAnchor="middle" fontSize="9" fill="currentColor">{p.label.slice(0, 16)}</text><text x={p.x} y={Math.max(12, p.y - 7)} textAnchor="middle" fontSize="9" fill="currentColor">{pretty(p.value)}</text></g>)}
      </svg>}
  </div>;
}
function Rows({ rows, empty }: { rows: Record<string, unknown>[]; empty: string }) {
  if (!rows.length) return <Empty text={empty} />;
  return <div className="object-list">{rows.map((row, i) => <details key={String(row.id ?? i)}><summary>{String(row.name ?? row.title ?? row.filename ?? row.host ?? row.trend ?? row.event_type ?? "Record")}<span>{String(row.status ?? row.role ?? row.created_at ?? "")}</span></summary><pre>{JSON.stringify(row, null, 2)}</pre></details>)}</div>;
}
function ConnectionForm({ busy, onSave }: { busy: boolean; onSave: (value: Record<string, unknown>) => void }) {
  return <form className="form-grid connection-form" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); onSave({ name: f.get("name"), host: f.get("host"), port: Number(f.get("port")), database_name: f.get("database_name"), username: f.get("username"), password: f.get("password"), sslmode: f.get("sslmode"), allowed_tables: String(f.get("allowed_tables")).split(",").map((x) => x.trim()).filter(Boolean) }); e.currentTarget.reset(); }}><Field label="Connection name"><input name="name" required /></Field><Field label="Host"><input name="host" required /></Field><Field label="Port"><input name="port" type="number" defaultValue="5432" required /></Field><Field label="Database"><input name="database_name" required /></Field><Field label="Username"><input name="username" required /></Field><Field label="Password"><input name="password" type="password" required autoComplete="new-password" /></Field><Field label="SSL mode"><select name="sslmode"><option>verify-full</option><option>verify-ca</option><option>require</option></select></Field><Field label="Allowed tables (comma separated)"><input name="allowed_tables" required placeholder="orders, order_items" /></Field><Button disabled={busy}>Save connection</Button></form>;
}
function MonitoringForm({ datasets, actions, busy, onSubmit }: { datasets: Dataset[]; actions: Action[]; busy: boolean; onSubmit: (value: Record<string, unknown>) => void }) {
  return <form className="form-grid" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); const actionId = f.get("action_id"); onSubmit({ dataset_id: f.get("dataset_id"), baseline_month: f.get("baseline_month"), comparison_month: f.get("comparison_month"), ...(actionId ? { action_id: actionId } : {}) }); }}><Field label="Dataset"><select name="dataset_id" required defaultValue="">{datasets.filter((d) => d.status === "ready").map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field><Field label="Completed action (optional)"><select name="action_id" defaultValue=""><option value="">No linked action</option>{actions.filter((a) => a.status === "completed").map((a) => <option key={a.id} value={a.id}>{a.title}</option>)}</select></Field><Field label="Baseline month"><input name="baseline_month" type="month" defaultValue="2025-09" required /></Field><Field label="Comparison month"><input name="comparison_month" type="month" defaultValue="2025-10" required /></Field><Button disabled={busy || !datasets.some((d) => d.status === "ready")}>Record comparison</Button></form>;
}
