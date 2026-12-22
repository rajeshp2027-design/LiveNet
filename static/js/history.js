/* Traffic History: filters, pagination, CSV link. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var state = { page: 1, pages: 1 };

  function params(includePaging) {
    var p = new URLSearchParams();
    var search = $("f-search").value.trim();
    if (search) p.set("search", search);
    if ($("f-status").value) p.set("status", $("f-status").value);
    var start = LiveNet.localToUtc($("f-start").value);
    var end = LiveNet.localToUtc($("f-end").value);
    if (start) p.set("start", start);
    if (end) p.set("end", end);
    if (includePaging) {
      p.set("page", state.page);
      p.set("per_page", $("f-per").value);
    }
    return p;
  }

  function updateExportLink() {
    var q = params(false).toString();
    $("export-link").href = "/api/export" + (q ? "?" + q : "");
  }

  function render(d) {
    var body = $("history-body");
    body.textContent = "";
    d.items.forEach(function (r) {
      var tr = document.createElement("tr");
      LiveNet.cell(tr, LiveNet.fmtDateTime(r.timestamp));
      LiveNet.cell(tr, LiveNet.fmt(r.traffic_mbps), "num");
      LiveNet.cell(tr, LiveNet.statusChip(r.status));
      LiveNet.cell(tr, r.simulated ? "Simulated" : "Measured");
      body.appendChild(tr);
    });
    state.pages = d.pages;
    $("history-empty").hidden = d.items.length > 0;
    $("pager-info").textContent = d.total
      ? "Page " + d.page + " of " + d.pages + " (" + d.total + " readings)"
      : "0 readings";
    $("prev").disabled = d.page <= 1;
    $("next").disabled = d.page >= d.pages;
    LiveLoading(false);
  }

  function LiveLoading(on) { $("loading").hidden = !on; }

  function load() {
    LiveLoading(true);
    updateExportLink();
    LiveNet.api("/api/history?" + params(true).toString()).then(function (d) {
      LiveNet.clearError();
      render(d);
      LiveNet.setDemoMode(d.demo_mode);
    }).catch(function (e) {
      LiveLoading(false);
      LiveNet.showError(e.message);
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    LiveNet.refreshHealth();
    $("filter-form").addEventListener("submit", function (e) {
      e.preventDefault();
      if ($("f-start").value && $("f-end").value && $("f-start").value > $("f-end").value) {
        LiveNet.showError("The From time must be earlier than the To time.");
        return;
      }
      state.page = 1; load();
    });
    $("f-reset").addEventListener("click", function () {
      $("filter-form").reset(); state.page = 1; load();
    });
    $("prev").addEventListener("click", function () { if (state.page > 1) { state.page--; load(); } });
    $("next").addEventListener("click", function () { if (state.page < state.pages) { state.page++; load(); } });
    $("f-per").addEventListener("change", function () { state.page = 1; load(); });
    $("f-status").addEventListener("change", function () { state.page = 1; load(); });
    load();
  });
})();
