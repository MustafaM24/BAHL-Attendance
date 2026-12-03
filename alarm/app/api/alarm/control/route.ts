import { NextRequest, NextResponse } from "next/server";
import { authorizeRequest, daemonRequest } from "../../../../lib/daemon";

const allowedActions = new Set(["arm", "disarm", "silence", "trigger"]);

export async function POST(request: NextRequest) {
  if (!(await authorizeRequest())) return new NextResponse("Forbidden", { status: 403 });
  const body = await request.json().catch(() => null) as { action?: string } | null;
  if (!body?.action || !allowedActions.has(body.action)) {
    return NextResponse.json({ error: "Invalid action" }, { status: 400 });
  }
  try {
    const response = await daemonRequest("/control", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ action: body.action }),
    });
    return new NextResponse(await response.text(), {
      status: response.status,
      headers: { "content-type": "application/json", "cache-control": "no-store" },
    });
  } catch (error) {
    return NextResponse.json({ error: error instanceof Error ? error.message : "Control unavailable" }, { status: 503 });
  }
}
