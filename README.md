<div align="center">

# OpsAction AI

### Ask a business question. Get an evidence-linked investigation.

**A multi-tenant retail operations assistant where an LLM chooses approved MCP tools, analyzes tenant data, and prepares a report for human review.**

<br />

![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Web-Next.js%2016-111111?logo=next.js&logoColor=white)
![Supabase](https://img.shields.io/badge/Auth%20and%20data-Supabase-3FCF8E?logo=supabase&logoColor=white)
![MCP](https://img.shields.io/badge/Tool%20protocol-MCP-7057D9)
![Backend tests](https://img.shields.io/badge/Backend%20tests-84%20passed-2F855A)
![Demo](https://img.shields.io/badge/Recorded%20demo-Available-2F855A)

<br />

**Project owner:** Krupal Upadhyay &nbsp; | &nbsp; **Temporary demo:** recorded on AWS Lightsail, Mumbai; instance shut down after recording

</div>

---

## Watch the walkthrough

<div align="center">
  <a href="https://mega.nz/file/y0xi2agY#X0TTrtTwBfCuPgoBVqL627C9CaSnsgSDMx3qxg_2a4Y">
    <img src="docs/assets/demo-video-preview.png" alt="Play the recorded OpsAction AI product walkthrough" width="86%">
  </a>
  <br />
  <strong><a href="docs/assets/opsaction-demo.mp4">Play the recorded walkthrough (MP4)</a></strong>
</div>

## Product screenshots

<table>
  <tr>
    <td align="center" width="33%"><b>01 / Workspace</b></td>
    <td align="center" width="33%"><b>02 / Investigation report</b></td>
    <td align="center" width="33%"><b>03 / Evidence and next steps</b></td>
  </tr>
  <tr>
    <td><img src="docs/assets/workspace-preview.png" alt="OpsAction AI workspace overview" width="100%"></td>
    <td><img src="docs/assets/report-preview.png" alt="Revenue investigation report with an executive summary and chart" width="100%"></td>
    <td><img src="docs/assets/approval-preview.png" alt="Report evidence sources and approval-gated follow-up task request" width="100%"></td>
  </tr>
</table>

<sub>The recorded report calls out that July is missing from that tenant's retained data instead of inventing a comparison.</sub>

---

## The idea

An operations analyst should be able to ask a business question without first choosing fixed months, a dataset, or a report template. OpsAction AI lets the model decide which authorized data tools to call, while deterministic code enforces tenant access and checks that report citations and chart values match the returned evidence.

For example:

> Compare revenue over the latest complete months, explain the largest change, and check whether the returns policy offers context.

The assistant can select analytics and document search, form a report around the question, and show its sources and limitations. A manager or administrator reviews the report and separately approves any internal follow-up task.

## How it works

```mermaid
flowchart LR
    A[Plain-language question] --> B[Next.js workspace]
    B --> C[FastAPI tenant and role checks]
    C --> D[LangGraph investigation agent]
    D --> E[Gemini selects approved tools]
    E <--> F[Analytics MCP]
    E <--> G[Documents MCP]
    F --> H[(Tenant DuckDB data)]
    G --> I[(Tenant documents)]
    H --> J[Evidence-linked report]
    I --> J
    J --> K[Validate citations and chart values]
    K --> L[Human report review]
    L -->|Approved| M[Final report]
    L -->|Task requested| N[Manager/admin approval]
    N --> O[Internal follow-up task]
```

### Investigation flow

1. The user asks a question in the workspace.
2. FastAPI checks the signed-in user's organization role and ready dataset access.
3. The agent discovers the available Analytics and Documents MCP tools. Gemini chooses whether and how to call them.
4. The backend records tool outputs as evidence, validates factual citations and chart points, and saves a report draft.
5. An authorized reviewer approves or rejects the report. Follow-up tasks have a separate approval and execution path.

The signed-in Supabase token is passed server-side to MCP for authorization; it is not included in the model prompt or saved in graph checkpoints. Tool calls in the investigation path are read-only. The internal follow-up workflow creates an OpsAction task; it does not change an external ERP, inventory, or pricing system.

## Selected capabilities

| Capability | Implementation |
|:---|:---|
| Model-directed investigation | Gemini tool calling orchestrated by LangGraph; the model selects the analysis path and report structure. |
| MCP tool layer | Separate Analytics and Documents MCP servers with per-request discovery and tenant authorization. |
| Tenant isolation | Supabase Auth, PostgreSQL row-level security, organization-role checks, and server-enforced dataset allow-lists. |
| Retail analytics | Validated CSV/XLSX ingestion and deterministic DuckDB calculations over tenant-owned data. |
| Document context | Bounded lexical search over extracted PDF/DOCX text. |
| Report quality checks | Pydantic report contract; unique evidence IDs; factual citations must resolve; plotted values must match cited tool results. |
| Human review and actions | Report review checkpoints, approval-gated internal follow-up tasks, idempotent execution, and audit records. |
| Export and monitoring | ReportLab PDF export and on-demand revenue outcome checks. |

## Technology

| Layer | Stack |
|:---|:---|
| Web | Next.js App Router, React, TypeScript |
| API | FastAPI, Python 3.11, Pydantic |
| Agent | Gemini API, LangChain tool calling, LangGraph with SQLite checkpoints |
| Tool protocol | Python MCP SDK; Analytics and Documents servers |
| Tenant identity and metadata | Supabase Auth, PostgreSQL, row-level security |
| Analytics | DuckDB, CSV/XLSX validation and mapping |
| Reports | Pydantic evidence contract, in-page charts, ReportLab PDF |
| Temporary deployment | Docker Compose, Caddy HTTPS, AWS Lightsail in Mumbai |

## Demo data and measured analytics

The demo setup used a public historic [UCI Online Retail dataset](https://archive.ics.uci.edu/dataset/352/online%2Bretail) in one tenant and a separate fictional synthetic retail tenant. The public sample is historical and is not presented as current market or company data.

| Dataset | Rows | Median KPI query | p95 KPI query |
|:---|---:|---:|---:|
| Synthetic retail sample | 555 line items | 121.59 ms | 151.87 ms |
| UCI Online Retail sample | about 108,719 line items | 165.16 ms | 220.23 ms |

These numbers are from 30 measured warm repetitions of the local DuckDB KPI function after an initial warmup call. They exclude HTTP, Supabase, browser, MCP startup, Gemini, concurrency, and cloud latency; they are not end-to-end service metrics.

## Quality and deployment status

- **Backend suite:** 84 passed; 15 Supabase integration tests skipped because they require a separate disposable test project.
- **Recorded demo:** the media above shows a real user walkthrough. It was captured before the latest no-findings fallback and does not show that specific edge case.
- **Latest code:** when the model returns no findings, the agent creates an explicit `data_gap` finding. The backend regression and full suite pass.
- **Cloud cost control:** the temporary Lightsail instance was deleted after recording. No public live demo is running.
- **Next validation:** repeat the original no-findings question locally with the live model before creating another deployment.

The model provider processes the user's question and relevant retrieved evidence. Only use information your organization is permitted to send to the configured provider, and review the provider's current data handling and pricing terms before enabling it.

## Run locally

1. Copy `backend/.env.example` to `backend/.env` and set Supabase and Gemini values there.
2. Copy `frontend/.env.example` to `frontend/.env.local` and set the browser-safe Supabase URL and publishable key. Never put a Supabase secret or Gemini key in a `NEXT_PUBLIC_*` variable.
3. Apply the SQL migrations in `supabase/migrations/` to your Supabase project.

## Known limitations

- Document retrieval is lexical search over extracted text, not embedding/vector search, OCR, or a full document parsing service.
- The agent currently receives Analytics and Documents MCP tools; separate database and communication tools are not exposed in this investigation loop.
- The report stores one primary dataset ID even though the agent can use more than one authorized dataset.
- Citation checks validate evidence links and chart values, not every sentence or causal explanation.
- Monitoring is on demand, not a scheduled alert service.
- The temporary demo is a portfolio deployment, not a hardened production service.

## Repository map

```text
backend/app/agent/       Model-directed tool selection, workflow, report checks
backend/app/mcp/         Tenant-authorized Analytics and Documents MCP servers
backend/app/analytics/   Retail metrics and DuckDB queries
backend/app/data/        Ingestion, validation, mapping, and tenant storage
backend/app/reports/     Report contract, evidence validation, PDF export
backend/tests/           Backend unit and API tests
frontend/src/app/        Workspace, investigations, reports, approvals, charts
frontend/e2e/            Browser workflow tests
supabase/migrations/     Schema, tenant roles, RLS, actions, audit records
docs/assets/             Recorded screenshots, video preview, and walkthrough
krupal.md                Beginner guide, architecture, limits, and test plan
```

<div align="center">

<sub>Built by Krupal Upadhyay | LLM-led investigation with tenant-scoped tools, traceable evidence, and human review</sub>

</div>
