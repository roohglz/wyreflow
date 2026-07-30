// ---------- Tab switching ----------
document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});
document.querySelectorAll("[data-goto]").forEach(btn => {
  btn.addEventListener("click", () => switchTab(btn.dataset.goto));
});
function switchTab(name){
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab-panel").forEach(p => p.classList.toggle("active", p.id === `tab-${name}`));
}

// ---------- Toast ----------
const toast = document.getElementById("toast");
function showToast(message, isError){
  toast.textContent = message;
  toast.className = "toast show " + (isError ? "err" : "ok");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => toast.classList.remove("show"), 4200);
}

// ---------- API helper ----------
async function api(method, url, body){
  const res = await fetch(url, {
    method,
    headers: {"Content-Type": "application/json"},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!data.success){
    showToast(data.message || "Something went wrong.", true);
    throw new Error(data.message);
  }
  showToast(data.message || "Done.", false);
  render(data.state);
  return data;
}

async function refreshState(){
  const res = await fetch("/api/state");
  const data = await res.json();
  render(data.state);
}

// ---------- Rendering ----------
function render(state){
  renderFloor(state.tables);
  renderQueue(state.queue);
  renderReservations(state.reservations);
  renderReports(state.occupancy, state.revenue);
  renderHistory(state.history);
}

function renderFloor(tables){
  const grid = document.getElementById("floor-grid");
  grid.innerHTML = "";
  tables.forEach(t => {
    const el = document.createElement("div");
    el.className = `table-tile ${t.status.toLowerCase()}`;
    el.innerHTML = `
      <div class="t-id">T${t.table_id}</div>
      <div class="t-cap">${t.capacity} seats</div>
      ${t.current_group_id !== null ? `<div class="t-group">Grp ${t.current_group_id}</div>` : ""}
    `;
    grid.appendChild(el);
  });
}

function renderQueue(queue){
  const el = document.getElementById("queue-list");
  if (!queue.length){ el.innerHTML = `<div class="rail-empty">No one waiting right now.</div>`; return; }
  el.innerHTML = queue.map(q => `
    <div class="rail-item">
      <span><span class="pos">#${q.position}</span> Group ${q.group_id} · party of ${q.group_size}</span>
    </div>
  `).join("");
}

function renderReservations(list){
  const el = document.getElementById("reservations-list");
  if (!list.length){ el.innerHTML = `<div class="rail-empty">No pending reservations.</div>`; return; }
  el.innerHTML = list.map(r => `
    <div class="rail-item">
      <span>Group ${r.group_id} · Table ${r.table_id} · party of ${r.group_size}</span>
    </div>
  `).join("");
}

function renderReports(occ, rev){
  const el = document.getElementById("report-grid");
  el.innerHTML = `
    <div class="report-card"><div class="val">${occ.occupancy_rate_percent}%</div><div class="lbl">Occupancy rate</div></div>
    <div class="report-card"><div class="val">${occ.occupied}/${occ.total_tables}</div><div class="lbl">Tables occupied</div></div>
    <div class="report-card"><div class="val">${occ.waiting_count}</div><div class="lbl">Groups waiting</div></div>
    <div class="report-card"><div class="val">₹${rev.total_revenue.toFixed(2)}</div><div class="lbl">Total revenue</div></div>
  `;
}

function renderHistory(history){
  const el = document.getElementById("history-list");
  const head = `
    <div class="history-row head">
      <span>Table</span><span>Group</span><span>Size</span><span>Type</span><span>Status</span><span>Bill</span>
    </div>`;
  if (!history.length){
    el.innerHTML = head + `<div class="rail-empty" style="padding:14px 4px;">No orders yet.</div>`;
    return;
  }
  el.innerHTML = head + history.map(h => `
    <div class="history-row">
      <span>T${h.table_id}</span>
      <span>${h.group_id}</span>
      <span>${h.group_size}</span>
      <span>${h.order_type === "WALK_IN" ? "Walk-in" : "Reserved"}</span>
      <span class="status-pill ${h.status}">${h.status}</span>
      <span>₹${h.bill.toFixed(2)}</span>
    </div>
  `).join("");
}

// ---------- Form wiring ----------
document.getElementById("add-table-form").addEventListener("submit", async e => {
  e.preventDefault();
  const table_id = document.getElementById("new-table-id").value;
  const capacity = document.getElementById("new-table-capacity").value;
  try { await api("POST", "/api/tables", {table_id, capacity}); e.target.reset(); } catch(_){}
});

function wireForm(id, url, fields){
  document.getElementById(id).addEventListener("submit", async e => {
    e.preventDefault();
    const form = new FormData(e.target);
    const body = {};
    fields.forEach(f => body[f] = form.get(f));
    try { await api("POST", url, body); e.target.reset(); } catch(_){}
  });
}

wireForm("walkin-form", "/api/walkin", ["group_id", "group_size"]);
wireForm("reserve-form", "/api/reserve", ["group_id", "group_size"]);
wireForm("honor-form", "/api/honor", ["group_id"]);
wireForm("order-form", "/api/order-item", ["group_id", "item", "qty", "price"]);
wireForm("checkout-form", "/api/checkout", ["group_id"]);

// ---------- Initial load ----------
refreshState();