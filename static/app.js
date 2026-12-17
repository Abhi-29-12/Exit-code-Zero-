const ALERT_COLORS = {
  "SILENT": "#6b21a8",
  "STALLED": "#c2410c",
  "WILL BE LATE": "#b91c1c",
  "ON TIME": "#15803d",
  "DELIVERED": "#1d4ed8",
};

// Fixed schematic coordinates for the 3 Bengaluru corridors
const ROUTE_COORDS = {
  "TRK-01": { x1: 70, y1: 85, x2: 560, y2: 295, labelOffsetY: -12 },
  "TRK-02": { x1: 110, y1: 180, x2: 580, y2: 165, labelOffsetY: -12 },
  "TRK-03": { x1: 75, y1: 295, x2: 515, y2: 75, labelOffsetY: 16 },
};

function alertClass(alert) {
  return alert.replace(/\s+/g, "_");
}

function lerp(a, b, pct) {
  const t = Math.max(0, Math.min(1, pct / 100));
  return a + (b - a) * t;
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function svgEl(tag, attrs = {}) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) {
    el.setAttribute(k, String(v));
  }
  return el;
}

let latestTrucks = [];
let lastSnapshotAt = performance.now();
let rafRunning = false;

function buildTruckGroup(truck, tx, ty, displayProgress) {
  const color = ALERT_COLORS[truck.alert] || "#334155";
  const g = svgEl("g", {
    transform: `translate(${tx}, ${ty})`,
    "data-truck-id": truck.id,
  });

  if (truck.alert === "SILENT" || truck.alert === "STALLED") {
    g.appendChild(
      svgEl("circle", {
        cx: 0,
        cy: 0,
        r: 18,
        fill: "none",
        stroke: color,
        "stroke-width": 2.5,
        class: "truck-pulse",
      })
    );
  }

  g.appendChild(
    svgEl("rect", {
      x: -14,
      y: -10,
      width: 28,
      height: 20,
      rx: 5,
      fill: color,
      stroke: "#ffffff",
      "stroke-width": 2,
    })
  );
  const tLabel = svgEl("text", {
    x: 0,
    y: -14,
    "text-anchor": "middle",
    class: "truck-label",
  });
  tLabel.textContent = `${truck.id} (${displayProgress.toFixed(1)}%)`;
  g.appendChild(tLabel);
  return g;
}

function animateTrucks() {
  const trucksG = document.getElementById("map-trucks");
  if (!trucksG) {
    rafRunning = false;
    return;
  }
  const dt = Math.min(1.2, (performance.now() - lastSnapshotAt) / 1000);
  for (const truck of latestTrucks) {
    const c = ROUTE_COORDS[truck.id];
    const g = trucksG.querySelector(`g[data-truck-id="${truck.id}"]`);
    if (!c || !g) continue;
    const moving = truck.alert === "ON TIME" || truck.alert === "WILL BE LATE";
    const speed = moving ? Number(truck.speed_pct_per_sec || 0) : 0;
    const est = Math.min(100, Number(truck.progress) + speed * dt);
    const tx = lerp(c.x1, c.x2, est);
    const ty = lerp(c.y1, c.y2, est);
    g.setAttribute("transform", `translate(${tx}, ${ty})`);
    const label = g.querySelector("text.truck-label");
    if (label) label.textContent = `${truck.id} (${est.toFixed(1)}%)`;
  }
  requestAnimationFrame(animateTrucks);
}

let routesInitialized = false;

