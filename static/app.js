const ALERT_COLORS = {
  "SILENT": "#6b21a8",
  "STALLED": "#c2410c",
  "WILL BE LATE": "#b91c1c",
  "ON TIME": "#15803d",
  "DELIVERED": "#1d4ed8",
};

const ROUTE_BY_NAME = {
  "Peenya -> Electronic City": [
    [13.0285, 77.5197],
    [12.9766, 77.5713],
    [12.9352, 77.6141],
    [12.9172, 77.6228],
    [12.8452, 77.6602],
  ],
  "Yeshwanthpur -> Whitefield": [
    [13.0280, 77.5409],
    [12.9982, 77.5701],
    [12.9784, 77.6408],
    [12.9592, 77.6974],
    [12.9698, 77.7500],
  ],
  "Kengeri -> Yelahanka": [
    [12.9077, 77.4820],
    [12.9667, 77.5367],
    [12.9915, 77.5565],
    [13.0358, 77.5970],
    [13.1007, 77.5963],
  ],
  "Silk Board -> Whitefield": [
    [12.9172, 77.6228],
    [12.9279, 77.6762],
    [12.9592, 77.6974],
    [12.9698, 77.7500],
  ],
  "Majestic -> Kempegowda Airport": [
    [12.9766, 77.5713],
    [13.0358, 77.5970],
    [13.1007, 77.5963],
    [13.1986, 77.7066],
  ],
  "Electronic City -> Koramangala": [
    [12.8452, 77.6602],
    [12.9172, 77.6228],
    [12.9352, 77.6245],
  ],
};

function getTruckWaypoints(truck) {
  return ROUTE_BY_NAME[truck.route_name] || ROUTE_WAYPOINTS[truck.id];
}
const ROUTE_WAYPOINTS = {
  "TRK-01": [
    [13.0285, 77.5197], // Peenya Industrial
    [12.9766, 77.5713], // Majestic / City Center
    [12.9352, 77.6141], // Koramangala
    [12.9172, 77.6228], // Silk Board
    [12.8452, 77.6602], // Electronic City
  ],
  "TRK-02": [
    [13.0280, 77.5409], // Yeshwanthpur
    [12.9982, 77.5701], // Malleswaram
    [12.9784, 77.6408], // Indiranagar
    [12.9592, 77.6974], // Marathahalli
    [12.9698, 77.7500], // Whitefield
  ],
  "TRK-03": [
    [12.9077, 77.4820], // Kengeri
    [12.9667, 77.5367], // Vijayanagar
    [12.9915, 77.5565], // Rajajinagar
    [13.0358, 77.5970], // Hebbal
    [13.1007, 77.5963], // Yelahanka
  ],
};

function alertClass(alert) {
  return alert.replace(/\s+/g, "_");
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function interpolateRoute(waypoints, pct) {
  if (!waypoints || waypoints.length === 0) return [12.9716, 77.5946];
  if (waypoints.length === 1) return waypoints[0];
  const t = Math.max(0, Math.min(1, Number(pct) / 100));
  const segLengths = [];
  let total = 0;
  for (let i = 0; i < waypoints.length - 1; i++) {
    const dLat = waypoints[i + 1][0] - waypoints[i][0];
    const dLng = waypoints[i + 1][1] - waypoints[i][1];
    const len = Math.hypot(dLat, dLng);
    segLengths.push(len);
    total += len;
  }
  if (total === 0) return waypoints[0];
  let target = t * total;
  for (let i = 0; i < segLengths.length; i++) {
    const len = segLengths[i];
    if (target <= len || i === segLengths.length - 1) {
      const localT = len > 0 ? target / len : 0;
      return [
        waypoints[i][0] + (waypoints[i + 1][0] - waypoints[i][0]) * localT,
        waypoints[i][1] + (waypoints[i + 1][1] - waypoints[i][1]) * localT,
      ];
    }
    target -= len;
  }
  return waypoints[waypoints.length - 1];
}

let leafletMap = null;
let routeLayerGroup = null;
let dropLayerGroup = null;
const truckMarkers = {};
const headingLines = {};
const dropMarkers = {};
const gpsFocused = {};
let latestTrucks = [];
let lastSnapshotAt = performance.now();
let rafRunning = false;
let routesInitialized = false;

function ensureMap() {
  if (leafletMap) return leafletMap;
  const el = document.getElementById("route-map");
  if (!el || typeof L === "undefined") return null;

  leafletMap = L.map(el, { zoomControl: true }).setView([12.9716, 77.5946], 11);

  const osmLayer = L.tileLayer(
    "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }
  );
  const esriStreetLayer = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri",
      maxZoom: 19,
    }
  );
  osmLayer.addTo(leafletMap);
  L.control.layers({ "OpenStreetMap": osmLayer, "Esri Street Map": esriStreetLayer }).addTo(leafletMap);

  routeLayerGroup = L.layerGroup().addTo(leafletMap);
  dropLayerGroup = L.layerGroup().addTo(leafletMap);
  return leafletMap;
}

