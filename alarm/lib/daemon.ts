import { headers } from "next/headers";

const daemonUrl = process.env.ALARM_DAEMON_URL ?? "http://127.0.0.1:8788";
const token = process.env.ALARM_CONTROL_TOKEN ?? "";

export async function authorizeRequest() {
  const allowed = process.env.ALLOWED_TAILSCALE_USER?.trim().toLowerCase();
  if (!allowed) return true;
  const requestHeaders = await headers();
  return requestHeaders.get("tailscale-user-login")?.trim().toLowerCase() === allowed;
}

export async function daemonRequest(path: string, init?: RequestInit) {
  if (!token) throw new Error("Dashboard control token is not configured");
  return fetch(`${daemonUrl}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      authorization: `Bearer ${token}`,
      ...(init?.headers ?? {}),
    },
  });
}
