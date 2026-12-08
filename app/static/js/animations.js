/* Animations: AOS, GSAP, CountUp KPI Counters, and Scroll Progress Indicator */
document.addEventListener("DOMContentLoaded", () => {
  const reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  if (typeof AOS !== "undefined") {
    AOS.init({
      duration: reducedMotion ? 0 : 600,
      once: true,
      offset: 40,
      disable: reducedMotion,
    });
  }

  // Landing navbar scroll styling & scroll progress bar
  const progressEl = document.getElementById("scrollProgressBar");
  const landingNav = document.getElementById("landingNavbar");
  window.addEventListener(
    "scroll",
    () => {
      const scrollTop = window.scrollY || document.documentElement.scrollTop;
      if (landingNav) {
        landingNav.classList.toggle("scrolled", scrollTop > 24);
      }
      if (progressEl) {
        const docHeight = document.documentElement.scrollHeight - document.documentElement.clientHeight;
        const pct = docHeight > 0 ? Math.min(100, (scrollTop / docHeight) * 100) : 0;
        progressEl.style.width = pct + "%";
      }
    },
    { passive: true }
  );

  // Subtle GSAP hero reveal
  if (!reducedMotion && typeof gsap !== "undefined" && document.querySelector(".am-hero-animate")) {
    gsap.from(".am-hero-animate", {
      y: 18,
      opacity: 0,
      duration: 0.65,
      stagger: 0.08,
      ease: "power2.out",
      clearProps: "transform",
    });
  }

  // Subtle tactile ripple on primary buttons
  if (!reducedMotion) {
    document.addEventListener("click", (ev) => {
      const btn = ev.target.closest(".btn-primary, .btn-success");
      if (!btn || btn.disabled) return;
      const rect = btn.getBoundingClientRect();
      const size = Math.max(rect.width, rect.height);
      const circle = document.createElement("span");
      circle.className = "am-ripple";
      circle.style.width = circle.style.height = `${size}px`;
      circle.style.left = `${ev.clientX - rect.left - size / 2}px`;
      circle.style.top = `${ev.clientY - rect.top - size / 2}px`;
      btn.appendChild(circle);
      setTimeout(() => circle.remove(), 550);
    });
  }
});

window.animateKpiCounter = function (elementId, endVal, decimals = 0, suffix = "") {
  const el = document.getElementById(elementId);
  if (!el) return;
  const num = Number(endVal);
  if (Number.isNaN(num)) {
    el.textContent = "—";
    return;
  }
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduced || typeof countUp === "undefined") {
    el.textContent = num.toLocaleString("en-IN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + suffix;
    return;
  }
  const cu = new countUp.CountUp(el, num, {
    decimalPlaces: decimals,
    duration: 1.0,
    suffix,
  });
  if (!cu.error) {
    cu.start();
  } else {
    el.textContent = num.toLocaleString("en-IN") + suffix;
  }
};
