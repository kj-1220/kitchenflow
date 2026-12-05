const $ = (id) => document.getElementById(id);
const fmt = (n) =>
  Number(n).toLocaleString(undefined, { maximumFractionDigits: 1 });
const quantity = (count, singular, plural = singular + "s") =>
  `${fmt(count)} ${count === 1 ? singular : plural}`;
const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const runs = new Map();
let profiles = null,
  cuisine = null,
  page = "simulation",
  entry = null,
  current = null,
  streamPlayback = false,
  playing = false,
  timer = null;
const defaultDate = "2026-12-07";
const defaultTimeRange = (restaurant) => restaurant === "Indian" ? "dinner" : "all_day";
const settingsKey = "kitchenflow.serviceSettings";
const playbackInterval = 180;

function savedSettings() {
  try {
    return JSON.parse(localStorage.getItem(settingsKey)) || {};
  } catch {
    return {};
  }
}

function saveSettings(settings) {
  try {
    localStorage.setItem(settingsKey, JSON.stringify(settings));
  } catch {
    // The current URL still carries the settings when storage is unavailable.
  }
}
function hourLabel(hour) {
  return (hour % 12 || 12) + (hour < 12 ? " AM" : " PM");
}
function status(message = "", error = false) {
  $("status").hidden = !message;
  $("status").textContent = message;
  $("status").classList.toggle("error", error);
}
function post(path, body, signal) {
  return fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}
async function readJSON(r) {
  const d = await r.json();
  if (!r.ok)
    throw Error(
      Array.isArray(d.detail)
        ? d.detail.map((e) => e.msg).join("; ")
        : d.detail || "Request failed",
    );
  return d;
}
async function request(path, body) {
  return readJSON(await post(path, body));
}

function localPlayback(session) {
  const path = `/api/demo/${session}/step`;
  const frames = [];
  let pending = null;
  let failure = null;
  let complete = false;
  let filling = false;

  function loadFrame() {
    pending ??= request(path, {}).then((frame) => {
      frames.push(frame);
      complete = frame.complete;
    }).catch((error) => {
      failure = error;
    }).finally(() => {
      pending = null;
    });
    return pending;
  }

  return {
    async next() {
      if (!frames.length && !failure && !complete) await loadFrame();
      if (frames.length) return frames.shift();
      if (failure) {
        const error = failure;
        failure = null;
        throw error;
      }
      return request(path, {});
    },
    async fill(isPlaying) {
      if (filling) return;
      filling = true;
      try {
        // Leave enough queued frames to cover a burst of slow requests.
        while (isPlaying() && frames.length < 96 && !failure && !complete)
          await loadFrame();
      } finally {
        filling = false;
      }
    },
  };
}

