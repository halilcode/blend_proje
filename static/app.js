const nav = document.querySelector("#navigation");
const menu = document.querySelector("#menu");
const root = document.documentElement;
const mobile = matchMedia("(max-width: 850px)");
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");

if (nav && menu) {
  const shell = nav.closest(".shell");
  const scrim = document.querySelector(".nav-scrim");
  const profile = document.querySelector(".profile-menu");
  let desktopOpen = true;
  function showNav(visible) {
    shell.classList.toggle("nav-open", mobile.matches && visible);
    shell.classList.toggle("is-collapsed", !mobile.matches && !visible);
    menu.setAttribute("aria-expanded", String(visible));
    nav.inert = !visible;
    scrim.hidden = !mobile.matches || !visible;
  }
  showNav(!mobile.matches && desktopOpen);
  mobile.addEventListener("change", () => showNav(!mobile.matches && desktopOpen));
  menu.addEventListener("click", () => {
    const visible = menu.getAttribute("aria-expanded") !== "true";
    if (!mobile.matches) desktopOpen = visible;
    showNav(visible);
    if (mobile.matches && visible) nav.querySelector("a")?.focus();
  });
  scrim.addEventListener("click", () => { showNav(false); menu.focus(); });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (profile?.open) {
      profile.open = false;
      profile.querySelector("summary").focus();
    } else if (mobile.matches && menu.getAttribute("aria-expanded") === "true") {
      showNav(false);
      menu.focus();
    }
  });
  document.addEventListener("click", (event) => {
    if (profile?.open && !profile.contains(event.target)) profile.open = false;
  });
  const crumb = document.querySelector("#page-crumb");
  const heading = document.querySelector("main h1");
  if (crumb && heading) crumb.textContent = document.querySelector(".workspace-scope span")?.textContent || heading.textContent;
}

const theme = document.querySelector("#theme");
if (theme) {
  const themes = ["dark", "light", "obsidian", "aurora"];
  const themeNames = ["Midnight", "Porcelain", "Obsidian", "Aurora"].map((name) => window.gettext(name));
  const updateTheme = () => {
    theme.title = window.gettext("Theme: ") + (themeNames[themes.indexOf(root.dataset.theme)] || themeNames[0]);
  };
  new MutationObserver(updateTheme).observe(root, {attributes:true, attributeFilter:["data-theme"]});
  updateTheme();
  theme.addEventListener("click", () => {
    root.dataset.theme = themes[(themes.indexOf(root.dataset.theme) + 1) % themes.length];
    try { localStorage.setItem("outcomia-theme", root.dataset.theme); } catch {}
    updateTheme();
  });
}

const toggle = document.querySelector("#password-toggle");
if (toggle) {
  const password = document.getElementById(toggle.getAttribute("aria-controls"));
  toggle.addEventListener("click", () => {
    const showing = password.type === "password";
    password.type = showing ? "text" : "password";
    toggle.textContent = showing ? window.gettext("Hide") : window.gettext("Show");
    toggle.setAttribute("aria-pressed", String(showing));
  });
}

const login = document.querySelector(".login-page");
if (login && !reduceMotion.matches && matchMedia("(pointer: fine)").matches) {
  let cursorFrame;
  login.addEventListener("pointermove", (event) => {
    cancelAnimationFrame(cursorFrame);
    cursorFrame = requestAnimationFrame(() => {
      login.style.setProperty("--pan-x", (event.clientX / login.clientWidth - .5) * -12 + "px");
      login.style.setProperty("--pan-y", (event.clientY / login.clientHeight - .5) * -12 + "px");
    });
  });
}

document.querySelectorAll("[data-table-search]").forEach((field) => {
  const table = document.getElementById(field.dataset.tableSearch);
  const empty = document.querySelector("[data-search-empty='" + field.dataset.tableSearch + "']");
  const rows = [...table.tBodies[0].rows];
  field.addEventListener("input", () => {
    const query = field.value.trim().toLowerCase();
    rows.forEach((row) => { row.hidden = !row.textContent.toLowerCase().includes(query); });
    if (empty) empty.hidden = rows.some((row) => !row.hidden);
  });
});

document.querySelectorAll(".sim-input input[type=number]").forEach((number) => {
  const range = document.createElement("input");
  range.type = "range";
  range.min = number.min || "0";
  range.max = number.max || "100";
  range.step = number.step || ".01";
  range.value = number.value || range.min;
  const label = number.labels[0]?.textContent.trim() || window.gettext("Hypothetical points");
  range.setAttribute("aria-label", label + " slider");
  range.addEventListener("input", () => { number.value = range.value; });
  number.addEventListener("input", () => { range.value = number.value || range.min; });
  number.before(range);
});