function renderMap(trucks) {
  const routesG = document.getElementById("map-routes");
  const dropsG = document.getElementById("map-drops");
  const trucksG = document.getElementById("map-trucks");

  if (!routesInitialized && trucks.length) {
    routesG.innerHTML = "";
    for (const truck of trucks) {
      const c = ROUTE_COORDS[truck.id];
      if (!c) continue;

      routesG.appendChild(
        svgEl("line", {
          x1: c.x1,
          y1: c.y1,
          x2: c.x2,
          y2: c.y2,
          stroke: "#3b5266",
          "stroke-width": 5,
          "stroke-linecap": "round",
        })
      );

      const originText = svgEl("text", {
        x: c.x1,
        y: c.y1 + c.labelOffsetY,
        class: "route-label",
        "text-anchor": "start",
      });
      originText.textContent = truck.origin;
      routesG.appendChild(originText);

      const destText = svgEl("text", {
        x: c.x2,
        y: c.y2 + c.labelOffsetY,
        class: "route-label",
        "text-anchor": "end",
      });
      destText.textContent = truck.destination;
      routesG.appendChild(destText);
    }
    routesInitialized = true;
  }

  dropsG.innerHTML = "";
  for (const truck of trucks) {
    const c = ROUTE_COORDS[truck.id];
    if (!c) continue;

    // Drop point markers for orders on this truck
    for (const dp of truck.drop_points) {
      const dx = lerp(c.x1, c.x2, dp.drop_point);
      const dy = lerp(c.y1, c.y2, dp.drop_point);
      dropsG.appendChild(
        svgEl("circle", {
          cx: dx,
          cy: dy,
          r: 5,
          fill: ALERT_COLORS[dp.alert] || "#64748b",
          stroke: "#ffffff",
          "stroke-width": 1.5,
        })
      );
    }

    // Update existing truck marker in place when alert hasn't changed (keeps pulse smooth)
    const tx = lerp(c.x1, c.x2, truck.progress);
    const ty = lerp(c.y1, c.y2, truck.progress);
    const existing = trucksG.querySelector(`g[data-truck-id="${truck.id}"]`);
    if (existing && existing.getAttribute("data-alert") === truck.alert) {
      existing.setAttribute("transform", `translate(${tx}, ${ty})`);
      const label = existing.querySelector("text.truck-label");
      if (label) label.textContent = `${truck.id} (${Number(truck.progress).toFixed(1)}%)`;
    } else {
      const next = buildTruckGroup(truck, tx, ty, Number(truck.progress));
      next.setAttribute("data-alert", truck.alert);
      if (existing) {
        trucksG.replaceChild(next, existing);
      } else {
        trucksG.appendChild(next);
      }
    }
  }

  latestTrucks = trucks;
  lastSnapshotAt = performance.now();
  if (!rafRunning) {
    rafRunning = true;
    requestAnimationFrame(animateTrucks);
  }
}

let searchQuery = "";
let lastOrders = [];

function renderOrders(allOrders) {
  lastOrders = allOrders;
  const orders = allOrders.filter(function (o) {
    const text = (o.id + " " + o.truck_id + " " + o.destination + " " + o.alert).toLowerCase();
    return text.includes(searchQuery);
  });
  const tbody = document.getElementById("orders-body");
  if (!orders.length) {
    tbody.innerHTML = '<tr><td colspan="7" class="empty">No orders found.</td></tr>';
    return;
  }

  tbody.innerHTML = orders
    .map((o) => {
      const cls = alertClass(o.alert);
      const rowCls = o.is_problem ? "problem-row" : "";
      const deadlineText =
        o.alert === "DELIVERED"
          ? "Complete"
          : o.deadline_in_sec >= 0
          ? `in ${o.deadline_in_sec.toFixed(0)}s`
          : `${Math.abs(o.deadline_in_sec).toFixed(0)}s ago`;
      const podText = o.pod
        ? `<span class="subtext">Signed POD: ${escapeHtml(o.pod.recipient)}</span>`
        : "";
      const canConfirm = !o.pod && o.truck_progress >= o.drop_point;
      const confirmButton = canConfirm
        ? `<button class="pod-btn" type="button" data-order-id="${escapeHtml(o.id)}" data-truck-id="${escapeHtml(o.truck_id)}" data-progress="${o.truck_progress}">Confirm delivery</button>`
        : "";

      const riskText = `Risk ${o.delay_risk_pct ?? 0}%${o.anomaly ? " • " + o.anomaly : ""}`;

      return `
        <tr class="${rowCls}">
          <td><strong>${escapeHtml(o.id)}</strong></td>
          <td>${escapeHtml(o.truck_id)}<span class="subtext">${escapeHtml(o.truck_name)}</span></td>
          <td>${escapeHtml(o.destination)}</td>
          <td>${o.reams}</td>
          <td>
            <span>${o.truck_progress}% / drop ${o.drop_point}%</span>
            <div class="progress-track">
              <div class="progress-fill" style="width: ${Math.min(100, (o.truck_progress / o.drop_point) * 100)}%"></div>
            </div>
          </td>
          <td>${deadlineText}<span class="subtext">${escapeHtml(o.reason)}</span></td>
          <td>
            <span class="badge badge-${cls}">${escapeHtml(o.alert)}</span>
            <span class="risk-tag">${escapeHtml(riskText)}</span>
            ${podText}
            ${confirmButton}
          </td>
        </tr>
      `;
    })
    .join("");
}

document.getElementById("search").addEventListener("input", function (event) {
  searchQuery = event.target.value.toLowerCase();
  renderOrders(lastOrders);
});

function renderEvents(events) {
  const list = document.getElementById("event-feed");
  if (!list) return;
  if (!events.length) {
    list.innerHTML = '<li class="event-empty">Waiting for live events...</li>';
    return;
  }
  list.innerHTML = events
    .map((ev) => {
      const cls = alertClass(ev.alert);
      const timeText = new Date(ev.timestamp * 1000).toLocaleTimeString();
      return `
        <li class="event-item">
          <span class="event-time">${timeText}</span>
          <span class="badge badge-${cls}">${escapeHtml(ev.alert)}</span>
          <span>${escapeHtml(ev.message)}</span>
        </li>
      `;
    })
    .join("");
}