function makeTruckIcon(truck, displayProgress) {
  const color = ALERT_COLORS[truck.alert] || "#334155";
  const pulse = truck.alert === "SILENT" || truck.alert === "STALLED"
    ? `<span class="map-truck-pulse" style="border-color:${color}"></span>`
    : "";
  return L.divIcon({
    className: "map-truck-icon",
    iconSize: [truck.tracking_off ? 140 : 110, 34],
    iconAnchor: [truck.tracking_off ? 70 : 55, 17],
    html: `
      <div class="map-truck-wrap">
        ${pulse}
        <span class="map-truck-badge" style="background:${color}">
          ${truck.tracking_off ? `${escapeHtml(truck.id)} &bull; TRACKING OFF` : `${escapeHtml(truck.id)} &bull; ${displayProgress.toFixed(0)}%`}
        </span>
      </div>
    `,
  });
}

function animateTrucks() {
  if (!leafletMap) {
    rafRunning = false;
    return;
  }
  const dt = Math.min(1.2, (performance.now() - lastSnapshotAt) / 1000);
  for (const truck of latestTrucks) {
    const waypoints = getTruckWaypoints(truck);
    const marker = truckMarkers[truck.id];
    if (!waypoints || !marker) continue;
    if (truck.lat != null && truck.lng != null) {
      marker.setLatLng([Number(truck.lat), Number(truck.lng)]);
      continue;
    }
    const moving = truck.alert === "ON TIME" || truck.alert === "WILL BE LATE";
    const speed = moving ? Number(truck.speed_pct_per_sec || 0) : 0;
    const est = Math.min(100, Number(truck.progress) + speed * dt);
    const pos = interpolateRoute(waypoints, est);
    marker.setLatLng(pos);
    const badge = marker.getElement()?.querySelector(".map-truck-badge");
    if (badge) badge.textContent = `${truck.id} • ${est.toFixed(0)}%`;
  }
  requestAnimationFrame(animateTrucks);
}

let lastRoutesSignature = "";

