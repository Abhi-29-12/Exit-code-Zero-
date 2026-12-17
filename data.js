// All editable settings live here. When a new checkpoint memo changes
// labels, statuses or branches, change this file first.
const CONFIG = {
  appName: "Dunder Mifflin Shipment Tracker",
  company: "Dunder Mifflin Paper Company",
  tickMs: 4000,
  statuses: ["Packed", "In Transit", "Out for Delivery", "Delivered", "Delayed"],
  branches: [
    { name: "Scranton", online: true },
    { name: "Stamford", online: true },
    { name: "Utica", online: true },
    { name: "Nashua", online: false }
  ]
};

let shipments = [
  {
    id: "DM-1001",
    from: "Scranton",
    to: "Blue Cross Office, Wilkes-Barre",
    item: "A4 Paper - 40 reams",
    status: "In Transit",
    progress: 62,
    etaHours: 3,
    risk: 24,
    carrier: "Truck 12"
  },
  {
    id: "DM-1002",
    from: "Stamford",
    to: "Harper Legal, Hartford",
    item: "Legal Paper - 25 reams",
    status: "Delayed",
    progress: 38,
    etaHours: 9,
    risk: 78,
    carrier: "Truck 07"
  },
  {
    id: "DM-1003",
    from: "Utica",
    to: "City School District, Syracuse",
    item: "Notebook Paper - 60 reams",
    status: "Out for Delivery",
    progress: 91,
    etaHours: 1,
    risk: 12,
    carrier: "Van 03"
  },
  {
    id: "DM-1004",
    from: "Scranton",
    to: "Lackawanna County Office",
    item: "Copy Paper - 80 reams",
    status: "Delivered",
    progress: 100,
    etaHours: 0,
    risk: 0,
    carrier: "Truck 12"
  },
  {
    id: "DM-1005",
    from: "Nashua",
    to: "Granite Insurance, Manchester",
    item: "Card Stock - 15 reams",
    status: "Packed",
    progress: 8,
    etaHours: 14,
    risk: 41,
    carrier: "Truck 21"
  },
  {
    id: "DM-1006",
    from: "Stamford",
    to: "Fairfield Medical Center",
    item: "A4 Paper - 50 reams",
    status: "In Transit",
    progress: 47,
    etaHours: 5,
    risk: 33,
    carrier: "Truck 09"
  }
];
