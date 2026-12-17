let selectedId = shipments[0].id;
let nextNumber = 1007;

const shipmentList = document.getElementById("shipmentList");
const details = document.getElementById("details");
const liveFeed = document.getElementById("liveFeed");
const agentLog = document.getElementById("agentLog");
const searchInput = document.getElementById("search");
const statusFilter = document.getElementById("statusFilter");

function statusClass(status) {
  if (status === "Delayed") {
    return "badge delayed";
  }
  if (status === "Delivered") {
    return "badge delivered";
  }
  return "badge";
}

function riskLabel(risk) {
  if (risk >= 65) {
    return "High delay risk";
  }
  if (risk >= 35) {
    return "Medium delay risk";
  }
  return "Low delay risk";
}

function renderKpis() {
  const active = shipments.filter(function (item) {
    return item.status !== "Delivered";
  }).length;
  const delayed = shipments.filter(function (item) {
    return item.status === "Delayed";
  }).length;
  const delivered = shipments.filter(function (item) {
    return item.status === "Delivered";
  }).length;
  const onlineBranches = CONFIG.branches.filter(function (branch) {
    return branch.online;
  }).length;

  document.getElementById("kpis").innerHTML =
    '<div class="kpi"><strong>' + shipments.length + '</strong><span>Total shipments</span></div>' +
    '<div class="kpi"><strong>' + active + '</strong><span>Active now</span></div>' +
    '<div class="kpi"><strong>' + delayed + '</strong><span>Delayed</span></div>' +
    '<div class="kpi"><strong>' + delivered + '</strong><span>Delivered</span></div>' +
    '<div class="kpi"><strong>' + onlineBranches + "/" + CONFIG.branches.length + '</strong><span>Branches online</span></div>';
}

function visibleShipments() {
  const query = searchInput.value.toLowerCase();
  const status = statusFilter.value;

  return shipments.filter(function (item) {
    const matchesStatus = status === "All" || item.status === status;
    const text = (item.id + " " + item.from + " " + item.to + " " + item.item).toLowerCase();
    return matchesStatus && text.includes(query);
  });
}

function renderShipments() {
  const items = visibleShipments();

  if (items.length === 0) {
    shipmentList.innerHTML = '<p class="muted">No shipments match your search.</p>';
    return;
  }

  shipmentList.innerHTML = items.map(function (item) {
    const selected = item.id === selectedId ? " selected" : "";
    return (
      '<article class="shipment' + selected + '" data-id="' + item.id + '">' +
        '<div class="shipment-head">' +
          "<strong>" + item.id + " - " + item.item + "</strong>" +
          '<span class="' + statusClass(item.status) + '">' + item.status + "</span>" +
        "</div>" +
        '<div class="progress"><div class="progress-fill" style="width:' + item.progress + '%"></div></div>' +
        '<div class="route"><span>' + item.from + '</span><span>' + item.progress + '% - ETA ' + item.etaHours + 'h</span><span>' + item.to + "</span></div>" +
      "</article>"
    );
  }).join("");

  document.querySelectorAll(".shipment").forEach(function (card) {
    card.addEventListener("click", function () {
      selectedId = card.dataset.id;
      renderAll();
    });
  });
}

function timelineFor(item) {
  const steps = ["Packed at " + item.from, "Left branch", "In transit", "Out for delivery", "Delivered"];
  const doneCount = Math.max(1, Math.ceil(item.progress / 25));

  return steps.map(function (step, index) {
    const mark = index < doneCount ? "Done" : "Pending";
    return "<li><strong>" + mark + ":</strong> " + step + "</li>";
  }).join("");
}

function renderDetails() {
  const item = shipments.find(function (shipment) {
    return shipment.id === selectedId;
  });

  if (!item) {
    details.innerHTML = '<p class="muted">Select a shipment to see its timeline.</p>';
    return;
  }

  details.innerHTML =
    "<h3>" + item.id + "</h3>" +
    "<p><strong>Item:</strong> " + item.item + "</p>" +
    "<p><strong>Route:</strong> " + item.from + " to " + item.to + "</p>" +
    "<p><strong>Carrier:</strong> " + item.carrier + "</p>" +
    "<p><strong>Status:</strong> " + item.status + " (" + item.progress + "%)</p>" +
    "<p><strong>ETA:</strong> " + item.etaHours + " hours</p>" +
    "<p><strong>Prediction:</strong> " + riskLabel(item.risk) + " (" + item.risk + "%)</p>" +
    '<ol class="timeline">' + timelineFor(item) + "</ol>";
}

