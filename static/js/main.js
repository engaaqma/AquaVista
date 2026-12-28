/* main.js -- shared interactive behavior across all pages. */
document.addEventListener("DOMContentLoaded", () => {
  initLanguage();
  initTheme();

  // Language switcher
  const langBtn = document.getElementById("langSwitch");
  if (langBtn) {
    langBtn.addEventListener("click", () => {
      const current = document.getElementById("html-root").getAttribute("lang");
      applyLanguage(current === "ar" ? "en" : "ar");
    });
  }

  // Mobile off-canvas sidebar menu
  const hamburger = document.getElementById("hamburger");
  const navLinks = document.getElementById("navLinks");
  const navClose = document.getElementById("navClose");
  const navBackdrop = document.getElementById("navBackdrop");

  function openMobileNav() {
    if (!navLinks) return;
    navLinks.classList.add("open");
    if (hamburger) { hamburger.classList.add("active"); hamburger.setAttribute("aria-expanded", "true"); }
    if (navBackdrop) navBackdrop.classList.add("open");
    document.body.classList.add("nav-open");
    // Focus management (spec sec. 33): move focus into the panel, onto
    // its close button so keyboard/screen-reader users land somewhere
    // meaningful instead of staying on the now-hidden hamburger.
    if (navClose) navClose.focus();
  }
  function closeMobileNav() {
    if (!navLinks) return;
    const wasOpen = navLinks.classList.contains("open");
    navLinks.classList.remove("open");
    if (hamburger) { hamburger.classList.remove("active"); hamburger.setAttribute("aria-expanded", "false"); }
    if (navBackdrop) navBackdrop.classList.remove("open");
    document.body.classList.remove("nav-open");
    // Return focus to the trigger that opened the panel (spec sec. 33).
    if (wasOpen && hamburger) hamburger.focus();
  }

  if (hamburger && navLinks) {
    hamburger.addEventListener("click", () => {
      if (navLinks.classList.contains("open")) closeMobileNav();
      else openMobileNav();
    });
  }
  if (navClose) navClose.addEventListener("click", closeMobileNav);
  if (navBackdrop) navBackdrop.addEventListener("click", closeMobileNav);
  if (navLinks) {
    navLinks.querySelectorAll("a").forEach((link) => link.addEventListener("click", closeMobileNav));
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeMobileNav();
  });

  // Close the sidebar when the user clicks anywhere outside the panel.
  // This intentionally includes the navbar/controls as well: once the
  // menu is open, a click anywhere that is not inside the sidebar closes it.
  document.addEventListener("click", (e) => {
    if (!navLinks || !navLinks.classList.contains("open")) return;
    // The hamburger is the toggle itself; let its click handler finish
    // without immediately reopening/closing the panel via this listener.
    if (hamburger && (e.target === hamburger || hamburger.contains(e.target))) return;
    if (navLinks.contains(e.target)) return;
    closeMobileNav();
  });

  // Navbar shadow on scroll
  const navbar = document.getElementById("navbar");
  if (navbar) {
    window.addEventListener("scroll", () => {
      navbar.classList.toggle("scrolled", window.scrollY > 20);
    });
  }

  // Keep --navbar-h in sync with the navbar's real rendered height.
  // The navbar's CSS height is now a min-height, not a fixed value, so
  // if its content ever needs more than one row (a very long language
  // label, an extra nav link, unusual zoom/font settings, etc.) it
  // grows instead of overflowing its box. Everything that offsets
  // itself below the navbar (hero padding, flash messages, the weekly
  // banner) reads this same --navbar-h variable, so it always gets
  // pushed down by exactly however tall the navbar actually is --
  // never hidden behind it.
  if (navbar) {
    const syncNavbarHeight = () => {
      document.documentElement.style.setProperty("--navbar-h", navbar.offsetHeight + "px");
    };
    syncNavbarHeight();
    window.addEventListener("resize", syncNavbarHeight);
    window.addEventListener("load", syncNavbarHeight);
    if (window.ResizeObserver) {
      new ResizeObserver(syncNavbarHeight).observe(navbar);
    }
  }

  // Scroll reveal animations (respects prefers-reduced-motion)
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const revealEls = document.querySelectorAll(".reveal");
  if (reduceMotion) {
    revealEls.forEach((el) => el.classList.add("revealed"));
  } else if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("revealed");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.15 }
    );
    revealEls.forEach((el) => observer.observe(el));
  } else {
    revealEls.forEach((el) => el.classList.add("revealed"));
  }

  // Animated stat counters
  const counters = document.querySelectorAll("[data-counter]");
  if (counters.length && !reduceMotion && "IntersectionObserver" in window) {
    const counterObserver = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          const el = entry.target;
          const target = parseInt(el.getAttribute("data-counter"), 10);
          let current = 0;
          const step = Math.max(1, Math.ceil(target / 60));
          const tick = () => {
            current = Math.min(target, current + step);
            el.textContent = current.toLocaleString();
            if (current < target) requestAnimationFrame(tick);
          };
          tick();
          counterObserver.unobserve(el);
        });
      },
      { threshold: 0.4 }
    );
    counters.forEach((el) => counterObserver.observe(el));
  } else {
    counters.forEach((el) => (el.textContent = el.getAttribute("data-counter")));
  }

  // Gallery filter
  const filterBtns = document.querySelectorAll(".filter-btn");
  const galleryItems = document.querySelectorAll(".gallery-item, .attraction-card");
  filterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      filterBtns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const filter = btn.getAttribute("data-filter");
      galleryItems.forEach((item) => {
        const category = item.getAttribute("data-category");
        const show = filter === "all" || filter === category;
        item.style.display = show ? "" : "none";
      });
    });
  });

  // Lightbox for gallery images
  const lightbox = document.getElementById("lightbox");
  const lightboxImg = document.getElementById("lightboxImg");
  const lightboxClose = document.getElementById("lightboxClose");
  let lightboxTrigger = null;

  function openLightbox(img) {
    if (!lightbox || !lightboxImg) return;
    lightboxTrigger = img;
    lightboxImg.src = img.src;
    lightboxImg.alt = img.alt;
    lightbox.classList.add("open");
    document.body.classList.add("nav-open");
    if (lightboxClose) lightboxClose.focus();
  }
  function closeLightbox() {
    if (!lightbox) return;
    lightbox.classList.remove("open");
    document.body.classList.remove("nav-open");
    if (lightboxTrigger) { lightboxTrigger.focus(); lightboxTrigger = null; }
  }

  document.querySelectorAll(".gallery-item img").forEach((img) => {
    img.addEventListener("click", () => openLightbox(img));
  });
  if (lightboxClose) lightboxClose.addEventListener("click", closeLightbox);
  if (lightbox) {
    lightbox.addEventListener("click", (e) => {
      if (e.target === lightbox) closeLightbox();
    });
  }

  // Expandable cards -- click a card to open a large centered modal
  // with its image, title, badges, and an extended description.
  const cardModalOverlay = document.getElementById("cardModalOverlay");
  const cardModalImg = document.getElementById("cardModalImg");
  const cardModalTitle = document.getElementById("cardModalTitle");
  const cardModalEyebrow = document.getElementById("cardModalEyebrow");
  const cardModalDesc = document.getElementById("cardModalDesc");
  const cardModalBadges = document.getElementById("cardModalBadges");
  const cardModalClose = document.getElementById("cardModalClose");
  let cardModalTrigger = null;

  function openCardModal(card) {
    if (!cardModalOverlay) return;
    cardModalTrigger = card;
    const img = card.querySelector(".card-img img, .feature-card-img img");
    const title = card.querySelector(".card-body h3, .feature-card-body h3");
    const enName = card.querySelector(".en-name");
    const paragraph = card.querySelector(".card-body p, .feature-card-body p");
    const detail = card.getAttribute("data-detail") || (paragraph ? paragraph.textContent.trim() : "");
    const badges = card.querySelector(".card-meta");

    if (cardModalImg) {
      if (img) { cardModalImg.src = img.src; cardModalImg.alt = img.alt || ""; cardModalImg.style.display = ""; }
      else { cardModalImg.style.display = "none"; }
    }
    if (cardModalTitle) cardModalTitle.textContent = title ? title.textContent.trim() : "";
    if (cardModalEyebrow) {
      if (enName && enName.textContent.trim()) {
        cardModalEyebrow.textContent = enName.textContent.trim();
        cardModalEyebrow.style.display = "";
      } else {
        cardModalEyebrow.style.display = "none";
      }
    }
    if (cardModalDesc) cardModalDesc.textContent = detail;
    if (cardModalBadges) cardModalBadges.innerHTML = badges ? badges.innerHTML : "";

    cardModalOverlay.classList.add("open");
    document.body.classList.add("nav-open");
    if (cardModalClose) cardModalClose.focus();
  }

  function closeCardModal() {
    if (!cardModalOverlay) return;
    cardModalOverlay.classList.remove("open");
    document.body.classList.remove("nav-open");
    if (cardModalTrigger) { cardModalTrigger.focus(); cardModalTrigger = null; }
  }

  document.querySelectorAll(".expandable-card").forEach((card) => {
    card.setAttribute("tabindex", "0");
    card.setAttribute("role", "button");
    card.addEventListener("click", () => openCardModal(card));
    card.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openCardModal(card);
      }
    });
  });

  if (cardModalClose) cardModalClose.addEventListener("click", closeCardModal);
  if (cardModalOverlay) {
    cardModalOverlay.addEventListener("click", (e) => {
      if (e.target === cardModalOverlay) closeCardModal();
    });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    closeCardModal();
    closeLightbox();
  });

  // ---------- Admin dashboard: client-side search + ticket filter ----------
  // (P2.31 / P2.32 -- filters the already-loaded table, no extra queries.)
  const adminSearchInput = document.getElementById("adminSearch");
  const adminFilterBtns = document.querySelectorAll(".admin-filter-btn");
  const adminRows = document.querySelectorAll("[data-admin-row]");

  function applyAdminFilters() {
    if (!adminRows.length) return;
    const term = (adminSearchInput ? adminSearchInput.value : "").trim().toLowerCase();
    const activeFilterBtn = document.querySelector(".admin-filter-btn.active");
    const activeFilter = activeFilterBtn ? activeFilterBtn.getAttribute("data-ticket-filter") : "all";

    adminRows.forEach((row) => {
      const haystack = (row.getAttribute("data-search") || "").toLowerCase();
      const ticket = row.getAttribute("data-ticket") || "";
      const matchesSearch = !term || haystack.includes(term);
      const matchesFilter = activeFilter === "all" || ticket === activeFilter;
      row.style.display = matchesSearch && matchesFilter ? "" : "none";
    });
  }

  if (adminSearchInput) adminSearchInput.addEventListener("input", applyAdminFilters);
  adminFilterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      adminFilterBtns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      applyAdminFilters();
    });
  });

  // ---------- Admin: generic click-to-sort table headers (spec 12.3) ----------
  document.querySelectorAll("[data-sortable-table]").forEach((table) => {
    const headers = table.querySelectorAll("th[data-sort-key]");
    const tbody = table.querySelector("tbody");
    headers.forEach((th) => {
      const colIndex = Array.from(th.parentNode.children).indexOf(th);
      let ascending = true;
      th.addEventListener("click", () => {
        const rows = Array.from(tbody.querySelectorAll("tr"));
        rows.sort((a, b) => {
          const cellA = (a.children[colIndex] ? a.children[colIndex].textContent : "").trim();
          const cellB = (b.children[colIndex] ? b.children[colIndex].textContent : "").trim();
          const numA = parseFloat(cellA.replace(/[^0-9.\-]/g, ""));
          const numB = parseFloat(cellB.replace(/[^0-9.\-]/g, ""));
          const bothNumeric = !isNaN(numA) && !isNaN(numB);
          const cmp = bothNumeric ? numA - numB : cellA.localeCompare(cellB, "ar");
          return ascending ? cmp : -cmp;
        });
        rows.forEach((row) => tbody.appendChild(row));
        ascending = !ascending;
      });
    });
  });

  // ---------- Weekly events announcement banner (spec 10.3) ----------
  const weeklyBanner = document.getElementById("weeklyBanner");
  const weeklyBannerClose = document.getElementById("weeklyBannerClose");
  if (weeklyBannerClose && weeklyBanner) {
    weeklyBannerClose.addEventListener("click", () => {
      weeklyBanner.classList.add("is-closed");
    });
  }
});

