(() => {
  "use strict";
  const tracker = document.querySelector("[data-presence]");
  if (!tracker) return;

  const minInterval = 30_000;
  let lastSent = -Infinity;
  let firstVisibleVisit = true;

  function sendActivity(kind) {
    if (document.visibilityState !== "visible" || performance.now() - lastSent < minInterval) return;
    lastSent = performance.now();
    const body = new FormData();
    body.append("csrfmiddlewaretoken", tracker.querySelector("input").value);
    body.append("kind", kind);
    if (tracker.dataset.offering) body.append("offering", tracker.dataset.offering);
    fetch(tracker.dataset.presence, { method: "POST", body, keepalive: true }).catch(() => {});
  }

  function recordNavigation() {
    if (firstVisibleVisit && document.visibilityState === "visible") {
      firstVisibleVisit = false;
      sendActivity("navigate");
    }
  }

  recordNavigation();
  document.addEventListener("visibilitychange", recordNavigation);
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      firstVisibleVisit = true;
      recordNavigation();
    }
  });
  // Only the fact of a trusted interaction is used. No event data is transmitted.
  for (const type of ["pointerdown", "keydown", "wheel", "submit"]) {
    document.addEventListener(type, (event) => {
      if (event.isTrusted) sendActivity("interact");
    }, { passive: true, capture: true });
  }

  const locale = document.documentElement.lang || "en";
  const rtf = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  const calendar = new Intl.DateTimeFormat(locale, { dateStyle: "medium" });
  const clock = new Intl.DateTimeFormat(locale, { timeStyle: "short" });
  const exact = new Intl.DateTimeFormat(locale, { dateStyle: "long", timeStyle: "short" });

  function dayIndex(date) {
    return Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 86_400_000;
  }

  function refreshDates(container = document) {
    const now = new Date();
    container.querySelectorAll("[data-relative-time]").forEach((label) => {
      const date = new Date(label.dateTime);
      if (Number.isNaN(date.valueOf())) return;
      const seconds = Math.max(0, (now - date) / 1000);
      const days = dayIndex(now) - dayIndex(date);
      if (seconds < 60) label.textContent = window.gettext("Just now");
      else if (days === 0 && seconds < 3600) label.textContent = rtf.format(-Math.floor(seconds / 60), "minute");
      else if (days === 0) label.textContent = rtf.format(-Math.floor(seconds / 3600), "hour");
      else if (days === 1) label.textContent = window.gettext("Yesterday at ") + clock.format(date);
      else if (days < 7) label.textContent = rtf.format(-days, "day");
      else label.textContent = calendar.format(date);
      label.title = exact.format(date);
    });
  }

  refreshDates();
  setInterval(() => {
    if (document.visibilityState === "visible") refreshDates();
  }, 30_000);

  const directory = document.querySelector("[data-presence-directory]");
  const drawer = document.querySelector("[data-participant-drawer]");
  if (!directory || !drawer) return;
  const body = drawer.querySelector("[data-participant-body]");
  const close = drawer.querySelector("[data-participant-close]");
  let opener;
  let profileRequest;

  async function refreshPresence() {
    if (document.visibilityState !== "visible") return;
    const rows = Array.from(directory.querySelectorAll("[data-participant-id]"));
    const ids = rows.map((row) => row.dataset.participantId);
    const url = new URL(directory.dataset.presenceDirectory, location.href);
    url.searchParams.set("ids", ids.join(","));
    try {
      const response = await fetch(url, { cache: "no-store" });
      if (!response.ok) return;
      const data = await response.json();
      rows.forEach((row) => {
        const display = row.querySelector("[data-person-status]");
        const state = data.participants[row.dataset.participantId];
        display.hidden = !state;
        display.dataset.state = state?.state || "";
        display.querySelector("[data-person-label]").textContent = state?.label || "";
      });
      const count = document.querySelector("[data-visible-online]");
      if (count && typeof data.online === "number") count.textContent = String(data.online);
    } catch {
      // The authorized server-rendered directory is still usable.
    }
  }

  setInterval(refreshPresence, 30_000);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
      refreshDates();
      refreshPresence();
    }
  });

  directory.addEventListener("click", async (event) => {
    const link = event.target.closest("[data-participant-open]");
    if (!link || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
    event.preventDefault();
    profileRequest?.abort();
    const controller = new AbortController();
    profileRequest = controller;
    opener = link;
    body.textContent = window.gettext("Loading participant…");
    if (!drawer.open) drawer.showModal();
    close.focus();
    try {
      const response = await fetch(link.href, {
        headers: { "X-Participant-Drawer": "1" }, signal: controller.signal,
      });
      if (!response.ok || response.redirected) throw new Error("Profile unavailable");
      const fragment = new DOMParser().parseFromString(await response.text(), "text/html");
      if (controller.signal.aborted) return;
      body.replaceChildren(...fragment.body.childNodes);
      refreshDates(body);
    } catch {
      if (!controller.signal.aborted) body.textContent = window.gettext("This participant profile could not be opened.");
    }
  });

  close.addEventListener("click", () => drawer.close());
  drawer.addEventListener("close", () => {
    profileRequest?.abort();
    opener?.focus();
  });
})();