const svgNS = "http://www.w3.org/2000/svg";
function svgNode(tag, attributes = {}, label = "") {
  const node = document.createElementNS(svgNS, tag);
  Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, value));
  node.textContent = label;
  return node;
}

function radar(host) {
  const rows = JSON.parse(document.getElementById(host.dataset.radar).textContent);
  if (!rows.length) return;
  const tooltip = document.createElement("div");
  tooltip.className = "radar-tooltip";
  tooltip.hidden = true;
  const linked = host.hasAttribute("data-outcome-links");
  const chart = svgNode("svg", {viewBox:"0 0 420 302", class:"radar-svg",
    role:linked ? "group" : "img", "aria-label":window.gettext("Program outcome radar")});
  host.replaceChildren(chart, tooltip);
  const point = (index, radius) => {
    const angle = (index / rows.length - .25) * Math.PI * 2;
    return [210 + Math.cos(angle) * radius, 151 + Math.sin(angle) * radius];
  };
  for (const radius of [26, 52, 78, 104]) {
    chart.append(svgNode("polygon", {class:"radar-grid", points:rows.map((_, i) => point(i, radius).join(",")).join(" ")}));
  }
  rows.forEach((row, i) => {
    const [x,y] = point(i, 104);
    const [labelX,labelY] = point(i, 127);
    chart.append(svgNode("line", {class:"radar-grid",x1:210,y1:151,x2:x,y2:y}));
    chart.append(svgNode("text", {x:labelX,y:labelY,"text-anchor":"middle","dominant-baseline":"middle"}, "PO " + row.number));
  });
  function renderSeries(key, variant) {
    const coords = rows.map((row, i) => row[key] == null ? null : point(i, Number(row[key]) * 1.04));
    const complete = coords.every(Boolean);
    let path = coords.map((point, i) => point ? (i && coords[i-1] ? "L" : "M") + point.join(",") : "").join(" ");
    if (complete) path += " Z";
    else if (coords[0] && coords.at(-1)) path += " L" + coords[0].join(",");
    chart.append(svgNode("path", {class:"series " + variant + (complete ? " complete" : ""),d:path}));
    coords.forEach((point, i) => {
      if (!point) return;
      const row = rows[i];
      const circle = svgNode("circle", {cx:point[0],cy:point[1],r:4.5,class:variant ? "point-projected" : ""});
      const label = "PO " + row.number + " · " + Number(row[key]).toFixed(1) + " / 100" + (variant ? " hypothetical" : "");
      const mark = linked ? svgNode("a", {href:"/outcomes/" + row.id + "/" + location.search, "aria-label":label}) : svgNode("g");
      mark.append(svgNode("title", {}, label), circle);
      if (linked) mark.append(svgNode("circle", {cx:point[0],cy:point[1],r:11,style:"fill:transparent;stroke:none"}));
      mark.addEventListener("pointerenter", () => { tooltip.textContent = label; tooltip.hidden = false; });
      mark.addEventListener("pointerleave", () => { tooltip.hidden = true; });
      mark.addEventListener("focus", () => { tooltip.textContent = label; tooltip.hidden = false; });
      mark.addEventListener("blur", () => { tooltip.hidden = true; });
      chart.append(mark);
    });
  }
  renderSeries("value", "");
  if (rows.some(row => row.projected != null)) renderSeries("projected", "projected");
}
document.querySelectorAll("[data-radar]").forEach(radar);