/* ---------- Theme system (spec 15/27) ----------
   Pure presentation only -- never touches any data. Reads/writes
   localStorage key "aquavista_theme" (unchanged, spec 28) and toggles
   a [data-theme] attribute on <html>, which style.css uses to override
   a small set of CSS custom properties (the ":root[data-theme=...]"
   blocks). Six themes total (spec sec. 10); UI is an accessible
   popover (spec sec. 8) injected next to every #langSwitch button,
   replacing the old <select class="theme-switch">. */
const THEME_STORAGE_KEY = "aquavista_theme";
const AQUAVISTA_THEMES = [
  { value: "aqua", nameAr: "Aqua Ocean", nameEn: "Aqua Ocean", descAr: "المظهر الأساسي", descEn: "The default look", swatch: ["#062B3A", "#18B7C9"] },
  { value: "ocean-midnight", nameAr: "Ocean Midnight", nameEn: "Ocean Midnight", descAr: "المحيط الليلي", descEn: "Dark premium", swatch: ["#060d17", "#2fd1c9"] },
  { value: "coral-breeze", nameAr: "Coral Breeze", nameEn: "Coral Breeze", descAr: "نسيم المرجان", descEn: "Warm & sandy", swatch: ["#6b3a2a", "#ff6f59"] },
  { value: "pearl-coast", nameAr: "Pearl Coast", nameEn: "Pearl Coast", descAr: "ساحل اللؤلؤ", descEn: "Light luxury resort", swatch: ["#274b4d", "#c9a961"] },
  { value: "tropical-lagoon", nameAr: "Tropical Lagoon", nameEn: "Tropical Lagoon", descAr: "البحيرة الاستوائية", descEn: "Tropical family resort", swatch: ["#0b3d3a", "#2dd4bf"] },
  { value: "arctic-marine", nameAr: "Arctic Marine", nameEn: "Arctic Marine", descAr: "البحر القطبي", descEn: "Cold-ocean marine science", swatch: ["#0d2338", "#a9d6e5"] },
];

