/* Shared helpers: API calls, formatting, header status. */
(function () {
  "use strict";
  var LiveNet = (window.LiveNet = {});
  var TOKEN_KEY = "livenet_admin_token";

  LiveNet.getToken = function () {
    try { return sessionStorage.getItem(TOKEN_KEY) || ""; } catch (e) { return ""; }
  };
  LiveNet.setToken = function (value) {
    try { sessionStorage.setItem(TOKEN_KEY, value); } catch (e) { /* ignore */ }
  };

  /* fetch JSON; throws Error with a readable message on failure */
  LiveNet.api = function (path, options) {
    options = options || {};
    var headers = { Accept: "application/json" };
    if (options.body) headers["Content-Type"] = "application/json";
    var token = LiveNet.getToken();
    if (token) headers["X-Admin-Token"] = token;
    return fetch(path, {
      method: options.method || "GET",
      headers: headers,
      body: options.body ? JSON.stringify(options.body) : undefined,
    }).then(function (res) {
      return res.text().then(function (text) {
        var data = null;
        try { data = text ? JSON.parse(text) : null; } catch (e) { /* not JSON */ }
        if (!res.ok) {
          throw new Error((data && data.error) || "Request failed (" + res.status + ").");
        }
        return data;
      });
    }, function () {
      throw new Error("Cannot reach the LiveNet server. Is it still running?");
    });
  };

  LiveNet.showError = function (message) {
    var box = document.getElementById("error-banner");
    box.textContent = message;
    box.hidden = false;
    LiveNet.setMonitorStatus("error");
  };
  LiveNet.clearError = function () {
    document.getElementById("error-banner").hidden = true;
  };

  /* state: true (active), false (paused), or "error" */
  LiveNet.setMonitorStatus = function (state) {
    var pill = document.getElementById("monitor-pill");
    var text = document.getElementById("monitor-text");
    pill.className = "pill";
    if (state === "error") { pill.classList.add("pill-error"); text.textContent = "Server unreachable"; }
    else if (state) { pill.classList.add("pill-active"); text.textContent = "Monitoring active"; }
    else { pill.classList.add("pill-paused"); text.textContent = "Monitoring paused"; }
  };
  LiveNet.setDemoMode = function (on) {
    document.getElementById("demo-badge").hidden = !on;
  };

  LiveNet.fmt = function (value, digits) {
    return value === null || value === undefined ? "-" : Number(value).toFixed(digits === undefined ? 2 : digits);
  };
  LiveNet.fmtDateTime = function (iso) {
    if (!iso) return "-";
    var d = new Date(iso);
    return isNaN(d) ? iso : d.toLocaleString();
  };
  LiveNet.fmtTime = function (iso) {
    var d = new Date(iso);
    return isNaN(d) ? iso : d.toLocaleTimeString();
  };

  /* datetime-local value (local time) -> UTC ISO string, or "" */
  LiveNet.localToUtc = function (value) {
    if (!value) return "";
    var d = new Date(value);
    return isNaN(d) ? "" : d.toISOString();
  };
  LiveNet.toLocalInput = function (date) {
    var p = function (n) { return String(n).padStart(2, "0"); };
    return date.getFullYear() + "-" + p(date.getMonth() + 1) + "-" + p(date.getDate()) +
      "T" + p(date.getHours()) + ":" + p(date.getMinutes());
  };

  LiveNet.statusChip = function (status) {
    var span = document.createElement("span");
    var high = status === "High Traffic";
    span.className = "status-chip " + (high ? "status-high" : "status-normal");
    span.textContent = status;
    return span;
  };

  LiveNet.cell = function (row, text, className) {
    var td = document.createElement("td");
    if (className) td.className = className;
    if (text instanceof Node) td.appendChild(text); else td.textContent = text;
    row.appendChild(td);
    return td;
  };

  /* header: demo badge + monitoring state on every page */
  LiveNet.refreshHealth = function () {
    return LiveNet.api("/api/health").then(function (h) {
      LiveNet.setDemoMode(h.demo_mode);
      LiveNet.setMonitorStatus(h.monitoring);
      LiveNet.clearError();
    }).catch(function (e) { LiveNet.showError(e.message); });
  };
})();
