const ALERT_COLORS = {
  "SILENT": "#6b21a8",
  "STALLED": "#c2410c",
  "WILL BE LATE": "#b91c1c",
  "ON TIME": "#15803d",
  "DELIVERED": "#1d4ed8",
};

const AGENT_ACTIONS = {
  "SILENT": (o) =>
    `Agent: call ${o.truck_id} driver now, check device/network, and prepare a backup truck for ${o.destination}.`,
  "STALLED": (o) =>
    `Agent: ask ${o.truck_id} driver for the blockage reason and reroute if there is no movement in 2 minutes.`,
  "WILL BE LATE": (o) =>
    `Agent: notify ${o.destination} about the delay now and prioritise this drop on ${o.truck_id}.`,
};

function agentRecommendation(order) {
  const action = AGENT_ACTIONS[order.alert];
  if (!action) {
    return "";
  }
  return action(order);
}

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

function renderMap(trucks) {
  const routesG = document.getElementById("map-routes");
  const dropsG = document.getElementById("map-drops");
  const trucksG = document.getElementById("map-trucks");

  routesG.innerHTML = "";
  dropsG.innerHTML = "";
  trucksG.innerHTML = "";

  for (const truck of trucks) {
    const c = ROUTE_COORDS[truck.id];
    if (!c) continue;

    // Route corridor line
    routesG.appendChild(
      svgEl("line", {
        x1: c.x1,
        y1: c.y1,
        x2: c.x2,
        y2: c.y2,
        stroke: "#cbd5e1",
        "stroke-width": 5,
        "stroke-linecap": "round",
      })
    );

    // Origin & destination labels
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

    // Moving truck marker
    const tx = lerp(c.x1, c.x2, truck.progress);
    const ty = lerp(c.y1, c.y2, truck.progress);
    const color = ALERT_COLORS[truck.alert] || "#334155";

    const g = svgEl("g", { transform: `translate(${tx}, ${ty})` });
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
    tLabel.textContent = `${truck.id} (${truck.progress}%)`;
    g.appendChild(tLabel);

    trucksG.appendChild(g);
  }
}

let searchQuery = "";
let lastOrders = [];

function logAgentAction(orderId, action) {
  const log = document.getElementById("action-log");
  const time = new Date().toLocaleTimeString();
  const row = document.createElement("div");
  row.textContent = time + " - " + orderId + ": " + action + " (approved by manager)";
  if (log.querySelector("p")) {
    log.innerHTML = "";
  }
  log.prepend(row);
}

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
      const agentText = agentRecommendation(o);
      const agentLine = agentText
        ? `<span class="subtext">${escapeHtml(agentText)}</span>`
        : "";
      const agentButton = agentText
        ? `<button class="pod-btn agent-btn" type="button" data-order-id="${o.id}" data-action="${escapeHtml(agentText)}">Approve agent action</button>`
        : "";
      const canConfirm = !o.pod && o.truck_progress >= o.drop_point;
      const confirmButton = canConfirm
        ? `<button class="pod-btn" type="button" data-order-id="${o.id}" data-truck-id="${o.truck_id}" data-progress="${o.truck_progress}">Confirm delivery</button>`
        : "";

      return `
        <tr class="${rowCls}">
          <td><strong>${o.id}</strong></td>
          <td>${o.truck_id}<span class="subtext">${o.truck_name}</span></td>
          <td>${o.destination}</td>
          <td>${o.reams}</td>
          <td>
            <span>${o.truck_progress}% / drop ${o.drop_point}%</span>
            <div class="progress-track">
              <div class="progress-fill" style="width: ${Math.min(100, (o.truck_progress / o.drop_point) * 100)}%"></div>
            </div>
          </td>
          <td>${deadlineText}<span class="subtext">${o.reason}</span></td>
          <td>
            <span class="badge badge-${cls}">${o.alert}</span>
            ${agentLine}
            ${agentButton}
            ${podText}
            ${confirmButton}
          </td>
        </tr>
      `;
    })
    .join("");

  document.querySelectorAll(".agent-btn").forEach(function (button) {
    button.addEventListener("click", function () {
      logAgentAction(button.dataset.orderId, button.dataset.action);
      button.textContent = "Action recorded";
      button.disabled = true;
    });
  });
}

document.getElementById("search").addEventListener("input", function (event) {
  searchQuery = event.target.value.toLowerCase();
  renderOrders(lastOrders);
});

function renderState(state) {
  for (const [key, val] of Object.entries(state.counts || {})) {
    const el = document.getElementById(`count-${key}`);
    if (el) el.textContent = val;
  }
  renderMap(state.trucks || []);
  renderOrders(state.orders || []);
  const stamp = new Date(state.server_time * 1000).toLocaleTimeString();
  document.getElementById("last-updated").textContent = `Updated ${stamp}`;
}

function connectStream() {
  const pill = document.getElementById("sse-status");
  const source = new EventSource("/api/stream");

  source.onopen = () => {
    pill.textContent = "LIVE";
    pill.className = "pill pill-live";
  };

  source.onmessage = (event) => {
    try {
      const state = JSON.parse(event.data);
      renderState(state);
    } catch (err) {
      console.error("Failed to parse SSE payload", err);
    }
  };

  source.onerror = () => {
    pill.textContent = "RECONNECTING";
    pill.className = "pill pill-muted";
  };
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

connectStream();