function getSavedTheme() {
  let saved;
  try { saved = localStorage.getItem(THEME_STORAGE_KEY); } catch (e) { saved = null; }
  return AQUAVISTA_THEMES.some((t) => t.value === saved) ? saved : "aqua";
}

function applyTheme(theme) {
  const valid = AQUAVISTA_THEMES.some((t) => t.value === theme) ? theme : "aqua";
  if (valid === "aqua") {
    document.documentElement.removeAttribute("data-theme");
  } else {
    document.documentElement.setAttribute("data-theme", valid);
  }
  try { localStorage.setItem(THEME_STORAGE_KEY, valid); } catch (e) { /* storage unavailable -- theme still applies for this load */ }
  document.querySelectorAll(".theme-option").forEach((btn) => {
    btn.setAttribute("aria-checked", btn.getAttribute("data-theme-value") === valid ? "true" : "false");
  });
}

function openThemePicker(wrap) {
  const toggle = wrap.querySelector(".theme-toggle");
  const menu = wrap.querySelector(".theme-menu");
  if (!toggle || !menu) return;
  menu.classList.add("open");
  toggle.setAttribute("aria-expanded", "true");
  const target = menu.querySelector('.theme-option[aria-checked="true"]') || menu.querySelector(".theme-option");
  if (target) target.focus();
}

