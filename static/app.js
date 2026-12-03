const state = {
  selectedIntersection: "I1",
  latestData: null,
  map: null,
  nodeMarkers: {},
  edgeLines: [],
  routeLines: [],
  ambulanceMarkers: {},
  liveChart: null,
  benchChart: null,
  populatedSelects: false,
};

// Tab switching
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    if (btn.dataset.tab === "live" && state.map) {
      setTimeout(() => state.map.invalidateSize(), 150);
    }
    if (btn.dataset.tab === "benchmark" && !state.benchChart) {
      loadBenchmark();
    }
  });
});

function initMap() {
  state.map = L.map("map").setView([28.887, 76.613], 14);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap contributors",
    maxZoom: 19,
  }).addTo(state.map);
}

function initCharts() {
  const liveCtx = document.getElementById("liveTrendChart").getContext("2d");
  state.liveChart = new Chart(liveCtx, {
    type: "line",
    data: {
      labels: [],
      datasets: [
        {
          label: "Avg Wait Time (s)",
          data: [],
          borderColor: "#3b82f6",
          backgroundColor: "rgba(59,130,246,0.15)",
          tension: 0.3,
          fill: true,
        },
        {
          label: "Avg Queue (vehicles)",
          data: [],
          borderColor: "#f59e0b",
          tension: 0.3,
        },
      ],
    },
    options: {
      animation: false,
      plugins: { legend: { labels: { color: "#cbd5e1" } } },
      scales: {
        x: { ticks: { color: "#94a3b8" }, grid: { color: "#1e293b" } },
        y: { ticks: { color: "#94a3b8" }, grid: { color: "#334155" } },
      },
    },
  });
}

function getCongestionColor(pcu) {
  if (pcu < 18) return "#22c55e";
  if (pcu < 35) return "#f59e0b";
  return "#ef4444";
}

function renderState(data) {
  state.latestData = data;

  // KPIs
  document.getElementById("kpiWait").textContent = `${data.metrics.avg_wait_time_s} s`;
  document.getElementById("kpiQueue").textContent = data.metrics.avg_queue_length;
  document.getElementById("kpiPcu").textContent = data.metrics.total_network_pcu;
  document.getElementById("kpiCleared").textContent = data.metrics.total_cleared_vehicles;
  document.getElementById("kpiPreempt").textContent = data.metrics.preempted_intersections;

  document.getElementById("congestionSelect").value = data.congestion_level;
  document.getElementById("toggleSimBtn").textContent = data.running ? "Pause" : "Resume";

  if (!state.populatedSelects) {
    const orig = document.getElementById("originSelect");
    const dest = document.getElementById("destSelect");
    data.intersections.forEach((ix) => {
      orig.add(new Option(`${ix.id} - ${ix.name}`, ix.id));
      dest.add(new Option(`${ix.id} - ${ix.name}`, ix.id));
    });
    orig.value = "I1";
    dest.value = "I9";
    state.populatedSelects = true;
  }

  // Render edges
  state.edgeLines.forEach((l) => state.map.removeLayer(l));
  state.edgeLines = [];
  data.edges.forEach((e) => {
    const color = e.congestion < 0.5 ? "#22c55e" : e.congestion < 1.2 ? "#f59e0b" : "#ef4444";
    const line = L.polyline(e.coords, { color, weight: 4, opacity: 0.65 }).addTo(state.map);
    state.edgeLines.push(line);
  });

  // Render intersections
  data.intersections.forEach((ix) => {
    const isPreempted = Boolean(ix.preempted_by);
    const fill = isPreempted ? "#06b6d4" : getCongestionColor(ix.total_pcu);
    const radius = isPreempted ? 12 : 9;

    if (!state.nodeMarkers[ix.id]) {
      const marker = L.circleMarker([ix.lat, ix.lon], {
        radius,
        color: "#ffffff",
        weight: 2,
        fillColor: fill,
        fillOpacity: 0.92,
      }).addTo(state.map);
      marker.on("click", () => {
        state.selectedIntersection = ix.id;
        renderSelectedIntersection(ix);
      });
      state.nodeMarkers[ix.id] = marker;
    } else {
      state.nodeMarkers[ix.id].setStyle({ fillColor: fill, radius });
    }
    state.nodeMarkers[ix.id].bindTooltip(
      `<b>${ix.id}: ${ix.name}</b><br/>Active: ${ix.active_lane} (${ix.phase_state} ${ix.remaining_time}s)<br/>Queue: ${ix.total_queue} | PCU: ${ix.total_pcu}`,
      { direction: "top" }
    );

    if (ix.id === state.selectedIntersection) {
      renderSelectedIntersection(ix);
    }
  });

  // Render emergency routes & markers
  state.routeLines.forEach((l) => state.map.removeLayer(l));
  state.routeLines = [];
  Object.values(state.ambulanceMarkers).forEach((m) => state.map.removeLayer(m));
  state.ambulanceMarkers = {};

  const emgBox = document.getElementById("emergencyStatusBox");
  if (data.emergencies.length === 0) {
    emgBox.className = "emergency-box empty";
    emgBox.textContent = "No active emergency vehicles.";
  } else {
    emgBox.className = "emergency-box active";
    emgBox.innerHTML = data.emergencies
      .map(
        (ev) => `
      <div>
        <strong>${ev.id} (${ev.type.toUpperCase()})</strong> — <span class="good">${ev.status}</span><br/>
        Algorithm: <b>${ev.algorithm.toUpperCase()}</b> | Route: ${ev.route.join(" → ")}<br/>
        Distance: ${ev.total_distance_m} m | Elapsed: ${ev.elapsed_s} s<br/>
        Green Corridor: ${ev.preempted_intersections.length ? ev.preempted_intersections.join(", ") : "Cleared / Standby"}
      </div>`
      )
      .join("<hr style='border-color:#334155;margin:6px 0'/>");

    data.emergencies.forEach((ev) => {
      const routeLine = L.polyline(ev.route_coords, {
        color: "#06b6d4",
        weight: 6,
        dashArray: "8, 6",
        opacity: 0.9,
      }).addTo(state.map);
      state.routeLines.push(routeLine);

      const icon = L.divIcon({
        html: `<div style="font-size:22px;transform:translate(-5px,-8px)">${ev.type === "fire_truck" ? "🚒" : "🚑"}</div>`,
        className: "emg-icon",
      });
      const m = L.marker([ev.lat, ev.lon], { icon }).addTo(state.map);
      state.ambulanceMarkers[ev.id] = m;
    });
  }

  // Update live chart
  if (state.liveChart && data.history.length) {
    state.liveChart.data.labels = data.history.map((h) => `t=${h.t}s`);
    state.liveChart.data.datasets[0].data = data.history.map((h) => h.avg_wait_s);
    state.liveChart.data.datasets[1].data = data.history.map((h) => h.avg_queue);
    state.liveChart.update("none");
  }
}