function flow(host) {
  const {nodes,links} = JSON.parse(document.getElementById(host.dataset.flow).textContent);
  const panel = document.querySelector("#flow-selection");
  const titles = [window.gettext("Assessments"), window.gettext("Learning outcomes"), window.gettext("Courses"), window.gettext("Program outcome")];
  const columns = titles.map((_, i) => nodes.filter(n => n.id === 0 ? i === 3 : n.column === i));
  const height = Math.max(200, 64 + Math.max(...columns.map(group => group.length)) * 44);
  const width = 930;
  const positions = new Map();
  const elements = new Map();
  const drawing = svgNode("svg", {class:"flow-svg",viewBox:"0 0 " + width + " " + height,role:"group",
    "aria-label":window.gettext("Evidence grouped by assessment, learning outcome, course and program outcome")});
  columns.forEach((column, i) => {
    const x = 12 + i * 229;
    drawing.append(svgNode("text", {x,y:25,class:"flow-column"}, titles[i]));
    column.forEach((node, j) => {
      positions.set(node.id, {x,y:41 + (height - 55 - column.length * 44) / 2 + j * 44});
    });
  });
  const paths = links.map(link => {
    const start = positions.get(link.source);
    const end = positions.get(link.target);
    const x = start.x + 181;
    const y = start.y + 16;
    const endY = end.y + 16;
    const middle = (x + end.x) / 2;
    const path = svgNode("path", {d:"M" + x + "," + y + " C" + middle + "," + y + " " + middle + "," + endY + " " + end.x + "," + endY,
      "stroke-width":1.2 + Number(link.weight) * (link.target === 0 ? 2 : 10), class: link.missing ? "missing" : ""});
    path.append(svgNode("title", {}, window.gettext("Weight ") + link.weight));
    drawing.append(path);
    return path;
  });
  function highlight(id) {
    const ids = new Set([id]);
    const active = new Set();
    function trace(current, direction) {
      links.forEach((link, i) => {
        const child = direction === "up" ? link.source : link.target;
        if ((direction === "up" ? link.target : link.source) !== current) return;
        active.add(i);
        ids.add(child);
        trace(child, direction);
      });
    }
    if (id !== null) { trace(id, "up"); trace(id, "down"); }
    paths.forEach((path, i) => {
      path.classList.toggle("linked", active.has(i));
      path.classList.toggle("dimmed", id !== null && !active.has(i));
    });
    elements.forEach((element, nodeId) => {
      element.classList.toggle("dimmed", id !== null && !ids.has(nodeId));
      element.classList.toggle("flow-active", nodeId === id);
    });
  }
  let selected = null;
  nodes.forEach(node => {
    const {x,y} = positions.get(node.id);
    const value = node.value == null ? window.gettext("Unavailable") : Number(node.value).toFixed(1) + " / 100";
    const name = node.label.length > 26 ? node.label.slice(0, 25) + "…" : node.label;
    const mark = svgNode("g", {tabindex:0,role:"button","aria-label":node.label + ", " + value});
    mark.append(svgNode("title", {}, node.label),svgNode("rect",{x,y,width:181,height:32,rx:5}),
      svgNode("text",{x:x+7,y:y+20},name));
    const choose = () => {
      selected = node.id;
      highlight(selected);
      const related = links.filter(link => link.source === node.id || link.target === node.id)
        .map(link => (link.source === node.id ? window.gettext("To ") + nodes[link.target].label : window.gettext("From ") + nodes[link.source].label)
          + " × " + Number(link.weight).toLocaleString("en", {maximumFractionDigits:4}));
      const title = document.createElement("strong");
      title.textContent = node.label + " · " + value;
      const formula = document.createElement("p");
      formula.textContent = node.formula;
      const factors = document.createElement("ul");
      related.forEach(item => { const li = document.createElement("li"); li.textContent = item; factors.append(li); });
      panel.replaceChildren(title, formula, factors);
    };
    mark.addEventListener("pointerenter",() => highlight(node.id));
    mark.addEventListener("pointerleave",() => highlight(selected));
    mark.addEventListener("focus",() => highlight(node.id));
    mark.addEventListener("blur",() => highlight(selected));
    mark.addEventListener("click",choose);
    mark.addEventListener("keydown",event => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); choose(); }
    });
    elements.set(node.id, mark);
    drawing.append(mark);
  });
  host.replaceChildren(drawing);
}
document.querySelectorAll("[data-flow]").forEach(flow);
const book = document.querySelector("#gradebook");
if (book) {
  const rows = [...book.querySelectorAll("tbody tr")];
  document.querySelector("#search").addEventListener("input", (event) => {
    const query = event.target.value.toLowerCase();
    rows.forEach((row) => { row.hidden = !row.textContent.toLowerCase().includes(query); });
  });
  book.addEventListener("input", (event) => {
    if (event.target.type === "number") document.querySelector("#dirty").textContent = window.gettext("Unsaved changes");
  });
  book.addEventListener("keydown", (event) => {
    if (event.target.type !== "number" || !["ArrowUp", "ArrowDown"].includes(event.key)) return;
    const inputs = [...book.querySelectorAll("tr:not([hidden]) input[type=number]")];
    const next = inputs[inputs.indexOf(event.target) + (event.key === "ArrowDown" ? 1 : -1)];
    if (next) {
      event.preventDefault();
      next.focus();
    }
  });
}
const matrix = document.querySelector("#matrix");
if (matrix) {
  const fields = [...matrix.querySelectorAll("[data-weight]")];
  const status = document.querySelector("#matrix-status");
  matrix.addEventListener("input", () => {
    const invalid = fields.filter((field) => field.value !== "" && !field.validity.valid);
    const count = fields.filter((field) => field.value !== "").length;
    status.textContent = invalid.length
      ? window.gettext("Enter percentages between 0 and 100.")
      : count + " configured relationships. Changes are pending.";
  });
}
document.querySelectorAll("[data-heat-outcome]").forEach(link => {
  const params = new URLSearchParams(location.search);
  params.set("outcome", link.dataset.heatOutcome);
  link.href = "?" + params.toString();
});