function renderCopilot(items) {
  const container = document.getElementById("copilot-list");
  if (!container) return;
  if (!items.length) {
    container.innerHTML = '<p class="event-empty">All routes nominal. Co-Pilot standing by...</p>';
    return;
  }
  container.innerHTML = items
    .map(
      (item) => `
      <div class="copilot-item">
        <div>
          <strong>[${escapeHtml(item.severity)}] ${escapeHtml(item.diagnosis)}</strong>
          <p>${escapeHtml(item.suggested_action)}</p>
        </div>
        <button
          class="copilot-btn"
          type="button"
          data-action-id="${escapeHtml(item.id)}"
          data-summary="${escapeHtml(item.order_id + " — " + item.action_label)}"
        >${escapeHtml(item.action_label)}</button>
      </div>
    `
    )
    .join("");
}

function renderState(state) {
  for (const [key, val] of Object.entries(state.counts || {})) {
    const el = document.getElementById(`count-${key}`);
    if (el) el.textContent = val;
  }
  renderMap(state.trucks || []);
  renderOrders(state.orders || []);
  renderEvents(state.events || []);
  renderCopilot(state.copilot || []);

  const latencies = (state.trucks || []).map((t) => Number(t.last_latency_ms || 0));
  const avgLat = latencies.length
    ? (latencies.reduce((a, b) => a + b, 0) / latencies.length).toFixed(1)
    : "--";
  const netEl = document.getElementById("net-health");
  if (netEl) netEl.textContent = `Avg telemetry latency: ${avgLat} ms`;

  const stamp = new Date(state.server_time * 1000).toLocaleTimeString();
  document.getElementById("last-updated").textContent = `Updated ${stamp}`;
}

function connectStream() {
  const pill = document.getElementById("sse-status");
  const source = new EventSource("/api/stream");
  let lastMsgAt = performance.now();

  source.onopen = () => {
    lastMsgAt = performance.now();
    pill.textContent = "LIVE";
    pill.className = "pill pill-live";
  };

  source.onmessage = (event) => {
    try {
      const state = JSON.parse(event.data);
      lastMsgAt = performance.now();
      pill.textContent = "LIVE";
      pill.className = "pill pill-live";
      renderState(state);
    } catch (err) {
      console.error("Failed to parse SSE payload", err);
    }
  };

  source.onerror = () => {
    pill.textContent = "RECONNECTING";
    pill.className = "pill pill-muted";
  };

  setInterval(() => {
    const ageSec = Math.floor((performance.now() - lastMsgAt) / 1000);
    if (ageSec >= 3 && source.readyState === EventSource.OPEN) {
      pill.textContent = `STALE (${ageSec}s)`;
      pill.className = "pill pill-muted";
    }
  }, 1000);
}

document.getElementById("verify-btn").addEventListener("click", async () => {
  const banner = document.getElementById("verify-banner");
  const res = await fetch("/api/verify");
  const data = await res.json();
  banner.textContent = data.intact
    ? `VERIFIED: ${data.message}`
    : `ALERT: ${data.message}`;
  banner.className = `banner ${data.intact ? "ok" : "bad"}`;
});

document.getElementById("reset-btn").addEventListener("click", async () => {
  await fetch("/api/reset", { method: "POST" });
  const banner = document.getElementById("verify-banner");
  banner.className = "banner hidden";
});

document.getElementById("orders-body").addEventListener("click", async (event) => {
  const button = event.target.closest(".pod-btn");
  if (!button) return;

  const recipient = window.prompt("Recipient name for signed proof of delivery:");
  if (!recipient || !recipient.trim()) return;

  const stateRes = await fetch("/api/state");
  const state = await stateRes.json();
  const truck = (state.trucks || []).find(
    (item) => item.id === button.dataset.truckId
  );
  if (!truck) return;

  const res = await fetch("/api/delivery-confirmation", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      order_id: button.dataset.orderId,
      truck_id: button.dataset.truckId,
      seq: truck.last_seq,
      progress: truck.progress,
      timestamp: Date.now() / 1000,
      recipient: recipient.trim(),
    }),
  });
  const data = await res.json();

  const banner = document.getElementById("verify-banner");
  banner.textContent = data.ok
    ? `SIGNED POD: ${data.message}`
    : `ALERT: ${data.error}`;
  banner.className = `banner ${data.ok ? "ok" : "bad"}`;
});

document.getElementById("copilot-list").addEventListener("click", async (event) => {
  const button = event.target.closest(".copilot-btn");
  if (!button) return;
  await fetch("/api/copilot/approve", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      action_id: button.dataset.actionId,
      summary: button.dataset.summary,
    }),
  });
});

connectStream();