function renderSelectedIntersection(ix) {
  document.getElementById("selectedJunctionTitle").textContent = `${ix.id}: ${ix.name}`;
  const badge = document.getElementById("junctionModeBadge");
  if (ix.preempted_by) {
    badge.textContent = `PREEMPTED (${ix.preempted_by})`;
    badge.className = "badge preempt";
  } else if (ix.manual_override_lane) {
    badge.textContent = `MANUAL (${ix.manual_override_lane})`;
    badge.className = "badge";
  } else {
    badge.textContent = `ADAPTIVE (${ix.remaining_time}s)`;
    badge.className = "badge";
  }

  const names = { N: "North", S: "South", E: "East", W: "West" };
  document.getElementById("laneGrid").innerHTML = ["N", "S", "E", "W"]
    .map((l) => {
      const st = ix.lanes[l];
      const timerTxt = ix.active_lane === l ? ` • ${ix.remaining_time}s` : "";
      return `
      <div class="lane-card">
        <div class="lane-head">
          <span>${names[l]} (${l})${timerTxt}</span>
          <span class="signal-bulb ${st.signal}"></span>
        </div>
        <div>Queue: <b>${st.queue_vehicles}</b> | PCU: <b>${st.pcu}</b></div>
        <div style="color:#94a3b8;font-size:0.74rem">Wait: ${st.wait_time}s</div>
      </div>`;
    })
    .join("");
}

// Controls
document.getElementById("congestionSelect").addEventListener("change", async (e) => {
  await fetch("/api/simulation/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ congestion_level: e.target.value }),
  });
});

document.getElementById("toggleSimBtn").addEventListener("click", async () => {
  const running = !(state.latestData?.running ?? true);
  await fetch("/api/simulation/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ running }),
  });
});

document.getElementById("dispatchBtn").addEventListener("click", async () => {
  await fetch("/api/emergency/dispatch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      origin_id: document.getElementById("originSelect").value,
      destination_id: document.getElementById("destSelect").value,
      vehicle_type: document.getElementById("vehicleTypeSelect").value,
      algorithm: document.getElementById("algoSelect").value,
    }),
  });
});