function openPlayback(config) {
  const abort = new AbortController();
  // Buffer incoming steps while the service controls are paused.
  return new ReadableStream({
    async start(output) {
      try {
        const response = await post("/api/playback", config, abort.signal);
        if (!response.ok) await readJSON(response);
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        let remainder = "";
        try {
          while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            const lines = (remainder + value).split("\n");
            remainder = lines.pop();
            for (const line of lines) output.enqueue(JSON.parse(line));
          }
        } finally {
          await reader.cancel();
        }
        output.close();
      } catch (error) {
        output.error(error);
      }
    },
    cancel() {
      abort.abort();
    },
  }).getReader();
}
async function readPlayback(playback) {
  const { value, done } = await playback.read();
  if (done) throw Error("Service playback ended early. Start Service to try again.");
  return value;
}
function controls() {
  const busy = !!entry?.busy;
  const date = $("service-date");
  const weekday = (new Date(date.value + "T12:00:00Z").getUTCDay() + 6) % 7;
  const closed = !!profiles?.[cuisine]?.closed_weekdays.includes(weekday);
  date.setCustomValidity(
    closed ? "Indian service is closed on Tuesdays. Choose another date." : "",
  );
  $("run").disabled = busy || !entry?.plan || !date.validity.valid;
  $("run").title = closed ? date.validationMessage : "";
  $("play").disabled = (busy && !playing) || !current || current.complete;
  $("retry-updates").hidden = !(current?.complete && (current.pending_controls || current.pending_notifications));
  $("retry-updates").disabled = busy;
  $("replay").disabled = busy || !current;
  $("play").textContent = playing ? "Pause" : "Play";
  $("mode").textContent = current?.complete
    ? "Complete"
    : playing
      ? "Playing"
      : "Paused";
}
function pause() {
  playing = false;
  clearTimeout(timer);
  controls();
}
function schedule(startedAt = performance.now()) {
  clearTimeout(timer);
  if (playing) {
    const selected = entry;
    const local = selected?.local;
    local?.fill(() => playing && entry === selected && selected.local === local);
    const delay = playbackInterval - (performance.now() - startedAt);
    timer = setTimeout(tick, Math.max(0, delay));
  }
}
function renderPlan() {
  $("sources").innerHTML = '<a href="/documentation" target="_blank" rel="noopener noreferrer">Model and data guide</a>';
}
function chart(d) {
  const points = d.timeline;
  const { open_hour, close_hour } = d.plan.service_window;
  const opening = open_hour * 60;
  const closing = close_hour * 60;
  const end = Math.max(closing, d.kitchen.minute);
  const max = Math.max(140, ...points.map((p) => p.pressure_pct)) * 1.1;
  const y = (n) => 78 - (n / max) * 68;
  const x = (minute) => 8 + ((minute - opening) / (end - opening)) * 484;
  let content = '<line class="axis" x1="8" y1="78" x2="492" y2="78"/>';
  content += `<line x1="8" y1="${y(100)}" x2="492" y2="${y(100)}" stroke="#59616e" stroke-dasharray="4 4"/><text x="490" y="${y(100) - 5}" fill="#59616e" font-size="9" text-anchor="end">Capacity</text>`;
  if (points.length)
    content += `<polyline fill="none" stroke="#343a43" stroke-width="2" points="${points.map((p) => `${x(p.minute)},${y(p.pressure_pct)}`).join(" ")}"/>`;
  content += `<text x="8" y="91" fill="#59616e" font-size="9">${hourLabel(open_hour)}</text><text x="492" y="91" fill="#59616e" font-size="9" text-anchor="end">${end > closing ? d.kitchen.time : hourLabel(close_hour)}</text>`;
  $("work-chart").innerHTML = content;
}
function renderService(k, seats) {
  $("room-stats").innerHTML =
    `<span><strong>${k.occupied_tables} of ${k.tables}</strong> tables occupied</span><span><strong>${k.occupied_seats} of ${seats}</strong> seats occupied</span><span><strong>${k.waiting_guests}</strong> waiting</span>`;
  $("floor").innerHTML = k.table_map
    .map(
      (t) =>
        `<div role="listitem" class="room-table ${t.guests ? "occupied" : ""} ${t.state === "In kitchen" ? "kitchen" : ""}" title="Table ${t.id}: ${t.guests}/${t.seats} guests · ${esc(t.state)}${t.ticket_id ? " · Ticket #" + t.ticket_id : ""}"><strong>T${t.id} · ${t.guests}/${t.seats}</strong>${esc(t.state)}</div>`,
    )
    .join("");
  $("room-total").textContent =
    `The restaurant has seated ${quantity(k.guests_seated_today, "guest")} since ${hourLabel(profiles[current.config.cuisine].open_hour)}.`;
  $("online-stats").innerHTML =
    `<span><strong>${k.open_delivery}</strong> open delivery tickets</span><span><strong>${k.open_pickup}</strong> pickup tickets</span>`;
  const tickets = k.tickets.filter((t) => t.channel !== "Dine-in");
  $("delivery-queue").innerHTML = tickets.length
    ? tickets
        .map(
          (t) => {
            const estimate = t.current_estimate?.ready_at;
            const ready = estimate ? `Expected ready time is ${esc(estimate)}.` : "Ready time is outside the forecast window.";
            return `<article class="delivery-ticket"><header><strong>#${t.id} · ${esc(t.origin || t.provider || "Unspecified")} · ${esc(t.channel)}</strong><span>${t.age} min</span></header><p>${esc(t.items.map(displayName).join(", "))}</p><span class="hint">${t.handoff ? esc(t.handoff) : `${t.remaining} of ${quantity(t.items.length, "dish", "dishes")} unfinished`}</span>${t.current_estimate ? `<p>${ready}</p>` : ""}</article>`;
          },
        )
        .join("")
    : '<p class="hint">No open online orders.</p>';
  $("channel-counts").textContent =
    k.open_unknown ? `${k.open_unknown} orders with unclassified service` : "";
  $("origin-workload").textContent =
    (k.origin_workload?.length ? "Open tickets by source · " : "") +
    (k.origin_workload || [])
      .map((r) => r.origin + ": " + r.open_tickets)
      .join(" · ");
}
function renderWorkflow(d) {
  const k = d?.kitchen;
  $("flow-orders").textContent = k
    ? `${quantity(k.open_tickets, "open ticket")}, ${quantity(k.open_dishes, "unfinished dish", "unfinished dishes")}`
    : "Awaiting orders";
  $("flow-kitchen").textContent = k
    ? `${quantity(k.cooks, "cook")} · ${k.capacity.bottleneck}`
    : "Awaiting service";
  const states = {
    NORMAL: "Monitoring capacity",
    WATCHING: "Evaluating queue growth",
    OVERLOADED: "Overload confirmed",
    RECOVERING: "Checking recovery",
  };
  $("flow-agent").textContent = k
    ? k.capacity.deadline_risk
      ? "Protecting service deadlines"
      : states[k.status] || "Monitoring capacity"
    : "Ready to monitor";
  const counts = {};
  for (const control of Object.values(d?.ordering_controls || {}))
    counts[control.state] = (counts[control.state] || 0) + 1;
  const update =
    Object.entries(counts)
      .map(([state, count]) => `${count} ${state}`)
      .join(" · ") || "Awaiting service";
  $("flow-notifications").textContent = update;
  $("notification-summary").textContent = update;
}
function closingView(done) {
  $("closing").hidden = !done;
  $("closing-outcomes").hidden = !done || !current?.kitchen.service_admission;
  const outcomes = $("order-outcomes");
  if (done) $("closing").insertBefore(outcomes, $("closing-actions"));
  else document.querySelector(".delivery-status-panel").append(outcomes);
  const actions = done ? $("closing-actions") : document.querySelector("#playback-strip .playback-actions");
  for (const id of ["replay"]) {
    if ($(id).parentElement !== actions) actions.append($(id));
  }
  $("replay").textContent = done ? "Replay Service" : "Replay";
  $("playback-strip").hidden = done;
  $("run-setup").hidden = false;
  if (done) {
    const k = current.kitchen;
    // At completion every accepted non-dine-in ticket is finished. Counters
    // include the morning carry-over, unlike the current open-ticket list.
    const dineInCompleted = k.completed_tickets - (current.online_demand.accepted || 0);
    $("closing-summary").textContent =
      `Order intake closed at ${current.order_cutoff} with ${quantity(current.open_at_intake_cutoff, "open ticket")}. ` +
      `The kitchen cleared at ${k.time} after completing ${quantity(k.completed_tickets, "ticket")} ` +
      `(${fmt(dineInCompleted)} dine-in and ${fmt(current.online_demand.accepted || 0)} online). ` +
      `${quantity(k.service_recovery?.required || 0, "ticket")} reached the cancel or comp limit.`;
    if (k.service_admission) {
      const a = k.service_admission;
      const demand = current.online_demand;
      $("closing-outcomes").innerHTML =
        `<div><dt>Online orders</dt><dd>${fmt(demand.accepted || 0)} of ${fmt(demand.attempted || 0)} accepted</dd><p>${quantity(demand.unavailable || 0, "refusal")}. This includes ${quantity(demand.direct_pickup_refused || 0, "direct pickup")}.</p></div>` +
        `<div><dt>Dine-in guests</dt><dd>${fmt(k.guests_seated_today)} of ${fmt(a.guest_arrivals)} seated</dd></div>`;
    }
  }
}
function showMonitor(live) {
  closingView(false);
  const ordering = $("online-ordering");
  if (!live) {
    $("throttle-state").textContent = "Ready to accept orders";
    $("pickup-quote").textContent = "Awaiting service";
  }
  document.querySelector(".capacity-card").append(ordering);
  if (!live) {
    for (const id of ["ordering-dine-in", "ordering-pickup", "ordering-delivery"]) {
      $(id).textContent = "—";
    }
  }

  $("page-simulation").classList.toggle("has-run", live);
  $("live-overview").hidden = !live;
  $("run-details").hidden = !live;
  $("run-setup").open = !live;
  $("run").textContent = "Start Service";
}
function render(d) {
  if (!current) showMonitor(true);
  current = d;
  closingView(d.complete);
  const k = d.kitchen;
  renderWorkflow(d);
  $("state").dataset.status = k.status;
  for (const [id, value] of [
    ["incoming-fill", k.capacity.incoming_pct],
    ["backlog-fill", k.capacity.backlog_pct],
  ])
    $(id).dataset.status = value > 100 ? "OVERLOADED" : "NORMAL";
  $("clock").textContent = k.time;
  const close = hourLabel(profiles[d.config.cuisine].close_hour);
  const surge =
    d.config.scenario === "dinner_rush" && k.minute >= 1080 && k.minute < 1110;
  $("phase").textContent = d.complete
    ? "Kitchen cleared"
    : d.intake_closed
      ? `Clearing ${quantity(k.open_tickets, "accepted ticket")}${k.minute > profiles[d.config.cuisine].close_hour * 60 ? " · " + (k.minute - profiles[d.config.cuisine].close_hour * 60) + " min after close" : ""}`
      : `${surge ? "Dinner surge. " : ""}Service closes at ${close}.`;
  const rangeStart =
    entry.timeRange === "dinner"
      ? 17
      : entry.timeRange === "afternoon"
        ? 14
        : profiles[cuisine].open_hour;
  const rangeEnd =
    entry.timeRange === "afternoon" ? 17 : profiles[cuisine].close_hour;
  $("progress").max = (rangeEnd - rangeStart) * 60;
  $("progress").value = Math.max(
    0,
    Math.min(k.minute - rangeStart * 60, (rangeEnd - rangeStart) * 60),
  );
  const cap = k.capacity;
  const states = {
    NORMAL: cap.pressure_pct > 100 ? "Monitoring" : "Within capacity",
    WATCHING: cap.deadline_risk ? "Turnaround at risk" : "Queue growing",
    OVERLOADED: "Overloaded",
    RECOVERING: "Checking recovery",
  };
  $("state").textContent = d.step ? states[k.status] : "Monitoring service";
  $("open-count").textContent = k.open_tickets;
  $("dish-count").textContent = k.open_dishes;
  $("clearance").textContent = Math.ceil(k.clearance_minutes);
  $("context").textContent =
    k.cooks + " cooks on duty" + (k.prep_cook ? " with prep support." : ".");
  $("room-summary").textContent =
    k.occupied_tables +
    "/" +
    k.tables +
    " tables occupied · " +
    k.open_delivery +
    " open deliveries";
  renderService(k, d.config.seats);
  $("pressure").textContent = fmt(cap.pressure_pct / 100) + "×";
  $("capacity-meaning").textContent =
    `Bottleneck: ${cap.bottleneck}`;
  const pausedApps = Object.values(d.ordering_controls || {}).filter(
    (c) => c.state === "Paused",
  ).length;
  const admission = k.service_admission;
  $("throttle-state").textContent = d.intake_closed
    ? "Closed for new orders"
    : pausedApps
      ? `${quantity(pausedApps, "delivery app")} paused` +
        (admission
          ? ` · direct pickup ${admission.pickup_state.toLowerCase()}`
          : " · direct orders stay open")
      : "Accepting new orders";
  const readyTimes = k.tickets
    .filter((t) => t.channel === "Pickup" && t.current_estimate?.ready_at)
    .map((t) => t.current_estimate.ready_at);
  $("pickup-quote").textContent = readyTimes.length
    ? readyTimes[0] +
      (readyTimes.length > 1 ? ` (${quantity(readyTimes.length, "open order")})` : "")
    : "No open pickup orders";
  const demand = d.online_demand || {};
  $("result-completed").textContent = fmt(k.completed_tickets);
  $("result-recovery").textContent = fmt(k.service_recovery?.required || 0);
  $("result-within-limit").textContent = fmt(k.service_recovery?.completed_before_limit || 0);
  $("unseated-guests").textContent = fmt(k.service_admission.unseated_guests);
  $("order-attempts").textContent = `· ${quantity(demand.attempted || 0, "online attempt")}`;
  // All accepted tickets remain either open or completed, including carry-over.
  $("orders-dine-in").textContent = fmt(k.completed_tickets + k.open_tickets - (demand.accepted || 0));
  $("orders-normal").textContent = fmt(demand.accepted_normal ?? ((demand.accepted || 0) - (demand.accepted_busy || 0)));
  $("orders-busy").textContent = fmt(demand.accepted_busy || 0);
  $("orders-refused").textContent = `${fmt(demand.unavailable || 0)} (${demand.attempted ? fmt(100 * (demand.unavailable || 0) / demand.attempted) : 0}%)`;
  $("result-accepted").textContent = `${fmt(demand.accepted || 0)} of ${fmt(demand.attempted || 0)}`;
  $("result-refused").textContent = fmt(demand.unavailable || 0);
  $("ordering-dine-in").textContent = `${k.open_dine_in} open`;
  $("ordering-pickup").textContent = `${k.open_pickup} open`;
  $("ordering-delivery").textContent = `${k.open_delivery} open`;

  const scale = Math.max(200, Math.ceil(cap.pressure_pct / 100) * 100);
  $("live-overview").style.setProperty(
    "--capacity-marker",
    10000 / scale + "%",
  );
  $("incoming-fill").style.width = (100 * cap.incoming_pct) / scale + "%";
  $("backlog-fill").style.width = (100 * cap.backlog_pct) / scale + "%";
  $("incoming-value").textContent = fmt(cap.incoming_pct / 100) + "×";
  $("backlog-value").textContent = fmt(cap.backlog_pct / 100) + "×";
  const queue = d.step
    ? cap.queue_growing
      ? "Unfinished work is growing."
      : "Unfinished work is steady or falling."
    : "The first capacity check is in five minutes.";
  $("capacity-reason").textContent = cap.pressure_pct
    ? `${cap.bottleneck} is at ${fmt(cap.pressure_pct / 100)}× capacity. ${queue}`
    : "No work waiting.";
  $("delivery-app-status").innerHTML = Object.entries(d.platforms)
    .map(([name, platform]) => {
      const control = d.ordering_controls[name];
      const pending = control.pending;
      const detail =
        control.state === "Busy Mode"
          ? `${control.effect} increases by ${quantity(control.extra_minutes, "minute")} until ${control.busy_until}.`
          : control.state === "Paused"
            ? "New orders are paused."
            : control.state === "Closed"
              ? "Ordering has closed for the day."
              : "The app is accepting new orders.";
      return `<article class="delivery-app"><h3>${esc(name)}</h3><strong class="app-intake" data-intake="${esc(control.state)}">${esc(control.state)}</strong><p>${esc(detail)}</p>${pending ? '<p class="hint">Status change pending.</p>' : control.updated_at ? `<p class="hint">Status changed at ${esc(control.updated_at)}.</p>` : ""}</article>`;
    })
    .join("");
  $("chef-activity").innerHTML = (k.worker_activity || [])
    .filter((w) => /chef|cook/i.test(w.role))
    .map(
      (w) =>
        `<p class="hint"><strong>${esc(w.role)}</strong> · ${w.assignments.length ? esc([...new Set(w.assignments.map((a) => a.dish))].join(" · ")) : "Available"}</p>`,
    )
    .join("");
  $("stations").innerHTML = k.stations
    .map(
      (s) =>
        `<tr><td class="station-name">${esc(displayName(s.name))}</td><td>${s.waiting}</td><td>${s.cooking} / ${s.slots}</td><td>${fmt(s.clearance_minutes)} min</td></tr>`,
    )
    .join("");
  const bottleneck = k.stations.reduce((a, b) =>
    a.clearance_minutes > b.clearance_minutes ? a : b,
  );
  $("station-summary").textContent =
    bottleneck.clearance_minutes > 0
      ? displayName(bottleneck.name) +
        " · " +
        fmt(bottleneck.clearance_minutes) +
        " min to clear"
      : "No station backlog";
  $("bottleneck").textContent = k.blocked_components.length
    ? `Waiting for prepared ingredients (${k.blocked_components.join(", ")})`
    : "";
  $("service-targets").hidden = !k.service_metrics?.length;
  $("service-target-rows").innerHTML = (k.service_metrics || [])
    .filter((r) => r.channel !== "Unknown" || r.completed || r.open_tickets)
    .map(
      (r) =>
        `<tr><td>${esc(r.channel)}</td><td>${fmt(r.completed)}</td><td>${r.mean_minutes ?? "—"}</td><td>${r.max_minutes ?? "—"}</td><td>${fmt(r.open_tickets)}</td></tr>`,
    )
    .join("");
  $("tickets-label").textContent = `Open Tickets (${k.open_tickets})`;
  $("tickets").innerHTML = k.tickets.length
    ? k.tickets
        .map(
          (t) =>
            `<tr><td>#${t.id}<br><span class="hint">${esc(t.origin || "Unspecified")} · ${esc(t.channel)}</span></td><td class="ticket-items">${esc(t.items.map(displayName).join(", "))}<br><span class="hint">${t.recovery_required ? "Cancel or comp needed" : t.handoff ? esc(t.handoff) : t.remaining + " unfinished"}</span></td><td>${t.age} min${t.service_limit_minutes ? `<br><span class="hint">Cancel or comp limit (${t.service_limit_minutes} min)</span>` : ""}</td></tr>`,
        )
        .join("")
    : '<tr><td colspan="3">No unfinished tickets.</td></tr>';
  $("components").innerHTML = k.components
    .map(
      (c) =>
        `<div class="component"><strong>${esc(displayName(c.name))}</strong><span>${quantity(c.portions, "portion")}${c.replenishing ? " · replenishing" : ""}</span></div>`,
    )
    .join("");
  chart(d);
  renderPlan(d.plan);
  const area = $("activity");
  const near = area.scrollHeight - area.scrollTop - area.clientHeight < 60;
  if (!area.querySelector(".event")) area.innerHTML = "";
  const events = d.events.filter(
    (e) => !["API", "ACK", "NOTIFY"].includes(e.kind),
  );
  const count = area.querySelectorAll(".event").length;
  const activityLabels = {
    CONTROL: "Agent decision",
    APP_STATUS: "App status",
    MONITOR: "Service",
    OBSERVE: "Kitchen Status",
    NOTIFY: "Capacity Update",
    API: "Update Sent",
    ACK: "Confirmed",
    RETRY: "Pending",
    THROTTLE: "Online Ordering",
  };
  const activityMessages = {
    API: "Capacity update sent.",
    ACK: "Capacity update confirmed.",
    NOTIFY: "Updating order availability.",
    OBSERVE: "Confirmed across consecutive capacity checks.",
  };
  area.insertAdjacentHTML(
    "beforeend",
    events
      .slice(count)
      .map(
        (e) =>
          `<article class="event"><small>${esc(e.time)} · ${esc(activityLabels[e.kind] || e.kind)}</small><strong>${esc(e.title === "Kitchen overwhelmed" ? "Kitchen overloaded" : e.title)}</strong><p>${esc(e.kind === "RETRY" ? "Update pending. Retrying." : e.title === "Capacity monitoring active" ? "Capacity checks every 5 minutes." : activityMessages[e.kind] || e.message)}</p></article>`,
      )
      .join(""),
  );
  if (near) area.scrollTop = area.scrollHeight;
  if (d.complete) pause();
  controls();
}

