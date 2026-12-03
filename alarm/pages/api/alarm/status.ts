import type { NextApiRequest, NextApiResponse } from "next";
import { authorizeRequest, daemonRequest } from "../../../lib/daemon";

export default async function handler(request: NextApiRequest, response: NextApiResponse) {
  response.setHeader("cache-control", "no-store");
  if (request.method !== "GET") return response.status(405).json({ error: "Method not allowed" });
  if (!authorizeRequest(request.headers)) return response.status(403).json({ error: "Forbidden" });
  try {
    const daemonResponse = await daemonRequest("/status");
    response.status(daemonResponse.status).setHeader("content-type", "application/json").send(daemonResponse.body);
  } catch (error) {
    response.status(503).json({ error: error instanceof Error ? error.message : "Monitor unavailable" });
  }
}