document.getElementById("clearEmgBtn").addEventListener("click", async () => {
  await fetch("/api/emergency/clear", { method: "POST" });
});

document.querySelectorAll("[data-override]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const val = btn.dataset.override;
    await fetch("/api/signal/override", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        intersection_id: state.selectedIntersection,
        lane: val === "AUTO" ? null : val,
      }),
    });
  });
});

// Vision Analyzer
document.getElementById("analyzeBtn").addEventListener("click", async () => {
  const file = document.getElementById("mediaInput").files[0];
  if (!file) {
    alert("Please select a traffic image or video first.");
    return;
  }
  const loader = document.getElementById("visionLoader");
  loader.classList.remove("hidden");

  const form = new FormData();
  form.append("file", file);

  try {
    const res = await fetch("/api/vision/analyze", { method: "POST", body: form });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Analysis failed");

    const img = document.getElementById("annotatedPreview");
    img.src = data.annotated_image_base64;
    img.classList.remove("hidden");
    document.getElementById("previewPlaceholder").classList.add("hidden");

    const rows = ["N", "S", "E", "W"]
      .map((l) => {
        const c = data.lane_counts[l];
        return `<tr>
          <td><b>${l}</b></td>
          <td>${c.car}</td><td>${c.motorcycle}</td><td>${c.bus}</td><td>${c.truck}</td>
          <td><b>${data.lane_pcus[l]}</b></td>
          <td class="good">${data.recommended_green_times[l]} s</td>
        </tr>`;
      })
      .join("");

    document.getElementById("visionSummary").innerHTML = `
      <p class="helper-text">Model: <b>${data.model}</b> | Total Vehicles Detected: <b>${data.total_vehicles}</b></p>
      <table>
        <thead>
          <tr><th>Lane</th><th>Car</th><th>Moto</th><th>Bus</th><th>Truck</th><th>PCU</th><th>Green Time</th></tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>`;
  } catch (err) {
    alert(err.message);
  } finally {
    loader.classList.add("hidden");
  }
});

// Benchmark
async function loadBenchmark() {
  const res = await fetch("/api/benchmark");
  const data = await res.json();
  const labels = ["Low Traffic", "Medium Traffic", "Peak Traffic"];
  const keys = ["low", "medium", "peak"];

  const ctx = document.getElementById("benchmarkChart").getContext("2d");
  if (state.benchChart) state.benchChart.destroy();
  state.benchChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Fixed-Timer Wait (s)",
          data: keys.map((k) => data[k].fixed.avg_wait_s),
          backgroundColor: "#ef4444",
        },
        {
          label: "Adaptive PCU Wait (s)",
          data: keys.map((k) => data[k].adaptive.avg_wait_s),
          backgroundColor: "#22c55e",
        },
      ],
    },
    options: {
      plugins: { legend: { labels: { color: "#cbd5e1" } } },
      scales: {
        x: { ticks: { color: "#94a3b8" } },
        y: { ticks: { color: "#94a3b8" }, grid: { color: "#334155" } },
      },
    },
  });

  document.getElementById("benchmarkTableWrap").innerHTML = `
    <table>
      <thead>
        <tr>
          <th>Scenario</th><th>Fixed Wait</th><th>Adaptive Wait</th><th>Wait Reduction</th><th>Emergency Transit Reduction</th>
        </tr>
      </thead>
      <tbody>
        ${keys
          .map(
            (k) => `<tr>
          <td><b>${k.toUpperCase()}</b></td>
          <td>${data[k].fixed.avg_wait_s} s</td>
          <td>${data[k].adaptive.avg_wait_s} s</td>
          <td class="good">-${data[k].wait_reduction_pct}%</td>
          <td class="good">-${data[k].emergency_transit_reduction_pct}%</td>
        </tr>`
          )
          .join("")}
      </tbody>
    </table>`;
}

document.getElementById("runBenchBtn").addEventListener("click", loadBenchmark);

function connectWS() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/live`);
  const pill = document.getElementById("wsStatus");

  ws.onopen = () => {
    pill.textContent = "● Live";
    pill.className = "status-pill online";
  };
  ws.onmessage = (evt) => {
    renderState(JSON.parse(evt.data));
  };
  ws.onclose = () => {
    pill.textContent = "● Reconnecting";
    pill.className = "status-pill offline";
    setTimeout(connectWS, 2000);
  };
}

initMap();
initCharts();
connectWS();
