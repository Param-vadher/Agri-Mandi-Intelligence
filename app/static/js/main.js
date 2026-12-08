/* Global Shell Interactions: Sidebar, Tooltips, Icons, Logout, Language, Global Search */
document.addEventListener("DOMContentLoaded", () => {
  // Initialize Lucide icons & Tippy tooltips
  if (typeof lucide !== "undefined") {
    lucide.createIcons();
  }
  if (typeof tippy !== "undefined") {
    tippy("[data-tippy-content]", { theme: "translucent", delay: [120, 40] });
  }

  // Sidebar hover-expand / auto-minimize (desktop) & toggle button / offcanvas drawer (mobile)
  const sidebarEl = document.querySelector(".am-sidebar");
  const sidebarToggle = document.getElementById("sidebarToggleBtn");
  const mobileCloseBtn = document.getElementById("mobileSidebarCloseBtn");
  const mobileBackdrop = document.getElementById("mobileSidebarBackdrop");
  const navGroups = document.querySelectorAll(".am-nav-group");
  let sidebarPinnedOpen = localStorage.getItem("agrimandi_sidebar_pinned") === "true";

  const closeMobileSidebar = () => {
    document.body.classList.remove("sidebar-mobile-open");
  };

  const savedCollapsed = localStorage.getItem("agrimandi_sidebar_collapsed") === "true";
  if (savedCollapsed && !sidebarPinnedOpen && window.innerWidth >= 992) {
    document.body.classList.add("sidebar-collapsed");
  }

  if (sidebarEl) {
    sidebarEl.addEventListener("mouseenter", () => {
      if (window.innerWidth >= 992 && document.body.classList.contains("sidebar-collapsed")) {
        document.body.classList.add("sidebar-hover-expanded");
      }
    });
    sidebarEl.addEventListener("mouseleave", () => {
      if (window.innerWidth >= 992) {
        document.body.classList.remove("sidebar-hover-expanded");
        navGroups.forEach((grp) => grp.classList.remove("is-hover-open"));
        if (!sidebarPinnedOpen && !document.body.classList.contains("sidebar-collapsed")) {
          document.body.classList.add("sidebar-collapsed");
          localStorage.setItem("agrimandi_sidebar_collapsed", "true");
          setTimeout(() => window.dispatchEvent(new Event("resize")), 240);
        }
      }
    });
  }

  // Sidebar dropdown groups: hover-to-open on desktop, tap/click accordion on all devices
  navGroups.forEach((group) => {
    const toggleBtn = group.querySelector(".am-nav-group-toggle");
    group.addEventListener("mouseenter", () => {
      if (window.innerWidth >= 992) {
        navGroups.forEach((other) => {
          if (other !== group) other.classList.remove("is-hover-open");
        });
        group.classList.add("is-hover-open");
      }
    });
    group.addEventListener("mouseleave", () => {
      if (window.innerWidth >= 992) {
        group.classList.remove("is-hover-open");
      }
    });
    toggleBtn?.addEventListener("click", (e) => {
      e.preventDefault();
      const willOpen = !group.classList.contains("is-open");
      navGroups.forEach((other) => {
        if (other !== group) {
          other.classList.remove("is-open");
          other.querySelector(".am-nav-group-toggle")?.setAttribute("aria-expanded", "false");
        }
      });
      group.classList.toggle("is-open", willOpen);
      toggleBtn.setAttribute("aria-expanded", String(willOpen));
    });
  });

  if (sidebarToggle) {
    sidebarToggle.addEventListener("click", () => {
      if (window.innerWidth < 992) {
        document.body.classList.toggle("sidebar-mobile-open");
      } else {
        document.body.classList.remove("sidebar-hover-expanded");
        const isNowCollapsed = document.body.classList.toggle("sidebar-collapsed");
        sidebarPinnedOpen = !isNowCollapsed;
        localStorage.setItem("agrimandi_sidebar_collapsed", String(isNowCollapsed));
        localStorage.setItem("agrimandi_sidebar_pinned", String(sidebarPinnedOpen));
      }
      setTimeout(() => window.dispatchEvent(new Event("resize")), 240);
    });
  }

  mobileCloseBtn?.addEventListener("click", closeMobileSidebar);
  mobileBackdrop?.addEventListener("click", closeMobileSidebar);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeMobileSidebar();
  });

  // Global search box (desktop + mobile drawer)
  const bindSearchInput = (el) => {
    if (!el) return;
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && el.value.trim()) {
        window.location.href = `/prices?search=${encodeURIComponent(el.value.trim())}`;
      }
    });
  };
  bindSearchInput(document.getElementById("globalSearchInput"));
  bindSearchInput(document.getElementById("mobileSearchInput"));

  // Language switcher (desktop + mobile drawer)
  const bindLangSelect = (el) => {
    if (!el) return;
    el.addEventListener("change", () => {
      const lang = el.value;
      document.cookie = `agrimandi_lang=${encodeURIComponent(lang)}; path=/; max-age=31536000; SameSite=Lax`;
      window.location.reload();
    });
  };
  bindLangSelect(document.getElementById("topbarLanguageSelect"));
  bindLangSelect(document.getElementById("mobileLanguageSelect"));

  // Logout triggers
  document.querySelectorAll("[data-logout-btn]").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.preventDefault();
      try {
        await window.AgriAPI.request("/api/v1/auth/logout", { method: "POST" });
        window.location.href = "/login";
      } catch (err) {
        window.AgriAPI.toast(err.message, "error");
      }
    });
  });

  // Notification unread count badge refresh (when authenticated shell is present)
  const notifCountEl = document.getElementById("notifUnreadBadge");
  const notifMenuEl = document.getElementById("notifDropdownMenu");
  if (notifCountEl && notifMenuEl) {
    window.AgriAPI.request("/api/v1/notifications")
      .then((res) => {
        if (res.unread_count > 0) {
          notifCountEl.textContent = res.unread_count;
          notifCountEl.classList.remove("d-none");
        }
        const list = res.items.slice(0, 5);
        if (list.length === 0) {
          notifMenuEl.innerHTML = '<div class="px-3 py-2 small text-muted-am">No notifications yet.</div>';
        } else {
          notifMenuEl.innerHTML =
            list
              .map(
                (n) => `
              <a href="/notifications" class="dropdown-item py-2 border-bottom">
                <div class="d-flex justify-content-between align-items-center">
                  <strong class="small">${window.AgriAPI.escapeHtml(n.title)}</strong>
                  ${n.is_read ? "" : '<span class="badge bg-success rounded-pill">New</span>'}
                </div>
                <div class="small text-muted-am text-truncate" style="max-width:250px;">${window.AgriAPI.escapeHtml(n.message)}</div>
              </a>`
              )
              .join("") +
            '<a href="/notifications" class="dropdown-item text-center small fw-semibold text-primary py-2">View All Notifications</a>';
        }
      })
      .catch(() => {});
  }
});
