export async function GET() {
  const base = process.env.API_INTERNAL_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";
  try {
    const response = await fetch(`${base}/api/v1/health`, { cache: "no-store", signal: AbortSignal.timeout(3000) });
    return Response.json({ status: response.ok ? "healthy" : "degraded", api: response.ok ? "reachable" : "unavailable" }, { status: response.ok ? 200 : 503 });
  } catch {
    return Response.json({ status: "degraded", api: "unavailable" }, { status: 503 });
  }
}