function renderMap(trucks) {
  const map = ensureMap();
  if (!map) return;

  const routesSignature = trucks.map((t) => `${t.id}:${t.route_name}`).join("|");
  if (routesSignature !== lastRoutesSignature && trucks.length) {
    routeLayerGroup.clearLayers();
    const allPoints = [];
    for (const truck of trucks) {
      const waypoints = getTruckWaypoints(truck);
      if (!waypoints) continue;
      allPoints.push(...waypoints);
      L.polyline(waypoints, {
        color: "#0f3d2e",
        weight: 5,
        opacity: 0.72,
        dashArray: "8 6",
      }).addTo(routeLayerGroup);

      L.circleMarker(waypoints[0], {
        radius: 5,
        color: "#0f172a",
        fillColor: "#f59e0b",
        fillOpacity: 1,
        weight: 2,
      })
        .bindTooltip(`Origin: ${escapeHtml(truck.origin)}`)
        .addTo(routeLayerGroup);

      L.circleMarker(waypoints[waypoints.length - 1], {
        radius: 5,
        color: "#0f172a",
        fillColor: "#22c55e",
        fillOpacity: 1,
        weight: 2,
      })
        .bindTooltip(`End: ${escapeHtml(truck.destination)}`)
        .addTo(routeLayerGroup);
    }
    if (!routesInitialized && allPoints.length) {
      map.fitBounds(allPoints, { padding: [26, 26] });
      routesInitialized = true;
    }
    lastRoutesSignature = routesSignature;
  }

  for (const truck of trucks) {
    const waypoints = getTruckWaypoints(truck);
    if (!waypoints) continue;

    for (const dp of truck.drop_points) {
      const pos = interpolateRoute(waypoints, dp.drop_point);
      const color = ALERT_COLORS[dp.alert] || "#64748b";
      if (!dropMarkers[dp.id]) {
        dropMarkers[dp.id] = L.circleMarker(pos, {
          radius: 7,
          color: "#ffffff",
          fillColor: color,
          fillOpacity: 0.95,
          weight: 2,
        })
          .bindPopup(`<strong>${escapeHtml(dp.id)}</strong><br/>Drop: ${dp.drop_point}%<br/>Alert: ${escapeHtml(dp.alert)}`)
          .addTo(dropLayerGroup);
      } else {
        dropMarkers[dp.id].setLatLng(pos);
        dropMarkers[dp.id].setStyle({ fillColor: color });
        dropMarkers[dp.id].setPopupContent(
          `<strong>${escapeHtml(dp.id)}</strong><br/>Drop: ${dp.drop_point}%<br/>Alert: ${escapeHtml(dp.alert)}`
        );
      }
    }

    const hasLiveGps = truck.lat != null && truck.lng != null;
    const pos = hasLiveGps
      ? [Number(truck.lat), Number(truck.lng)]
      : interpolateRoute(waypoints, truck.progress);
    const destLatLng = waypoints[waypoints.length - 1];
    const distKm = (map.distance(pos, destLatLng) / 1000).toFixed(1);

    if (hasLiveGps) {
      if (!headingLines[truck.id]) {
        headingLines[truck.id] = L.polyline([pos, destLatLng], {
          color: "#2563eb",
          weight: 4,
          opacity: 0.9,
          dashArray: "6 6",
        })
          .bindTooltip(`Heading to ${escapeHtml(truck.destination)} (${distKm} km)`)
          .addTo(map);
      } else {
        headingLines[truck.id].setLatLngs([pos, destLatLng]);
        headingLines[truck.id].setTooltipContent(
          `Heading to ${escapeHtml(truck.destination)} (${distKm} km)`
        );
      }
      if (!gpsFocused[truck.id]) {
        map.fitBounds([pos, destLatLng], { padding: [36, 36] });
        gpsFocused[truck.id] = true;
      }
    } else if (headingLines[truck.id]) {
      map.removeLayer(headingLines[truck.id]);
      delete headingLines[truck.id];
      delete gpsFocused[truck.id];
    }

    const gpsTag = hasLiveGps
      ? `<br/><strong>LIVE MOBILE GPS:</strong> ${Number(truck.lat).toFixed(5)}, ${Number(truck.lng).toFixed(5)}<br/><strong>Heading to:</strong> ${escapeHtml(truck.destination)} (${distKm} km away)`
      : `<br/><strong>Heading to:</strong> ${escapeHtml(truck.destination)}`;
    const popupHtml = `
      <strong>${escapeHtml(truck.id)} — ${escapeHtml(truck.name)}</strong><br/>
      Route: ${escapeHtml(truck.route_name)}<br/>
      Tracking: ${truck.tracking_off ? "OFF" : "ON"}<br/>
      Progress: ${truck.progress}% (${escapeHtml(truck.alert)})<br/>
      Latency: ${truck.last_latency_ms ?? 0} ms${gpsTag}
    `;

    if (!truckMarkers[truck.id]) {
      const marker = L.marker(pos, {
        icon: makeTruckIcon(truck, Number(truck.progress)),
        zIndexOffset: 500,
      })
        .bindPopup(popupHtml)
        .addTo(map);
      marker._lastAlert = truck.alert;
      truckMarkers[truck.id] = marker;
    } else {
      const marker = truckMarkers[truck.id];
      marker.setLatLng(pos);
      if (marker._lastAlert !== truck.alert || marker._trackingOff !== truck.tracking_off) {
        marker.setIcon(makeTruckIcon(truck, Number(truck.progress)));
        marker._lastAlert = truck.alert;
        marker._trackingOff = truck.tracking_off;
      }
      marker.setPopupContent(popupHtml);
    }
  }

  latestTrucks = trucks;
  lastSnapshotAt = performance.now();
  if (!rafRunning) {
    rafRunning = true;
    requestAnimationFrame(animateTrucks);
  }
}

