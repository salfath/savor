const ORDER_TYPE_LABELS = {
  "Take Away": "Bawa pulang",
  Takeaway: "Bawa pulang",
  Delivery: "Antar",
  "Dine In": "Makan di tempat",
  Aggregators: "Pesan antar",
  "Phone In": "Pesan telepon",
};

const STATUS_LABELS = {
  Draft: "Draf",
  Unbilled: "Belum ditagih",
  "Recently Paid": "Baru dibayar",
  Paid: "Lunas",
  Consolidated: "Digabung",
  Return: "Retur",
  Open: "Terbuka",
  Submitted: "Terkirim",
};

export function orderTypeLabel(type) {
  if (!type) return "";
  return ORDER_TYPE_LABELS[type] || type;
}

export function statusLabel(status) {
  if (!status) return "";
  return STATUS_LABELS[status] || status;
}

export function displayCurrency(symbol) {
  if (!symbol || symbol === "₹") return "Rp";
  return symbol;
}
