/* Reports: NumPy statistics for a chosen period + highest readings. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };

  function range() {
    return { start: LiveNet.localToUtc($("r-start").value), end: LiveNet.localToUtc($("r-end").value) };
  }
  function query(extra) {
    var r = range(), p = new URLSearchParams(extra || {});
    if (r.start) p.set("start", r.start);
    if (r.end) p.set("end", r.end);
    return p.toString();
  }

  function build() {
    var r = range();
    if (r.start && r.end && r.start > r.end) {
      LiveNet.showError("The From time must be earlier than the To time.");
      return;
    }
    $("loading").hidden = false;
    $("report-grid").hidden = true;
    $("report-empty").hidden = true;
    $("top-card").hidden = true;
    $("export-link").href = "/api/export" + (query() ? "?" + query() : "");

    var statsReq = LiveNet.api("/api/dashboard" + (query() ? "?" + query() : ""));
    var topReq = LiveNet.api("/api/history?" + query({ status: "High Traffic", sort: "traffic_desc", per_page: 10 }));
    Promise.all([statsReq, topReq]).then(function (res) {
      LiveNet.clearError();
      var s = res[0].stats, top = res[1].items;
      LiveNet.setDemoMode(res[0].demo_mode);
      LiveNet.setMonitorStatus(res[0].monitoring);
      $("loading").hidden = true;
      if (!s.count) { $("report-empty").hidden = false; return; }
      $("rp-count").textContent = s.count;
      $("rp-mean").textContent = LiveNet.fmt(s.mean) + " Mbps";
      $("rp-max").textContent = LiveNet.fmt(s.max) + " Mbps";
      $("rp-min").textContent = LiveNet.fmt(s.min) + " Mbps";
      $("rp-std").textContent = LiveNet.fmt(s.std) + " Mbps";
      $("rp-peak").textContent = LiveNet.fmtDateTime(s.peak_time);
      $("rp-threshold").textContent = LiveNet.fmt(s.threshold, 1) + " Mbps";
      $("rp-high").textContent = s.high_count + " (" + s.high_percent + "%)";
      $("report-grid").hidden = false;

      var body = $("top-body");
      body.textContent = "";
      top.forEach(function (row) {
        var tr = document.createElement("tr");
        LiveNet.cell(tr, LiveNet.fmtDateTime(row.timestamp));
        LiveNet.cell(tr, LiveNet.fmt(row.traffic_mbps), "num");
        LiveNet.cell(tr, LiveNet.statusChip(row.status));
        body.appendChild(tr);
      });
      $("top-card").hidden = top.length === 0;
    }).catch(function (e) {
      $("loading").hidden = true;
      LiveNet.showError(e.message);
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-range]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var now = new Date();
        $("r-end").value = LiveNet.toLocalInput(now);
        $("r-start").value = LiveNet.toLocalInput(new Date(now.getTime() - btn.dataset.range * 3600000));
        build();
      });
    });
    $("r-all").addEventListener("click", function () { $("r-start").value = ""; $("r-end").value = ""; build(); });
    $("report-form").addEventListener("submit", function (e) { e.preventDefault(); build(); });
    build();
  });
})();