let activeSearchQuery = "";

function renderOrders(orders) {
  const tbody = document.getElementById("orders-body");
  const heading = document.getElementById("orders-heading");
  if (heading) {
    heading.textContent = `Live Shipments (${orders.length} Orders)`;
  }

  const filtered = activeSearchQuery
    ? orders.filter((o) => o.id.toUpperCase().includes(activeSearchQuery))
    : orders;

  if (!filtered.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty">${
      activeSearchQuery ? `No shipment matching "${escapeHtml(activeSearchQuery)}".` : "No orders found."
    }</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered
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
        ? `<button class="pod-btn" type="button" data-order-id="${escapeHtml(o.id)}" data-truck-id="${escapeHtml(o.truck_id)}" data-progress="${o.truck_progress}">Sign POD</button>`
        : "";
      const trackingStatus = o.tracking_off
        ? '<span class="badge badge-tracking-off">TRACKING OFF</span>'
        : "";

      const riskText = `Risk ${o.delay_risk_pct ?? 0}%${o.anomaly ? " • " + o.anomaly : ""}`;

      return `
        <tr class="${rowCls}">
          <td><strong>${escapeHtml(o.id)}</strong></td>
          <td>${escapeHtml(o.truck_id)}${trackingStatus}<span class="subtext">${escapeHtml(o.truck_name)}</span></td>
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

  const latest = events[0];
  if (latest && latest.message && latest.message.startsWith("TRACKING OFF:")) {
    const banner = document.getElementById("verify-banner");
    if (banner) {
      banner.textContent = `ALERT: ${latest.message}`;
      banner.className = "banner bad";
    }
  }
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

function renderInventory(items) {
  const tbody = document.getElementById("inventory-body");
  if (!tbody) return;
  if (!items.length) {
    tbody.innerHTML = '<tr><td colspan="6" class="empty">No inventory hubs configured.</td></tr>';
    return;
  }

  const atRisk = items.filter((i) => i.status === "STOCKOUT" || i.status === "SHORTAGE PREDICTED").length;
  const summary = document.getElementById("inv-summary");
  if (summary) {
    summary.textContent = atRisk
      ? `${atRisk} hub(s) at shortage risk — 1-click restock ready`
      : "All hubs healthy";
  }

  tbody.innerHTML = items
    .map((item) => {
      const cls = alertClass(item.status);
      const rowCls = item.status === "STOCKOUT" || item.status === "SHORTAGE PREDICTED" ? "problem-row" : "";
      const incomingText = item.incoming_orders.length
        ? `${item.incoming_reams}r (${item.incoming_orders.join(", ")})`
        : "None";
      const pct = Math.min(100, Math.round((item.stock_reams / Math.max(1, item.target_stock)) * 100));
      const actionBtn =
        item.recommended_reams > 0
          ? `<button class="restock-btn" type="button" data-hub="${escapeHtml(item.hub)}" data-reams="${item.recommended_reams}">Restock +${item.recommended_reams}r</button>`
          : `<span class="hint">Optimal</span>`;

      return `
        <tr class="${rowCls}">
          <td><strong>${escapeHtml(item.hub)}</strong></td>
          <td>
            <span>${item.stock_reams} / ${item.target_stock} r</span>
            <div class="progress-track">
              <div class="progress-fill" style="width: ${pct}%"></div>
            </div>
          </td>
          <td>${item.burn_rate_per_sec} r/s</td>
          <td>${escapeHtml(incomingText)}</td>
          <td>
            <span class="badge badge-${cls}">${escapeHtml(item.status)}</span>
            <span class="subtext">${escapeHtml(item.reason)}</span>
          </td>
          <td>${actionBtn}</td>
        </tr>
      `;
    })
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
  renderInventory(state.inventory || []);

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
  if (data.ok && activeSearchQuery) {
    lookupShipment(activeSearchQuery);
  } else if (!data.ok) {
    banner.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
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

async function lookupShipment(orderId) {
  const box = document.getElementById("shipment-detail");
  const q = orderId.trim().toUpperCase();
  activeSearchQuery = q;
  if (!q) {
    box.className = "detail-box hidden";
    box.innerHTML = "";
    return;
  }

  const res = await fetch(`/api/orders/${encodeURIComponent(q)}`);
  const data = await res.json();
  if (!res.ok || !data.ok) {
    box.className = "detail-box";
    box.innerHTML = `<strong>Shipment ${escapeHtml(q)} not found.</strong>`;
    return;
  }

  const o = data.order;
  const t = data.truck || {};
  const cls = alertClass(o.alert);
  const podLine = o.pod
    ? `Signed by ${escapeHtml(o.pod.recipient)} (${new Date(o.pod.timestamp * 1000).toLocaleTimeString()})`
    : "Not yet signed";

  box.className = "detail-box";
  box.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
      <strong>Shipment Details: ${escapeHtml(o.id)}</strong>
      <span class="badge badge-${cls}">${escapeHtml(o.alert)}</span>
    </div>
    <div class="detail-grid">
      <div><span>Truck</span>${escapeHtml(o.truck_id)} (${escapeHtml(o.truck_name)})</div>
      <div><span>Route</span>${escapeHtml(o.route_name)}</div>
      <div><span>Destination</span>${escapeHtml(o.destination)}</div>
      <div><span>Quantity</span>${o.reams} reams</div>
      <div><span>Progress / Drop</span>${o.truck_progress}% / ${o.drop_point}%</div>
      <div><span>Delay Risk</span>${o.delay_risk_pct ?? 0}%${o.anomaly ? " (" + escapeHtml(o.anomaly) + ")" : ""}</div>
      <div><span>Status / ETA</span>${escapeHtml(o.reason)}</div>
      <div><span>Packet Latency</span>${t.last_latency_ms ?? 0} ms</div>
      <div><span>Proof of Delivery</span>${podLine}</div>
    </div>
  `;
}

const searchInput = document.getElementById("order-search");
document.getElementById("search-btn").addEventListener("click", () => {
  lookupShipment(searchInput.value);
});
searchInput.addEventListener("input", () => {
  activeSearchQuery = searchInput.value.trim().toUpperCase();
});
searchInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    lookupShipment(searchInput.value);
  }
});
document.getElementById("search-clear-btn").addEventListener("click", () => {
  searchInput.value = "";
  lookupShipment("");
});

document.getElementById("inventory-body").addEventListener("click", async (event) => {
  const button = event.target.closest(".restock-btn");
  if (!button) return;
  const res = await fetch("/api/inventory/restock", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      hub: button.dataset.hub,
      reams: Number(button.dataset.reams),
    }),
  });
  const data = await res.json();
  const banner = document.getElementById("verify-banner");
  banner.textContent = data.ok
    ? `RESTOCK DISPATCHED: ${data.order.id} (${data.order.reams} reams -> ${data.order.destination})`
    : `ALERT: ${data.error}`;
  banner.className = `banner ${data.ok ? "ok" : "bad"}`;
});

connectStream();
