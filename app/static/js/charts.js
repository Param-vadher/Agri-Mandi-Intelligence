/* Plotly.js Responsive Chart Helpers with Light/Dark Theme Synchronization */
window.AgriCharts = (function () {
  function getLayoutTheme() {
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    return {
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font: {
        family: 'Inter, "Segoe UI", system-ui, sans-serif',
        color: isDark ? "#F1F5F9" : "#0F172A",
        size: 12,
      },
      xaxis: {
        gridcolor: isDark ? "#263549" : "#E2E8F0",
        zerolinecolor: isDark ? "#263549" : "#E2E8F0",
      },
      yaxis: {
        gridcolor: isDark ? "#263549" : "#E2E8F0",
        zerolinecolor: isDark ? "#263549" : "#E2E8F0",
      },
      margin: { t: 28, r: 18, b: 42, l: 54 },
      hovermode: "closest",
    };
  }

  function render(elementId, traces, extraLayout = {}) {
    const el = document.getElementById(elementId);
    if (!el || typeof Plotly === "undefined") return;
    const base = getLayoutTheme();
    const layout = {
      ...base,
      ...extraLayout,
      xaxis: { ...base.xaxis, ...(extraLayout.xaxis || {}) },
      yaxis: { ...base.yaxis, ...(extraLayout.yaxis || {}) },
      margin: { ...base.margin, ...(extraLayout.margin || {}) },
    };
    Plotly.newPlot(el, traces, layout, {
      responsive: true,
      displaylogo: false,
      modeBarButtonsToRemove: ["lasso2d", "select2d"],
    });
  }

  window.addEventListener("agrimandi:theme-changed", () => {
    if (typeof Plotly === "undefined") return;
    const theme = getLayoutTheme();
    document.querySelectorAll(".js-plotly-plot").forEach((plotEl) => {
      Plotly.relayout(plotEl, {
        "font.color": theme.font.color,
        "xaxis.gridcolor": theme.xaxis.gridcolor,
        "yaxis.gridcolor": theme.yaxis.gridcolor,
      });
    });
  });

  return { render, getLayoutTheme };
})();
