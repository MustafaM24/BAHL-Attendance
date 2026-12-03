"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type EventRecord = {
  id: number;
  timestamp: string;
  event_type: string;
  details: string;
};

type AlarmStatus = {
  armed: boolean;
  carrier: boolean;
  interface: string;
  phase: "connected" | "waiting" | "warning" | "alarming" | "silenced" | "disarmed";
  countdown: number;
  incident_started_at: string | null;
  last_changed_at: string;
  message: string;
  events: EventRecord[];
};

const phaseLabels: Record<AlarmStatus["phase"], string> = {
  connected: "LAN connected",
  waiting: "Waiting for first LAN connection",
  warning: "Disconnect warning",
  alarming: "Alarm sounding",
  silenced: "Incident silenced",
  disarmed: "Alarm disarmed",
};

export default function Dashboard() {
  const [status, setStatus] = useState<AlarmStatus | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const previousPhase = useRef<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const response = await fetch("/api/alarm/status", { cache: "no-store" });
      if (!response.ok) throw new Error(await response.text());
      const nextStatus = (await response.json()) as AlarmStatus;
      setStatus(nextStatus);
      setError("");

      if (
        previousPhase.current &&
        previousPhase.current !== nextStatus.phase &&
        (nextStatus.phase === "warning" || nextStatus.phase === "alarming") &&
        typeof Notification !== "undefined" &&
        Notification.permission === "granted"
      ) {
        new Notification("LAN Guard", { body: nextStatus.message });
      }
      previousPhase.current = nextStatus.phase;
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Dashboard unavailable");
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 1000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  async function control(action: "arm" | "disarm" | "silence" | "trigger") {
    if (action === "trigger" && !window.confirm("Start the 15-second alarm test now?")) return;
    setBusy(action);
    try {
      const response = await fetch("/api/alarm/control", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ action }),
      });
      if (!response.ok) throw new Error(await response.text());
      await refresh();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Control failed");
    } finally {
      setBusy("");
    }
  }

  async function enableNotifications() {
    if (typeof Notification === "undefined") {
      setError("This browser does not support notifications.");
      return;
    }
    const result = await Notification.requestPermission();
    if (result !== "granted") setError("Phone notifications were not allowed.");
  }

  const phase = status?.phase ?? "waiting";
  const incident = phase === "warning" || phase === "alarming" || phase === "silenced";

  return (
    <main className={`shell phase-${phase}`}>
      <header className="topbar">
        <div>
          <p className="eyebrow">PRIVATE TAILNET CONTROL</p>
          <h1>LAN Guard</h1>
        </div>
        <div className={`connection-pill ${status?.carrier ? "online" : "offline"}`}>
          <span aria-hidden="true" />
          {status?.carrier ? "Ethernet online" : "Ethernet offline"}
        </div>
      </header>

      {error && <div className="error-banner">{error}</div>}

      <section className="hero-card">
        <div>
          <p className="section-label">CURRENT STATE</p>
          <h2>{status ? phaseLabels[status.phase] : "Connecting to monitor…"}</h2>
          <p className="status-message">{status?.message ?? "Loading live status from the laptop."}</p>
        </div>
        <div className="hero-metric">
          {phase === "warning" ? (
            <>
              <strong>{status?.countdown ?? 15}</strong>
              <span>seconds to alarm</span>
            </>
          ) : (
            <>
              <strong>{status?.armed ? "ARMED" : "SAFE"}</strong>
              <span>{status?.interface ?? "enp4s0"}</span>
            </>
          )}
        </div>
      </section>

      <section className="control-grid" aria-label="Alarm controls">
        <button className="control primary" disabled={!!busy || status?.armed} onClick={() => void control("arm")}>
          <span>Arm monitoring</span>
          <small>Watch Ethernet and start warning on disconnect</small>
        </button>
        <button className="control" disabled={!!busy || !status?.armed} onClick={() => void control("disarm")}>
          <span>Disarm system</span>
          <small>Stop monitoring, sound, and sleep inhibition</small>
        </button>
        <button className="control warning" disabled={!!busy || !incident} onClick={() => void control("silence")}>
          <span>Silence incident</span>
          <small>Stop sound but retain the incident record</small>
        </button>
        <button className="control danger" disabled={!!busy} onClick={() => void control("trigger")}>
          <span>Test alarm</span>
          <small>Run the warning countdown and alarm manually</small>
        </button>
        <button className="control" onClick={() => void enableNotifications()}>
          <span>Enable phone alerts</span>
          <small>Alerts work while this dashboard remains open</small>
        </button>
      </section>

      <section className="detail-grid">
        <article className="panel">
          <p className="section-label">INCIDENT DETAILS</p>
          <dl>
            <div><dt>Interface</dt><dd>{status?.interface ?? "—"}</dd></div>
            <div><dt>Monitoring</dt><dd>{status?.armed ? "Armed" : "Disarmed"}</dd></div>
            <div><dt>Incident began</dt><dd>{formatDate(status?.incident_started_at)}</dd></div>
            <div><dt>Last state change</dt><dd>{formatDate(status?.last_changed_at)}</dd></div>
          </dl>
        </article>
        <article className="panel privacy-panel">
          <p className="section-label">PRIVACY SAFEGUARD</p>
          <h3>Camera capture is disabled</h3>
          <p>This system records network events only. It does not take photographs or suppress hardware indicators.</p>
        </article>
      </section>

      <section className="events-panel">
        <div className="events-heading">
          <div>
            <p className="section-label">AUDIT LOG</p>
            <h3>Recent activity</h3>
          </div>
          <button className="refresh" onClick={() => void refresh()}>Refresh</button>
        </div>
        <div className="event-list">
          {status?.events?.length ? status.events.map((event) => (
            <div className="event-row" key={event.id}>
              <time>{formatDate(event.timestamp)}</time>
              <strong>{event.event_type.replaceAll("_", " ")}</strong>
              <span>{event.details}</span>
            </div>
          )) : <p className="empty">No events recorded yet.</p>}
        </div>
      </section>
    </main>
  );
}

function formatDate(value?: string | null) {
  if (!value) return "—";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(new Date(value));
}
