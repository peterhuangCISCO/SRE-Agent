(function () {
  "use strict";

  function buildSrc() {
    var parts = window.location.pathname.split("/").filter(Boolean);
    var locale = parts.length > 0 ? parts[0] : "en-US";
    return "/" + locale + "/static/app/sre_agent/index.html?v=9";
  }

  function injectIframe(root) {
    if (root.querySelector("iframe.sre-agent-frame")) {
      return;
    }
    root.innerHTML = "";
    var iframe = document.createElement("iframe");
    iframe.className = "sre-agent-frame";
    iframe.src = buildSrc();
    iframe.setAttribute("frameborder", "0");
    iframe.style.width = "100%";
    iframe.style.height = "82vh";
    iframe.style.border = "0";
    iframe.style.background = "#fff";
    root.appendChild(iframe);
  }

  function start() {
    var attempts = 0;
    var timer = setInterval(function () {
      attempts += 1;
      var root = document.getElementById("sre-agent-root");
      if (root) {
        injectIframe(root);
        clearInterval(timer);
      } else if (attempts > 60) {
        clearInterval(timer);
      }
    }, 200);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
