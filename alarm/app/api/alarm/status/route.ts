import { NextResponse } from "next/server";
import { authorizeRequest, daemonRequest } from "../../../../lib/daemon";

export const dynamic = "force-dynamic";

export async function GET() {
  if (!(await authorizeRequest())) return new NextResponse("Forbidden", { status: 403 });
  try {
    const response = await daemonRequest("/status");
    return new NextResponse(await response.text(), {
      status: response.status,
      headers: { "content-type": "application/json", "cache-control": "no-store" },
    });
  } catch (error) {
    return NextResponse.json({ error: error instanceof Error ? error.message : "Monitor unavailable" }, { status: 503 });
  }
}