function closeThemePicker(wrap) {
  const toggle = wrap.querySelector(".theme-toggle");
  const menu = wrap.querySelector(".theme-menu");
  if (!toggle || !menu) return;
  menu.classList.remove("open");
  toggle.setAttribute("aria-expanded", "false");
}

function buildThemePicker(langBtn) {
  if (langBtn.parentNode.querySelector(".theme-picker")) return;
  const lang = document.getElementById("html-root").getAttribute("lang");
  const t = (ar, en) => (lang === "en" ? en : ar);

  const wrap = document.createElement("div");
  wrap.className = "theme-picker";

  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "theme-toggle";
  toggle.setAttribute("aria-haspopup", "menu");
  toggle.setAttribute("aria-expanded", "false");
  toggle.setAttribute("aria-label", t("اختيار المظهر", "Choose theme"));
  toggle.innerHTML =
    '<svg class="av-icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/>' +
    '<circle cx="12" cy="8" r="1.3" fill="currentColor" stroke="none"/>' +
    '<circle cx="8.3" cy="12.4" r="1.3" fill="currentColor" stroke="none"/>' +
    '<circle cx="15.7" cy="12.4" r="1.3" fill="currentColor" stroke="none"/>' +
    '<circle cx="12" cy="16.4" r="1.3" fill="currentColor" stroke="none"/></svg>' +
    '<span class="theme-toggle-label">' + t("المظهر", "Theme") + "</span>";

  const menu = document.createElement("div");
  menu.className = "theme-menu";
  menu.setAttribute("role", "menu");
  menu.setAttribute("aria-label", t("اختيار المظهر", "Theme selector"));

  const head = document.createElement("div");
  head.className = "theme-menu-head";
  head.innerHTML = "<strong>" + t("المظهر", "Theme") + "</strong><span>" + t("اختر هوية AquaVista", "Choose your AquaVista identity") + "</span>";
  menu.appendChild(head);

  const optionsWrap = document.createElement("div");
  optionsWrap.className = "theme-options";
  AQUAVISTA_THEMES.forEach((theme) => {
    const opt = document.createElement("button");
    opt.type = "button";
    opt.className = "theme-option";
    opt.setAttribute("role", "menuitemradio");
    opt.setAttribute("aria-checked", "false");
    opt.setAttribute("data-theme-value", theme.value);
    opt.innerHTML =
      '<span class="theme-option-dot" aria-hidden="true"></span>' +
      '<span class="theme-option-swatch" aria-hidden="true" style="background:linear-gradient(135deg,' + theme.swatch[0] + "," + theme.swatch[1] + ')"></span>' +
      '<span class="theme-option-text"><span class="theme-option-name">' + t(theme.nameAr, theme.nameEn) + '</span>' +
      '<span class="theme-option-desc">' + t(theme.descAr, theme.descEn) + "</span></span>";
    opt.addEventListener("click", () => {
      applyTheme(theme.value);
      closeThemePicker(wrap);
      toggle.focus();
    });
    optionsWrap.appendChild(opt);
  });
  menu.appendChild(optionsWrap);

  wrap.appendChild(toggle);
  wrap.appendChild(menu);
  langBtn.insertAdjacentElement("afterend", wrap);

  toggle.addEventListener("click", (e) => {
    e.stopPropagation();
    if (menu.classList.contains("open")) closeThemePicker(wrap);
    else openThemePicker(wrap);
  });

  // Close on outside click, but never on a click inside the picker itself (spec 8.2)
  document.addEventListener("click", (e) => {
    if (!menu.classList.contains("open")) return;
    if (wrap.contains(e.target)) return;
    closeThemePicker(wrap);
  });

  // Escape closes and returns focus to the toggle (spec 33)
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && menu.classList.contains("open")) {
      closeThemePicker(wrap);
      toggle.focus();
    }
  });
}

function initTheme() {
  // Build one picker next to every #langSwitch on the page (navbar +
  // admin topbar both use the same id pattern, so this needs no
  // template changes across the 10+ admin pages, same as before).
  document.querySelectorAll("#langSwitch").forEach((langBtn) => buildThemePicker(langBtn));
  applyTheme(getSavedTheme());
}
