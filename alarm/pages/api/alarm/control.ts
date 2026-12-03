import type { NextApiRequest, NextApiResponse } from "next";
import { authorizeRequest, daemonRequest } from "../../../lib/daemon";

const allowedActions = new Set(["arm", "disarm", "silence", "trigger"]);

export default async function handler(request: NextApiRequest, response: NextApiResponse) {
  response.setHeader("cache-control", "no-store");
  if (request.method !== "POST") return response.status(405).json({ error: "Method not allowed" });
  if (!authorizeRequest(request.headers)) return response.status(403).json({ error: "Forbidden" });
  const action = typeof request.body?.action === "string" ? request.body.action : "";
  if (!allowedActions.has(action)) return response.status(400).json({ error: "Invalid action" });
  try {
    const daemonResponse = await daemonRequest("/control", {
      method: "POST",
      body: JSON.stringify({ action }),
    });
    response.status(daemonResponse.status).setHeader("content-type", "application/json").send(daemonResponse.body);
  } catch (error) {
    response.status(503).json({ error: error instanceof Error ? error.message : "Control unavailable" });
  }
}
