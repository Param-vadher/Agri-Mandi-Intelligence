/* Fetch API Client with Automatic CSRF Header, Error Handling, and Toastify Feedback */
window.AgriAPI = (function () {
  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
    return match ? decodeURIComponent(match[2]) : "";
  }

  function toast(message, type = "info") {
    const bgMap = {
      success: "linear-gradient(135deg, #15803D, #22C55E)",
      error: "linear-gradient(135deg, #B91C1C, #EF4444)",
      warning: "linear-gradient(135deg, #B45309, #F59E0B)",
      info: "linear-gradient(135deg, #0D1726, #1E293B)",
    };
    if (typeof Toastify !== "undefined") {
      Toastify({
        text: message,
        duration: 3400,
        gravity: "top",
        position: "right",
        stopOnFocus: true,
        style: {
          background: bgMap[type] || bgMap.info,
          borderRadius: "10px",
          fontWeight: "500",
          fontSize: "0.88rem",
        },
      }).showToast();
    }
  }

  async function request(url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = new Headers(options.headers || {});
    const isFormData = options.body instanceof FormData;

    if (!isFormData && options.body && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
      const csrf = getCookie("agrimandi_csrf");
      if (csrf) {
        headers.set("X-CSRF-Token", csrf);
      }
    }

    const resp = await fetch(url, {
      credentials: "same-origin",
      ...options,
      method,
      headers,
    });

    const contentType = resp.headers.get("content-type") || "";
    const payload = contentType.includes("application/json") ? await resp.json() : await resp.text();
    if (!resp.ok) {
      const errMsg =
        (payload && payload.detail) ||
        (typeof payload === "string" && payload) ||
        `Request failed (${resp.status})`;
      throw new Error(errMsg);
    }
    return payload;
  }

  function formatINR(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
    return "₹" + Number(val).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  return { request, toast, formatINR, escapeHtml, getCookie };
})();