function renderBranches() {
  document.getElementById("branches").innerHTML = CONFIG.branches.map(function (branch) {
    const label = branch.online ? "Online" : "Offline";
    const className = branch.online ? "online" : "offline";
    return '<div class="branch"><strong>' + branch.name + '</strong> - <span class="' + className + '">' + label + "</span></div>";
  }).join("");
}

function addFeed(message) {
  const time = new Date().toLocaleTimeString();
  const row = document.createElement("div");
  row.className = "log-item";
  row.textContent = time + " - " + message;
  liveFeed.prepend(row);

  while (liveFeed.children.length > 8) {
    liveFeed.removeChild(liveFeed.lastChild);
  }
}

function addAgentLog(message) {
  const row = document.createElement("div");
  row.className = "log-item";
  row.textContent = message;
  agentLog.prepend(row);
}

function runAgentCheck() {
  const risky = shipments.filter(function (item) {
    return item.risk >= 65 && item.status !== "Delivered";
  });
  const offline = CONFIG.branches.filter(function (branch) {
    return !branch.online;
  });

  if (risky.length === 0 && offline.length === 0) {
    addAgentLog("Agent: All shipments and branches look healthy.");
    return;
  }

  risky.forEach(function (item) {
    addAgentLog(
      "Agent: " + item.id + " has " + item.risk + "% delay risk. " +
      "Action: notify customer, check " + item.carrier + ", prepare backup route from " + item.from + "."
    );
  });

  offline.forEach(function (branch) {
    addAgentLog(
      "Agent: " + branch.name + " branch is offline. " +
      "Action: hold new dispatch from " + branch.name + " and reroute through the nearest online branch."
    );
  });
}

function simulateRealTime() {
  const moving = shipments.filter(function (item) {
    return item.status === "In Transit" || item.status === "Out for Delivery";
  });

  if (moving.length === 0) {
    return;
  }

  const item = moving[Math.floor(Math.random() * moving.length)];
  item.progress = Math.min(100, item.progress + Math.floor(Math.random() * 6) + 2);
  item.etaHours = Math.max(0, item.etaHours - 1);

  if (item.progress >= 100) {
    item.status = "Delivered";
    item.risk = 0;
    addFeed(item.id + " delivered to " + item.to + ".");
  } else if (item.progress >= 85) {
    item.status = "Out for Delivery";
    addFeed(item.id + " is out for delivery. Progress " + item.progress + "%.");
  } else {
    addFeed(item.id + " moved forward. Progress " + item.progress + "%, ETA " + item.etaHours + "h.");
  }

  renderAll();
}

function renderAll() {
  renderKpis();
  renderShipments();
  renderDetails();
  renderBranches();
}

CONFIG.statuses.forEach(function (status) {
  const option = document.createElement("option");
  option.value = status;
  option.textContent = status;
  statusFilter.appendChild(option);
});

searchInput.addEventListener("input", renderShipments);
statusFilter.addEventListener("change", renderShipments);
document.getElementById("agentBtn").addEventListener("click", runAgentCheck);

const addDialog = document.getElementById("addDialog");
document.getElementById("addBtn").addEventListener("click", function () {
  addDialog.showModal();
});

document.getElementById("addForm").addEventListener("submit", function (event) {
  if (event.submitter && event.submitter.id !== "saveShipment") {
    return;
  }

  const item = {
    id: "DM-" + nextNumber,
    from: document.getElementById("newFrom").value,
    to: document.getElementById("newTo").value,
    item: document.getElementById("newItem").value,
    status: "Packed",
    progress: 5,
    etaHours: 12,
    risk: 20,
    carrier: "Unassigned"
  };

  nextNumber += 1;
  shipments.unshift(item);
  selectedId = item.id;
  addFeed(item.id + " created at " + item.from + " branch.");
  renderAll();
});

renderAll();
addFeed("Tracking started. Live updates every " + CONFIG.tickMs / 1000 + " seconds.");
addAgentLog("Agent ready. Press Run Agent Check to scan delays and branch health.");
setInterval(simulateRealTime, CONFIG.tickMs);
