import type { IncomingHttpHeaders } from "http";
import http from "http";

const daemonUrl = process.env.ALARM_DAEMON_URL ?? "http://127.0.0.1:8788";
const token = process.env.ALARM_CONTROL_TOKEN ?? "";

export function authorizeRequest(requestHeaders: IncomingHttpHeaders) {
  const allowed = process.env.ALLOWED_TAILSCALE_USER?.trim().toLowerCase();
  if (!allowed) return true;
  const supplied = requestHeaders["tailscale-user-login"];
  const login = Array.isArray(supplied) ? supplied[0] : supplied;
  return login?.trim().toLowerCase() === allowed;
}

export function daemonRequest(path: string, options?: { method?: "GET" | "POST"; body?: string }) {
  if (!token) throw new Error("Dashboard control token is not configured");
  const target = new URL(path, daemonUrl);
  return new Promise<{ status: number; body: string }>((resolve, reject) => {
    const request = http.request(target, {
      method: options?.method ?? "GET",
      headers: {
        authorization: `Bearer ${token}`,
        ...(options?.body ? { "content-type": "application/json", "content-length": Buffer.byteLength(options.body) } : {}),
      },
    }, (response) => {
      const chunks: Buffer[] = [];
      response.on("data", (chunk) => chunks.push(Buffer.from(chunk)));
      response.on("end", () => resolve({
        status: response.statusCode ?? 502,
        body: Buffer.concat(chunks).toString("utf8"),
      }));
    });
    request.setTimeout(5000, () => request.destroy(new Error("Alarm monitor timed out")));
    request.on("error", reject);
    if (options?.body) request.write(options.body);
    request.end();
  });
}