function resetMonitor() {
  current = null;
  showMonitor(false);
  renderWorkflow();
  $("activity").replaceChildren();
  for (const details of document.querySelectorAll("#run-details details"))
    details.open = false;
}
const pages = {
  simulation: "Monitor",
  menu: "Menu",
  kitchen: "Kitchen",
  traffic: "Traffic",
};
// Capitalize display labels while preserving the model's identifiers.
const displayName = (value) =>
  String(value).replace(
    /(^|[ /&-])([a-z])/g,
    (_, prefix, letter) => prefix + letter.toUpperCase(),
  );
const staffNames = {
  hot: "Hot Line",
  cold: "Cold Line / Expo",
  prep: "Prep Team",
  tandoor: "Tandoor Chef",
  curry: "Curry Chef",
  appetizer: "Appetizer Chef",
  packing: "Packer / Runner",
  expo: "Expo Team",
};
const numberOrRange = (value) =>
  Array.isArray(value) ? value.map(fmt).join("–") : fmt(value);
const metric = (value, label) =>
  `<div class="metric"><strong>${esc(value)}</strong><span>${esc(label)}</span></div>`;
const paragraphs = (lines) =>
  lines.map((line) => `<p>${esc(line)}</p>`).join("");
const menuDescriptions = {
  "Chicken Tikka Masala": [
    "Curries",
    "Batch-cooked tikka finishes to order in curry sauce. Served with rice.",
  ],
  "Butter Chicken / Chicken Makhani": [
    "Curries",
    "Uses the shared tikka batch, with its own sauce finish and rice.",
  ],
  "Chicken Madras": [
    "Curries",
    "Finishes on a curry burner while the chef tends active pans. Served with rice.",
  ],
  "Steamed Mo:Mo": [
    "Dumplings",
    "The appetizer chef steams dumplings in a dedicated steamer.",
  ],
  "Fried Mo:Mo": [
    "Dumplings",
    "Dumplings use the non-vegetarian fryer and the appetizer chef.",
  ],
  "Vegetable Samosa": [
    "Starters",
    "Cooked to order in the vegetarian fryer. Available on online tickets.",
  ],
  "Vegetable Pakora": [
    "Starters",
    "Shares the vegetarian fryer with samosas. Available on online tickets.",
  ],
  "Garlic Naan": [
    "Bread",
    "Rolled, baked in the tandoor, then buttered and cut. One per dine-in guest.",
  ],
  "Grilled chicken & salad": [
    "Mains",
    "Chicken uses the grill while the cold station prepares the salad.",
  ],
  "Fried chicken & slaw": [
    "Mains",
    "Chicken uses the fryer while the cold station prepares the slaw.",
  ],
  "House salad": [
    "Mains",
    "Assembled from prepared vegetables at the cold station.",
  ],
};

