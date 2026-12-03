"use strict";

const labels = {
  connected: "LAN connected",
  waiting: "Waiting for first LAN connection",
  warning: "Disconnect warning",
  alarming: "Alarm sounding",
  silenced: "Incident silenced",
  disarmed: "Alarm disarmed",
};

let currentStatus = null;
let previousPhase = null;
let busy = false;

const byId = (id) => document.getElementById(id);

async function refresh() {
  try {
    const response = await fetch("/api/status", { cache: "no-store" });
    if (!response.ok) throw new Error(await response.text());
    const status = await response.json();
    render(status);
    clearError();
    if (previousPhase && previousPhase !== status.phase && ["warning", "alarming"].includes(status.phase) && "Notification" in window && Notification.permission === "granted") {
      new Notification("LAN Guard", { body: status.message });
    }
    previousPhase = status.phase;
  } catch (error) {
    showError(error instanceof Error ? error.message : "Dashboard unavailable");
  }
}

function render(status) {
  currentStatus = status;
  byId("shell").className = `shell phase-${status.phase}`;
  byId("connection-pill").className = `connection-pill ${status.carrier ? "online" : "offline"}`;
  byId("connection-text").textContent = status.carrier ? "Ethernet online" : "Ethernet offline";
  byId("phase-label").textContent = labels[status.phase] || status.phase;
  byId("status-message").textContent = status.message;
  byId("metric-value").textContent = status.phase === "warning" ? status.countdown : (status.armed ? "ARMED" : "SAFE");
  byId("metric-label").textContent = status.phase === "warning" ? "seconds to alarm" : status.interface;
  byId("detail-interface").textContent = status.interface;
  byId("detail-monitoring").textContent = status.armed ? "Armed" : "Disarmed";
  byId("detail-incident").textContent = formatDate(status.incident_started_at);
  byId("detail-changed").textContent = formatDate(status.last_changed_at);

  const incident = ["warning", "alarming", "silenced"].includes(status.phase);
  byId("arm").disabled = busy || status.armed;
  byId("disarm").disabled = busy || !status.armed;
  byId("silence").disabled = busy || !incident;
  byId("trigger").disabled = busy;
  renderEvents(status.events || []);
}

function renderEvents(events) {
  const list = byId("event-list");
  list.replaceChildren();
  if (!events.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "No events recorded yet.";
    list.appendChild(empty);
    return;
  }
  for (const event of events) {
    const row = document.createElement("div");
    row.className = "event-row";
    const date = document.createElement("time");
    date.textContent = formatDate(event.timestamp);
    const type = document.createElement("strong");
    type.textContent = String(event.event_type).split("_").join(" ");
    const details = document.createElement("span");
    details.textContent = event.details;
    row.append(date, type, details);
    list.appendChild(row);
  }
}

async function control(action) {
  if (action === "trigger" && !window.confirm("Start the 15-second alarm test now?")) return;
  busy = true;
  if (currentStatus) render(currentStatus);
  try {
    const response = await fetch("/api/control", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action }),
    });
    if (!response.ok) throw new Error(await response.text());
    render(await response.json());
    clearError();
  } catch (error) {
    showError(error instanceof Error ? error.message : "Control failed");
  } finally {
    busy = false;
    if (currentStatus) render(currentStatus);
  }
}

async function enableNotifications() {
  if (!("Notification" in window)) return showError("This browser does not support notifications.");
  const result = await Notification.requestPermission();
  if (result !== "granted") showError("Phone notifications were not allowed.");
}

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "medium" }).format(date);
}

function showError(message) {
  const banner = byId("error-banner");
  banner.textContent = message;
  banner.classList.remove("hidden");
}

function clearError() {
  byId("error-banner").classList.add("hidden");
}

for (const action of ["arm", "disarm", "silence", "trigger"]) byId(action).addEventListener("click", () => control(action));
byId("refresh").addEventListener("click", refresh);
byId("notifications").addEventListener("click", enableNotifications);
refresh();
window.setInterval(refresh, 1000);
