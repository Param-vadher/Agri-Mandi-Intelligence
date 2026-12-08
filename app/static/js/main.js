/* Global Shell Interactions: Sidebar, Tooltips, Icons, Logout, Language, Global Search */
document.addEventListener("DOMContentLoaded", () => {
  // Initialize Lucide icons & Tippy tooltips
  if (typeof lucide !== "undefined") {
    lucide.createIcons();
  }
  if (typeof tippy !== "undefined") {
    tippy("[data-tippy-content]", { theme: "translucent", delay: [120, 40] });
  }

  // Sidebar collapse (desktop) & offcanvas drawer (mobile)
  const sidebarToggle = document.getElementById("sidebarToggleBtn");
  if (sidebarToggle) {
    const savedCollapsed = localStorage.getItem("agrimandi_sidebar_collapsed") === "true";
    if (savedCollapsed && window.innerWidth >= 992) {
      document.body.classList.add("sidebar-collapsed");
    }
    sidebarToggle.addEventListener("click", () => {
      if (window.innerWidth < 992) {
        document.body.classList.toggle("sidebar-mobile-open");
      } else {
        document.body.classList.toggle("sidebar-collapsed");
        localStorage.setItem(
          "agrimandi_sidebar_collapsed",
          document.body.classList.contains("sidebar-collapsed")
        );
      }
      setTimeout(() => window.dispatchEvent(new Event("resize")), 240);
    });
  }

  const mobileBackdrop = document.getElementById("mobileSidebarBackdrop");
  if (mobileBackdrop) {
    mobileBackdrop.addEventListener("click", () => {
      document.body.classList.remove("sidebar-mobile-open");
    });
  }

  // Global search box
  const globalSearch = document.getElementById("globalSearchInput");
  if (globalSearch) {
    globalSearch.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && globalSearch.value.trim()) {
        window.location.href = `/prices?search=${encodeURIComponent(globalSearch.value.trim())}`;
      }
    });
  }

  // Language switcher
  const langSelect = document.getElementById("topbarLanguageSelect");
  if (langSelect) {
    langSelect.addEventListener("change", () => {
      const lang = langSelect.value;
      document.cookie = `agrimandi_lang=${encodeURIComponent(lang)}; path=/; max-age=31536000; SameSite=Lax`;
      window.location.reload();
    });
  }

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
