/* Dashboard: polls /api/dashboard. Polling only READS data; the server's
   monitoring thread is the only thing that creates readings. */
(function () {
  "use strict";
  var POLL_MS = 2000;
  var chart = null;
  var firstLoad = true;
  var thresholdLimits = { min: 1, max: 10000 };
  var $ = function (id) { return document.getElementById(id); };

  function buildChart() {
    if (typeof Chart === "undefined") {
      LiveNet.showError("Chart.js did not load. Check that static/js/vendor/chart.umd.js exists.");
      return;
    }
    var ctx = $("traffic-chart").getContext("2d");
    chart = new Chart(ctx, {
      type: "line",
      data: {
        labels: [],
        datasets: [
          { label: "Traffic (Mbps)", data: [], borderColor: "#5cc8ff", backgroundColor: "rgba(92,200,255,.12)",
            fill: true, tension: 0.3, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4,
            pointBackgroundColor: [], segment: {} },
          { label: "Threshold", data: [], borderColor: "#ffb347", borderDash: [6, 5],
            borderWidth: 1.5, pointRadius: 0, fill: false },
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        interaction: { mode: "index", intersect: false },
        scales: {
          x: { ticks: { color: "#8ba3b8", maxTicksLimit: 8, maxRotation: 0 }, grid: { color: "rgba(36,58,80,.5)" } },
          y: { beginAtZero: true, title: { display: true, text: "Mbps", color: "#8ba3b8" },
               ticks: { color: "#8ba3b8" }, grid: { color: "rgba(36,58,80,.5)" } },
        },
        plugins: { legend: { labels: { color: "#d9e6f2" } } },
      },
    });
  }

  function updateChart(series, threshold) {
    if (!chart) return;
    chart.data.labels = series.map(function (r) { return LiveNet.fmtTime(r.timestamp); });
    chart.data.datasets[0].data = series.map(function (r) { return r.traffic_mbps; });
    chart.data.datasets[0].pointRadius = series.map(function (r) { return r.status === "High Traffic" ? 4 : 0; });
    chart.data.datasets[0].pointBackgroundColor = series.map(function (r) {
      return r.status === "High Traffic" ? "#ffb347" : "#5cc8ff";
    });
    chart.data.datasets[1].data = series.map(function () { return threshold; });
    chart.update("none");
  }

  function render(d) {
    var s = d.stats, latest = d.latest;
    LiveNet.setDemoMode(d.demo_mode);
    LiveNet.setMonitorStatus(d.monitoring);
    thresholdLimits = d.threshold_limits;

    $("stat-current").textContent = latest ? LiveNet.fmt(latest.traffic_mbps) : "-";
    $("stat-current-sub").textContent = latest ? "Updated " + LiveNet.fmtTime(latest.timestamp) : "Waiting for first reading";
    $("stat-mean").textContent = LiveNet.fmt(s.mean);
    $("stat-mean-sub").textContent = "Std. deviation " + LiveNet.fmt(s.std);
    $("stat-max").textContent = LiveNet.fmt(s.max);
    $("stat-max-sub").textContent = s.peak_time ? "At " + LiveNet.fmtTime(s.peak_time) + ", lowest " + LiveNet.fmt(s.min) : "Lowest -";
    $("stat-high").textContent = s.count ? s.high_count : "-";
    $("stat-high-sub").textContent = s.count
      ? s.high_percent + "% of the last " + s.count + " readings are above " + LiveNet.fmt(d.threshold, 1) + " Mbps"
      : "Readings above the threshold";

    // threshold meter
    var isHigh = latest && latest.traffic_mbps > d.threshold;
    var pct = latest ? Math.min(100, (latest.traffic_mbps / d.threshold) * 100) : 0;
    $("meter-fill").style.width = pct + "%";
    $("meter-fill").classList.toggle("high", !!isHigh);
    $("meter-label").textContent = latest
      ? LiveNet.fmt(latest.traffic_mbps) + " of " + LiveNet.fmt(d.threshold, 1) + " Mbps (" + Math.round(pct) + "% of threshold)"
      : "No reading yet";
    var chip = $("threshold-chip");
    chip.textContent = isHigh ? "High Traffic" : "Normal";
    chip.className = "status-chip " + (isHigh ? "status-high" : "status-normal");
    if (document.activeElement !== $("threshold-input")) $("threshold-input").value = d.threshold;

    updateChart(d.series, d.threshold);
    $("chart-empty").hidden = d.series.length > 0;
    $("btn-start").disabled = d.monitoring;
    $("btn-pause").disabled = !d.monitoring;
    renderRecent(d.series.slice(-8).reverse());
  }

  function renderRecent(rows) {
    var body = $("recent-body");
    body.textContent = "";
    $("recent-empty").hidden = rows.length > 0;
    rows.forEach(function (r) {
      var tr = document.createElement("tr");
      LiveNet.cell(tr, LiveNet.fmtDateTime(r.timestamp));
      LiveNet.cell(tr, LiveNet.fmt(r.traffic_mbps), "num");
      LiveNet.cell(tr, LiveNet.statusChip(r.status));
      body.appendChild(tr);
    });
  }

  function poll() {
    LiveNet.api("/api/dashboard").then(function (d) {
      LiveNet.clearError();
      render(d);
    }).catch(function (e) {
      LiveNet.showError(e.message);
    }).then(function () {
      if (firstLoad) { firstLoad = false; $("loading").hidden = true; }
      setTimeout(poll, POLL_MS);
    });
  }

  function control(action) {
    LiveNet.api("/api/monitor/" + action, { method: "POST" }).then(function (r) {
      LiveNet.clearError();
      LiveNet.setMonitorStatus(r.monitoring);
      $("btn-start").disabled = r.monitoring;
      $("btn-pause").disabled = !r.monitoring;
    }).catch(function (e) { LiveNet.showError(e.message); });
  }

  function saveThreshold(event) {
    event.preventDefault();
    var msg = $("threshold-msg");
    var value = parseFloat($("threshold-input").value);
    if (isNaN(value) || value < thresholdLimits.min || value > thresholdLimits.max) {
      msg.className = "form-msg err";
      msg.textContent = "Enter a number between " + thresholdLimits.min + " and " + thresholdLimits.max + ".";
      return;
    }
    LiveNet.api("/api/settings", { method: "PUT", body: { threshold: value } }).then(function () {
      msg.className = "form-msg ok";
      msg.textContent = "Threshold saved.";
      $("threshold-input").blur();
      setTimeout(function () { msg.textContent = ""; }, 3000);
    }).catch(function (e) { msg.className = "form-msg err"; msg.textContent = e.message; });
  }

  document.addEventListener("DOMContentLoaded", function () {
    buildChart();
    $("btn-start").addEventListener("click", function () { control("start"); });
    $("btn-pause").addEventListener("click", function () { control("pause"); });
    $("threshold-form").addEventListener("submit", saveThreshold);
    poll();
  });
})();
