(() => {
  "use strict";

  const hero = document.querySelector("[data-workspace]");
  if (!hero) return;
  const drawer = document.querySelector("[data-workspace-drawer]");
  const trigger = hero.querySelector("[data-activity-open]");
  const badge = trigger.querySelector("[data-unread-count]");
  const markAll = drawer.querySelector("[data-mark-all] button");
  const feedback = drawer.querySelector("[data-activity-feedback]");
  const locale = document.documentElement.lang || "en";
  const dateFormat = new Intl.DateTimeFormat(locale, { dateStyle: "full" });
  const activityFormat = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" });
  const t = window.gettext || ((text) => text);
  const greetings = {
    morning: t("Good morning,"),
    afternoon: t("Good afternoon,"),
    evening: t("Good evening,"),
    night: t("Good night,"),
  };
  const greeting = hero.querySelector("[data-greeting-prefix]");
  const dateLabel = hero.querySelector("[data-workspace-date]");
  let scheduled;

  function refreshClock() {
    clearTimeout(scheduled);
    const date = new Date();
    const hour = date.getHours();
    const period = hour < 5 || hour >= 22 ? "night" : hour < 12 ? "morning" : hour < 17 ? "afternoon" : "evening";
    const activePeriod = hero.dataset.preview || period;
    if (hero.dataset.period !== activePeriod) {
      hero.dataset.period = activePeriod;
      greeting.textContent = greetings[activePeriod];
    }
    const day = [date.getFullYear(), date.getMonth() + 1, date.getDate()]
      .map((value) => String(value).padStart(2, "0")).join("-");
    if (dateLabel.dateTime !== day) {
      dateLabel.dateTime = day;
      dateLabel.textContent = dateFormat.format(date);
    }
    if (!document.hidden) {
      scheduled = setTimeout(refreshClock, 60025 - (date.getSeconds() * 1000 + date.getMilliseconds()));
    }
  }

  refreshClock();
  document.addEventListener("visibilitychange", refreshClock);
  window.addEventListener("pageshow", refreshClock);

  drawer.querySelectorAll("[data-activity-date]").forEach((label) => {
    const date = new Date(label.dateTime);
    if (!Number.isNaN(date.valueOf())) label.textContent = activityFormat.format(date);
  });

  function openDrawer() {
    if (!drawer.open) {
      drawer.showModal();
      drawer.querySelector("[data-activity-close]").focus();
    }
  }

  trigger.addEventListener("click", (event) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openDrawer();
  });
  drawer.querySelector("[data-activity-close]").addEventListener("click", (event) => {
    event.preventDefault();
    drawer.close();
  });
  drawer.addEventListener("click", (event) => {
    if (event.target === drawer) {
      const bounds = drawer.getBoundingClientRect();
      if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) {
        drawer.close();
      }
    }
  });
  drawer.addEventListener("close", () => trigger.focus());
  if (drawer.hasAttribute("data-open-on-load")) openDrawer();

  drawer.addEventListener("submit", async (event) => {
    const form = event.target;
    if (!form.matches("[data-activity-form]")) return;
    event.preventDefault();
    const button = form.querySelector("button");
    button.disabled = true;

    try {
      const response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { "X-Workspace-Activity": "1" },
      });
      if (response.status !== 204) throw new Error("Activity persistence failed");
      const all = form.hasAttribute("data-mark-all");
      const affected = all ? drawer.querySelectorAll('[data-read="false"]') : [form.closest("[data-activity-item]")];
      affected.forEach((item) => {
        item.dataset.read = "true";
        item.querySelector("[data-activity-form]").hidden = true;
      });
      const count = all ? 0 : Math.max(0, Number(badge.textContent) - 1);
      badge.textContent = String(count);
      badge.hidden = count === 0;
      if (markAll) markAll.disabled = count === 0;
      feedback.textContent = all ? t("All activity marked as read.") : t("Activity marked as read.");
      if (document.activeElement === button || document.activeElement === document.body) {
        (count === 0 || all ? drawer.querySelector("[data-activity-close]") : form.closest("li").querySelector("a")).focus();
      }
    } catch {
      button.disabled = false;
      feedback.textContent = t("Could not save the read status. Please try again.");
    }
  });
})();