function renderMenu(profile, indian) {
  const list = $("recipes");
  if (list.dataset.cuisine === cuisine) return;
  $("menu-search").value = "";
  $("menu-empty").hidden = true;
  list.dataset.cuisine = cuisine;
  $("menu-title").textContent = profile.recipes.length + " Menu Items";
  const groups = new Map();
  for (const recipe of profile.recipes) {
    const group =
      recipe.family || menuDescriptions[recipe.name]?.[0] || "Other Dishes";
    if (!groups.has(group)) groups.set(group, []);
    groups.get(group).push(recipe);
  }
  list.innerHTML = [...groups]
    .map(
      ([name, recipes]) =>
        `<section class="recipe-group"><h3 class="menu-group">${esc(displayName(name))}</h3>${recipes
          .map((recipe) => {
            const batchFries = !indian && recipe.components.includes("Prepared fries");
            const [group, description] =
              indian && recipe.family
                ? [
                    recipe.family,
                    (recipe.portions > 1 ? `About ${recipe.portions} portions. ` : "") + (recipe.family === "Combinations" ? "Curry and bread can cook in parallel." : recipe.step_dependencies?.filter(deps => !deps.length).length > 1 ? "Separate portions can cook in parallel." : recipe.steps.map(step => displayName(step[0])).join(" → ")),
                  ]
                : [
                    recipe.family || "Other Dishes",
                    recipe.family === "Wings"
                      ? `A basket holds up to ${recipe.basket_capacity} pieces. Compatible wings can cook together.`
                      : batchFries
                        ? recipe.steps.length
                          ? "Grill the burger and add a portion of fries during assembly."
                          : "Fries are portioned from a shared batch."
                        : `Preparation uses ${recipe.steps.map((step) => displayName(step[0])).join(" and ")} before assembly and handoff.`,
                  ];
            // Wings have sequential cook/finish steps within each parallel basket.
            const operations = recipe.steps.map(
              ([station, duration, hands]) => {
                const scale =
                  !indian &&
                  recipe.family === "Wings" &&
                  station === "Sauce / finish"
                    ? Math.min(recipe.basket_capacity, recipe.pieces) / 6
                    : 1;
                return [
                  station,
                  scale === 1 ? duration : duration * scale,
                  scale === 1 ? hands : hands * scale,
                ];
              },
            );
            const ranges = operations.map(([, duration]) =>
              Array.isArray(duration) ? duration : [duration, duration],
            );
            const times = [0, 1].map((bound) => {
              if (indian) {
                const paths = [];
                ranges.forEach((range, i) => {
                  paths[i] = range[bound] + Math.max(0, ...(recipe.step_dependencies?.[i] || (i ? [i - 1] : [])).map(dep => paths[dep]));
                });
                return Math.max(0, ...paths);
              }
              return recipe.family === "Wings" ? ranges.reduce((total, r) => total + r[bound], 0) : Math.max(0, ...ranges.map(r => r[bound]));
            });
            const duration =
              times[0] === times[1] ? fmt(times[0]) : numberOrRange(times);
            const detailSteps = batchFries ? [...operations, ["Expo", 1, recipe.assembly_hands]] : operations;
            const steps = detailSteps
              .map(
                ([station, elapsed, hands]) =>
                  `<tr><td>${esc(displayName(station))}</td><td>${numberOrRange(elapsed)} min</td><td>${hands === "continuous" ? "Recurring attention" : fmt(hands) + " min"}</td></tr>`,
              )
              .join("");
            const prep = recipe.components.map(displayName).join(", ");
            const timing = batchFries && !recipe.steps.length ? "From batch" : `${duration} min`;
            return `<div class="recipe-entry" data-search="${esc((recipe.name + " " + group).toLowerCase())}"><details class="menu-dish"><summary><span class="dish-copy"><strong>${esc(displayName(recipe.name))}</strong><span>${esc(description)}</span></span><span class="dish-time">${timing}</span></summary>
   <div class="dish-detail"><table><thead><tr><th>Station</th><th>Station time</th><th>Cook time</th></tr></thead><tbody>${steps}</tbody></table>${prep ? `<p>Uses ${esc(prep.toLowerCase())}.</p>` : ""}</div></details></div>`;
          })
          .join("")}</section>`,
    )
    .join("");
  const rules = indian
    ? [
        ["Dine-in", "Each guest orders one entrée and receives one garlic naan."],
        [
          "Pickup and Delivery",
          "Orders contain an estimated two to eight items. Curries include rice.",
        ],
        ["Handoff", "Plating takes 36 seconds for each dish that requires it. Packing takes 20 seconds per pickup or delivery order."],
      ]
    : [
        ["Dine-in", "Each guest orders one main."],
        [
          "Pickup and Delivery",
          "Each order contains one to three items. Compatible wings can share a basket. The kitchen finishes each order separately.",
        ],
        [
          "Handoff",
          "Assembly takes one minute per item. Dine-in handoff takes two minutes per ticket. Final packing takes 20 seconds per order.",
        ],
      ];
  $("order-pattern").innerHTML = rules
    .map(([label, body]) => `<h3>${label}</h3><p>${body}</p>`)
    .join("");
  $("menu-notes").innerHTML = paragraphs(
    indian
      ? [
          "Standalone tandoor dishes and appetizers cook from raw. Three chicken curries use batch-cooked tikka. Up to 12 naan can share a load.",
          "Compatible servings can share a steamer load of up to seven or a fryer basket of up to three. These are estimates from comparable equipment.",
          "The times shown estimate preparation. Queuing and handoff add to the total time.",
        ]
      : [
          `The kitchen has ${profile.stations.Fry.slots} fryer baskets. Each holds up to an estimated ${profile.recipes.find(r => r.family === "Wings").basket_capacity} wing pieces. Compatible wings can cook together, and the kitchen finishes each order separately.`,
          "The times shown estimate preparation. Queuing, assembly, and handoff add to the total time.",
        ],
  );
}

