/* Settings: view and change the traffic threshold. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var limits = { min: 1, max: 10000 };

  function say(text, ok) {
    var m = $("s-msg");
    m.textContent = text;
    m.className = "form-msg " + (ok ? "ok" : "err");
  }

  function show(s) {
    limits = s.threshold_limits;
    $("s-threshold").value = s.threshold;
    $("s-limits").textContent = "Allowed range: " + limits.min + " to " + limits.max + " Mbps.";
    $("token-field").hidden = !s.admin_token_required;
    $("s-token").value = LiveNet.getToken();
    var info = $("s-info");
    info.textContent = "";
    [["Sample interval", s.sample_interval_seconds + " seconds"],
     ["Stored readings kept", s.max_stored_readings.toLocaleString()],
     ["Data source", s.demo_mode ? "Simulated (demo)" : "Measured"]].forEach(function (pair) {
      var dt = document.createElement("dt"), dd = document.createElement("dd");
      dt.textContent = pair[0]; dd.textContent = pair[1];
      info.appendChild(dt); info.appendChild(dd);
    });
    LiveNet.setDemoMode(s.demo_mode);
  }

  document.addEventListener("DOMContentLoaded", function () {
    LiveNet.refreshHealth();
    LiveNet.api("/api/settings").then(function (s) {
      show(s);
      $("loading").hidden = true;
      $("settings-form").hidden = false;
    }).catch(function (e) { $("loading").hidden = true; LiveNet.showError(e.message); });

    $("settings-form").addEventListener("submit", function (e) {
      e.preventDefault();
      var value = parseFloat($("s-threshold").value);
      if (isNaN(value) || value < limits.min || value > limits.max) {
        say("Enter a number between " + limits.min + " and " + limits.max + ".", false);
        return;
      }
      if (!$("token-field").hidden) LiveNet.setToken($("s-token").value);
      LiveNet.api("/api/settings", { method: "PUT", body: { threshold: value } })
        .then(function (s) { show(s); say(s.message, true); LiveNet.clearError(); })
        .catch(function (err) { say(err.message, false); });
    });
  });
})();