document.querySelectorAll("#matrix [data-weight]").forEach(input => {
  const paint = () => {
    const strength = input.value === "" ? 0 : Math.min(100, Math.max(0, Number(input.value)));
    input.style.background = "color-mix(in srgb, var(--teal) " + strength * .37 + "%, var(--surface))";
  };
  paint();
  input.addEventListener("input", paint);
});
const contributionForm = document.querySelector("#contribution-form");
if (contributionForm) {
  const controls = [...contributionForm.querySelectorAll("input[data-level]")];
  const status = document.querySelector("#contribution-status");
  let dirty = false;
  function updateLevels() {
    controls.forEach(input => { input.dataset.level = input.value; });
    dirty = controls.some(input => input.value !== input.defaultValue);
    status.textContent = dirty ? window.gettext("Unsaved changes") : "";
  }
  contributionForm.addEventListener("input", updateLevels);
  contributionForm.addEventListener("reset", () => setTimeout(updateLevels));
  contributionForm.addEventListener("submit", () => { dirty = false; });
  window.addEventListener("beforeunload", event => {
    if (dirty) { event.preventDefault(); event.returnValue = ""; }
  });
  contributionForm.addEventListener("keydown", event => {
    const input = event.target;
    if (!controls.includes(input)) return;
    if (event.key === "Delete") { input.value = ""; updateLevels(); return; }
    if (!event.altKey || !["ArrowUp","ArrowDown","ArrowLeft","ArrowRight"].includes(event.key)) return;
    const cell = input.closest("td");
    const row = cell.parentElement;
    const nextRow = event.key === "ArrowUp" ? row.previousElementSibling :
      event.key === "ArrowDown" ? row.nextElementSibling : row;
    const column = cell.cellIndex + (event.key === "ArrowLeft" ? -1 : event.key === "ArrowRight" ? 1 : 0);
    const next = nextRow?.cells[column]?.querySelector("input[data-level]");
    if (next) { event.preventDefault(); next.focus(); }
  });
  updateLevels();
}
const accountEditor = document.querySelector("#account-editor");
if (accountEditor) {
  const role = accountEditor.querySelector("[name=role]");
  function roleFields() {
    for (const [name, allowed] of [["student_number","student"],["instructor_identifier","instructor"]]) {
      const input = accountEditor.querySelector("[name="+name+"]");
      if (input) input.closest("p").hidden = role.value !== allowed;
    }
  }
  role.addEventListener("change", roleFields);
  roleFields();
}
document.querySelectorAll("[data-demo-user]").forEach(button => button.onclick = () => {
  document.querySelector("#id_username").value = button.dataset.demoUser;
  document.querySelector("#id_password").focus();
});
const courseGrades = document.querySelector("#course-gradebook");
if (courseGrades) {
  courseGrades.addEventListener("input", () => { document.querySelector("#grid-dirty").textContent = window.gettext("Unsaved changes"); });
  courseGrades.addEventListener("keydown", event => {
    if (!event.altKey || !event.target.matches("input[type=number]")) return;
    const step = {ArrowLeft:[0,-1],ArrowRight:[0,1],ArrowUp:[-1,0],ArrowDown:[1,0]}[event.key];
    if (!step) return;
    const cell = event.target.closest("td");
    const body = cell.parentElement.parentElement;
    const next = body.rows[cell.parentElement.sectionRowIndex + step[0]]?.cells[cell.cellIndex + step[1]]?.querySelector("input[type=number]");
    if (next) {event.preventDefault();next.focus();}
  });
}