function renderTraffic(profile, plan) {
  const channel = $("traffic-channel").value;
  const shares =
    channel === "All"
      ? plan?.hourly_shares || profile.hourly_shares
      : plan?.channel_shares?.[channel] || profile.hourly_shares;
  const noun =
    channel === "Dine-in"
      ? "dine-in guests"
      : channel === "All"
        ? "tickets"
        : channel.toLowerCase() + " orders";
  let peak = 0,
    peakShare = 0;
  for (let i = 0; i <= shares.length - 3; i++) {
    const total = shares[i] + shares[i + 1] + shares[i + 2];
    if (total > peakShare) {
      peak = i;
      peakShare = total;
    }
  }
  const start = profile.open_hour + peak;
  const closed = !!plan?.closed;
  const highest = Math.max(...shares);
  const maxIndex = shares.indexOf(highest);
  $("traffic-date").value = entry.date;
  const day = new Date(entry.date + "T12:00:00Z").toLocaleDateString("en-US", {
    weekday: "long",
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
  $("traffic-day").textContent =
    day + (plan?.scenario_label ? " · " + plan.scenario_label : "");
  $("peak-title").textContent = closed
    ? "Closed for service"
    : `Busiest period from ${hourLabel(start)} to ${hourLabel(start + 3)}`;
  $("peak-share").textContent = closed
    ? "No arrivals are scheduled on this date."
    : `This window accounts for ${fmt(100 * peakShare)}% of the day's expected ${noun}.`;
  $("traffic-caption").textContent =
    `Expected share of daily ${noun} by hour`;
  $("traffic-figure").hidden = closed;
  $("traffic-plot").innerHTML = shares
    .map((share, i) => {
      const hour = hourLabel(profile.open_hour + i);
      const label = `${hour}–${hourLabel(profile.open_hour + i + 1)}: ${fmt(100 * share)}% of daily ${noun}`;
      return `<div class="plot-column${i >= peak && i < peak + 3 ? " peak-hour" : ""}${i === maxIndex ? " is-maximum" : ""}" title="${esc(label)}" aria-label="${esc(label)}"><div class="plot-space"><div class="plot-bar" style="height:${highest ? (82 * share) / highest : 0}%"><span>${fmt(100 * share)}%</span></div></div><span class="plot-hour">${hour}</span></div>`;
    })
    .join("");
  $("surge-note").textContent = closed
    ? "No service on this date."
    : entry.scenario === "expected"
      ? plan?.demand_description || ""
      : "";
}

function renderPreset() {
  const p = entry.plan,
    arrivals = p?.expected_arrivals || p,
    profile = {
      ...profiles[cuisine],
      hourly_shares: p?.hourly_shares || profiles[cuisine].hourly_shares,
    },
    indian = cuisine === "Indian";
  const menuRecipes = profile.recipes.filter((recipe) => recipe.id !== "open-items");
  renderMenu({ ...profile, recipes: menuRecipes }, indian);
  $("scenario").querySelector('option[value="expected"]').textContent = indian
    ? "Observed demand patterns"
    : "Planned weekly demand";
  const range = entry.timeRange;
  const from =
    range === "dinner"
      ? 17
      : range === "afternoon"
        ? 14
        : p?.service_window?.open_hour;
  const to = range === "afternoon" ? 17 : p?.service_window?.close_hour;
  $("service-heading").textContent =
    range === "dinner"
      ? "Dinner Service"
      : range === "afternoon"
        ? "Afternoon Service"
        : "Full-Day Service";
  $("dinner-window").textContent = p?.closed
    ? "Closed on Tuesdays"
    : p
      ? `${hourLabel(from)} – ${hourLabel(to)}`
      : "Loading hours…";
  $("range-note").textContent =
    range === "all_day"
      ? "Accepted orders finish after closing."
      : range === "afternoon"
        ? "Pauses at 5 PM. Press Play to continue into dinner."
        : "Includes unfinished work from earlier service.";
  $("arrival-bars").closest("figure").hidden = !!p?.closed;
  const shares = profile.hourly_shares;
  $("arrival-bars").innerHTML = shares
    .map((share, i) => {
      const label =
        hourLabel(i + profile.open_hour) + " · " + fmt(100 * share) + "%";
      return `<span role="img" aria-label="${label}" title="${label}" style="height:${(share / Math.max(...shares)) * 100}%"></span>`;
    })
    .join("");
  $("arrival-open").textContent = hourLabel(profile.open_hour);
  $("arrival-close").textContent = hourLabel(profile.close_hour);
  $("menu-driver").textContent =
    `${quantity(menuRecipes.length, "menu item")} with preparation times`;
  $("station-inputs").innerHTML = Object.entries(profile.stations)
    .map(
      ([station, spec]) =>
        `<tr><td>${esc(displayName(station))}</td><td>${esc(!indian && spec.group === "packing" ? "Dedicated packers" : staffNames[spec.group] || displayName(spec.group))}</td><td>${spec.slots}</td></tr>`,
    )
    .join("");
  $("kitchen-notes").innerHTML = paragraphs(
    indian
      ? [
          "Curry, appetizer, and tandoor chefs staff the line. A packer and server handle handoff. A helper and a server who also runs food join at 5 PM.",
          "One chef runs the tandoor, with 12 bread positions and an estimated eight skewer positions. Curry uses four burners and can borrow the appetizer burner when it is free.",
          "Separate fryers for vegetarian and meat dishes. Rice and curry base refill in batches of 40.",
        ]
      : [
          "Dedicated staff handle finishing and packing. The working lead supports the hot line, finishing, and preparation.",
          p?.equipment_note || "Loading equipment specification…",
          "Prep is staffed from 11 AM to noon and from 3 to 6 PM. The afternoon shift replenishes vegetables and sauces. Fries cook in shared batches.",
        ],
  );
  $("target-rows").innerHTML = (indian ? [] : profile.weekly_targets)
    .map(
      (target, i) =>
        `<tr><td>${["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][i]}</td><td>${target.daily_covers}</td><td>${target.pickup_orders}</td><td>${target.delivery_orders}</td></tr>`,
    )
    .join("");
  $("weekly-demand").hidden = indian;
  $("kitchen-driver").textContent =
    `${profile.seats} seats · ${p ? p.dinner_cooks + " dinner cooks" : "Loading staffing…"}`;
  $("traffic-driver").textContent = arrivals
    ? `Full day · ${fmt(arrivals.diners)} guests · ${fmt(arrivals.pickup)} pickups · ${fmt(arrivals.delivery)} deliveries`
    : "Loading service plan…";
  $("kitchen-metrics").innerHTML =
    metric(profile.seats, "Dining Room Seats") +
    (p?.service_window?.shifts || [])
      .map((shift) =>
        metric(
          shift.cooks,
          `${hourLabel(shift.start)}–${hourLabel(shift.end)} · Line Cooks`,
        ),
      )
      .join("");
  $("traffic-metrics").innerHTML =
    metric(arrivals ? fmt(arrivals.diners) : "…", "Dine-in guests") +
    metric(arrivals ? fmt(arrivals.pickup) : "…", "Pickup orders") +
    metric(arrivals ? fmt(arrivals.delivery) : "…", "Delivery orders");
  renderTraffic(profile, p);
  $("hourly-inputs").innerHTML = profile.hourly_shares
    .map(
      (share, i) =>
        `<tr><td>${hourLabel(i + profile.open_hour)}</td><td>${p?.closed ? 0 : fmt(100 * share)}%</td>${["diners", "pickup", "delivery"].map((key) => `<td>${p ? fmt(p[key] * share) : "…"}</td>`).join("")}</tr>`,
    )
    .join("");
  if (p) {
    $("hourly-inputs").innerHTML = p.hourly
      .map(
        (r, i) =>
          `<tr><td>${hourLabel(r.hour)}</td><td>${fmt(100 * p.hourly_shares[i])}%</td><td>${r.diners}</td><td>${fmt(arrivals.pickup * p.channel_shares.Pickup[i])}</td><td>${fmt(arrivals.delivery * p.channel_shares.Delivery[i])}</td></tr>`,
      )
      .join("");
  }
  if (p) renderPlan(p);
}

let routeVersion = 0;
function viewURL(
  destination,
  restaurant = cuisine,
  date = entry?.date || $("service-date").value || defaultDate,
  scenario = entry?.scenario || $("scenario").value,
  timeRange = (entry ? restaurant === cuisine && entry.timeRange : $("time-range").value) || defaultTimeRange(restaurant),
) {
  if (!restaurant) return "/" + destination;
  const params = new URLSearchParams({ cuisine: restaurant });
  if (date !== defaultDate) params.set("date", date);
  params.set("scenario", scenario);
  params.set("range", timeRange);
  return "/" + destination + "?" + params.toString();
}
function navigate(url) {
  if (location.pathname + location.search !== url)
    history.pushState(null, "", url);
  showRoute();
}
async function showRoute() {
  if (!profiles) return;
  ++routeVersion;
  pause();
  const home = location.pathname === "/";
  const params = new URLSearchParams(location.search);
  const requestedCuisine = params.get("cuisine");
  const explicitProfile = Object.hasOwn(profiles, requestedCuisine);
  const saved = explicitProfile ? {} : savedSettings();
  const restaurant = explicitProfile
    ? requestedCuisine
    : saved.cuisine;
  cuisine = Object.hasOwn(profiles, restaurant) ? restaurant : null;
  page = location.pathname.slice(1);
  if (!Object.hasOwn(pages, page)) page = "simulation";
  $("profile-prompt").hidden = !!cuisine;
  $("dinner-window").hidden = !cuisine;
  $("load-error").hidden = true;
  document.querySelectorAll('[name="restaurant"]')
    .forEach((radio) => (radio.checked = radio.value === cuisine));
  const visiblePage = cuisine ? page : "simulation";
  for (const name of Object.keys(pages))
    $("page-" + name).hidden = name !== visiblePage;
  let date = params.get("date") || saved.date || defaultDate;
  $("service-date").value = date;
  $("service-date").setCustomValidity("");
  if (!$("service-date").checkValidity()) date = defaultDate;
  const scenario =
    (params.get("scenario") ?? saved.scenario) === "dinner_rush" ? "dinner_rush" : "expected";
  $("service-date").value = date;
  $("scenario").value = scenario;
  const requestedRange = params.get("range") ?? saved.timeRange;
  const timeRange = ["all_day", "afternoon", "dinner"].includes(requestedRange)
    ? requestedRange
    : (cuisine ? defaultTimeRange(cuisine) : "");
  $("time-range").value = timeRange;
  if (!cuisine) {
    entry = null;
    resetMonitor();
    status();
    document.title = `${pages.simulation} · KitchenFlow`;
    $("service-heading").textContent = "Service Settings";
    $("scenario").querySelector('option[value="expected"]').textContent = "Expected demand patterns";
    $("range-note").textContent = "";
    $("menu-driver").textContent = "Dishes and preparation times";
    $("kitchen-driver").textContent = "Staffing and equipment";
    $("traffic-driver").textContent = "Hourly demand and order sources";
    $("arrival-bars").closest("figure").hidden = true;
    $("sources").replaceChildren();
    document.querySelectorAll("[data-page]").forEach((link) => {
      link.href = viewURL(link.dataset.page);
      if (link.closest("nav") && link.dataset.page === visiblePage)
        link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    controls();
    return;
  }
  saveSettings({ cuisine, date, scenario, timeRange });
  const key = [cuisine, date, scenario, timeRange].join("|");
  if (!runs.has(key))
    runs.set(key, {
      cuisine,
      date,
      scenario,
      timeRange,
      plan: null,
      snapshot: null,
      busy: false,
      serviceVersion: 0,
    });
  const selectedEntry = runs.get(key);
  const changed = entry !== selectedEntry;
  entry = selectedEntry;
  document.querySelectorAll("[data-page]").forEach((link) => {
    link.href = viewURL(link.dataset.page);
    if (link.closest("nav") && link.dataset.page === page)
      link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  document.title = pages[page] + " · " + cuisine + " · KitchenFlow";
  if (changed || home) {
    resetMonitor();
    $("sources").replaceChildren();
  }
  renderPreset();
  if (entry.snapshot && !home) {
    if (changed) $("activity").replaceChildren();
    render(entry.snapshot);
  }
  status(
    entry.plan?.closed
      ? "Indian service is closed on Tuesdays. Choose another date."
      : "",
  );
  controls();
  if (entry.plan) return;
  const selected = entry;
  selected.loading ??= request("/api/plan", { cuisine, service_date: date });
  try {
    selected.plan = await selected.loading;
    if (entry === selected) {
      renderPreset();
      if (selected.plan.closed)
        status("Indian service is closed on Tuesdays. Choose another date.");
    }
  } catch (error) {
    if (entry === selected) {
      $("load-error").textContent = error.message;
      $("load-error").hidden = false;
    }
  } finally {
    selected.loading = null;
    controls();
  }
}
document.addEventListener("click", (event) => {
  const link = event.target.closest("a[data-page], a[data-home]");
  if (
    !link ||
    event.button !== 0 ||
    event.ctrlKey ||
    event.metaKey ||
    event.shiftKey ||
    event.altKey
  )
    return;
  event.preventDefault();
  navigate(link.pathname + link.search);
  window.scrollTo(0, 0);
});
document
  .querySelectorAll('[name="restaurant"]')
  .forEach(
    (radio) => (radio.onchange = () => navigate(viewURL(page, radio.value))),
  );
window.addEventListener("popstate", showRoute);
function changeService() {
  controls();
  const date = $("service-date");
  if (!date.value || !(date.validity.valid || date.validity.customError)) return;
  const scenario = $("scenario").value;
  const timeRange = $("time-range").value;
  if (!entry) {
    saveSettings({ date: date.value, scenario, timeRange });
    return;
  }
  navigate(viewURL("simulation", cuisine, date.value, scenario, timeRange));
}
$("service-date").addEventListener("change", changeService);
$("service-date").addEventListener("input", controls);
$("scenario").addEventListener("change", changeService);
$("time-range").addEventListener("change", changeService);
$("menu-search").oninput = () => {
  const q = $("menu-search").value.trim().toLowerCase();
  document
    .querySelectorAll(".recipe-entry")
    .forEach((r) => (r.hidden = !r.dataset.search.includes(q)));
  document
    .querySelectorAll(".recipe-group")
    .forEach(
      (group) =>
        (group.hidden = ![...group.querySelectorAll(".recipe-entry")].some(
          (recipe) => !recipe.hidden,
        )),
    );
  $("menu-empty").hidden = !!document.querySelector(
    ".recipe-entry:not([hidden])",
  );
};

async function start(replay = false, autoplay = !replay) {
  const selected = entry;
  if (
    !selected ||
    selected.busy ||
    !selected.plan ||
    selected.plan.closed ||
    (!replay && !$("service-date").reportValidity())
  )
    return;
  if (location.pathname === "/")
    history.pushState(null, "", viewURL("simulation"));
  pause();
  selected.busy = true;
  controls();
  const version = routeVersion;
  const serviceVersion = selected.serviceVersion;
  const seed = replay
    ? selected.snapshot.config.seed
    : crypto.getRandomValues(new Uint32Array(1))[0];
  status("Preparing service…");
  let playback;
  try {
    const config = {
      calibration_id: replay ? selected.snapshot.calibration?.id : null,
      cuisine: selected.cuisine,
      service_date: selected.date,
      time_range: selected.timeRange,
      scenario: selected.scenario,
      seed,
      intervention: "auto",
    };
    let result;
    if (streamPlayback) {
      playback = openPlayback(config);
      result = await readPlayback(playback);
    } else {
      result = await request("/api/demo", config);
    }
    if (selected.serviceVersion !== serviceVersion) {
      playback?.cancel().catch(() => {});
      return;
    }
    if (playback) {
      selected.playback?.cancel().catch(() => {});
      selected.playback = playback;
    }
    selected.session = result.session_id;
    selected.local = selected.session ? localPlayback(selected.session) : null;
    selected.snapshot = result;
    if (entry === selected && location.pathname !== "/") {
      $("activity").replaceChildren();
      showMonitor(true);
      render(result);
      $("run-setup").open = false;
      status();
      playing = autoplay && page === "simulation" && version === routeVersion;
    }
  } catch (error) {
    playback?.cancel().catch(() => {});
    if (entry === selected && selected.serviceVersion === serviceVersion && location.pathname !== "/")
      status(error.message, true);
  } finally {
    if (selected.serviceVersion === serviceVersion) {
      selected.busy = false;
      controls();
      if (entry === selected && version === routeVersion && page === "simulation") {
        if (selected.snapshot && !replay && !$("run-setup").open)
          $("play").focus({ preventScroll: true });
        schedule();
      }
    }
  }
}
async function advance() {
  const selected = entry;
  if (
    !selected ||
    selected.busy ||
    !selected.snapshot ||
    (selected.snapshot.complete &&
      !selected.snapshot.pending_controls &&
      !selected.snapshot.pending_notifications)
  )
    return;
  selected.busy = true;
  const serviceVersion = selected.serviceVersion;
  controls();
  try {
    const beforeMinute = selected.snapshot.kitchen.minute;
    const frame = selected.playback
      ? await readPlayback(selected.playback)
      : await selected.local.next();
    if (selected.serviceVersion !== serviceVersion) return;
    selected.snapshot = frame;
    if (entry === selected && location.pathname !== "/") {
      render(selected.snapshot);
      if (
        selected.timeRange === "afternoon" &&
        beforeMinute < 17 * 60 &&
        selected.snapshot.kitchen.minute >= 17 * 60
      ) {
        pause();
        status(
          "Afternoon complete. Kitchen work is retained. Press Play to continue into dinner.",
        );
      }
      if (selected.snapshot.complete) status();
    }
  } catch (error) {
    if (entry === selected && selected.serviceVersion === serviceVersion && location.pathname !== "/") {
      pause();
      status(error.message, true);
    }
  } finally {
    if (selected.serviceVersion === serviceVersion) {
      selected.busy = false;
      controls();
    }
  }
}
async function tick() {
  if (!playing || page !== "simulation") return;
  const startedAt = performance.now();
  const selected = entry;
  const serviceVersion = selected.serviceVersion;
  await advance();
  if (entry === selected && selected.serviceVersion === serviceVersion)
    schedule(startedAt);
}
$("setup").onsubmit = async (event) => {
  event.preventDefault();
  await start();
};
function returnToRunMenu() {
  if (!entry) return;
  pause();
  entry.serviceVersion++;
  entry.busy = false;
  entry.playback?.cancel().catch(() => {});
  entry.playback = null;
  entry.local = null;
  entry.snapshot = null;
  entry.session = null;
  resetMonitor();
  renderPreset();
  status();
  controls();
  $("run-setup").hidden = false;
  $("run-setup").open = true;
  $("run-setup").scrollIntoView({ block: "start" });
  $("time-range").focus({ preventScroll: true });
}
$("return-to-setup").onclick = returnToRunMenu;
$("edit-run").onclick = returnToRunMenu;
$("play").onclick = () => {
  if (playing) pause();
  else {
    playing = true;
    tick();
  }
};
$("retry-updates").onclick = advance;
$("replay").onclick = () => start(true);

async function initialize() {
  try {
    const response = await fetch("/api/config");
    if (!response.ok) throw Error("The kitchen profiles could not be loaded.");
    const config = await response.json();
    profiles = config.profiles;
    streamPlayback = config.stream_playback;
    await showRoute();
  } catch (error) {
    $("load-error").textContent = error.message;
    $("load-error").hidden = false;
  }
}
initialize();

$("traffic-channel").addEventListener("change", () =>
  renderTraffic(profiles[cuisine], entry.plan),
);
$("traffic-date").addEventListener("change", () => {
  if ($("traffic-date").checkValidity())
    navigate(viewURL("traffic", cuisine, $("traffic-date").value));
});

// Keep workspace navigation independent of playback.
function selectWorkTab(name) {
  document.querySelectorAll('[data-work-tab]').forEach(button => {
    const selected = button.dataset.workTab === name;
    button.setAttribute('aria-selected', String(selected));
    button.tabIndex = selected ? 0 : -1;
  });
  document.querySelectorAll('[data-work-panel]').forEach(panel => {
    panel.classList.toggle('is-inactive', panel.dataset.workPanel !== name);
  });
}
const workTabs = [...document.querySelectorAll('[data-work-tab]')];
workTabs.forEach((button, index) => {
  button.addEventListener('click', () => selectWorkTab(button.dataset.workTab));
  button.addEventListener('keydown', event => {
    const next = event.key === 'ArrowRight' ? (index + 1) % workTabs.length
      : event.key === 'ArrowLeft' ? (index + workTabs.length - 1) % workTabs.length
      : event.key === 'Home' ? 0 : event.key === 'End' ? workTabs.length - 1 : null;
    if (next === null) return;
    event.preventDefault();
    workTabs[next].click(); workTabs[next].focus();
  });
});

workTabs.forEach(button => {
  const panels = [...document.querySelectorAll(`[data-work-panel="${button.dataset.workTab}"]`)];
  panels.forEach((panel, index) => {
    if (!panel.id) panel.id = `work-${button.dataset.workTab}-${index}`;
    panel.setAttribute('role', 'tabpanel');
    panel.setAttribute('aria-labelledby', button.id);
  });
  button.setAttribute('aria-controls', panels.map(panel => panel.id).join(' '));
});
