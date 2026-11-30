let renderVersion = 0;
let statusFilter = "";
let searchQuery = "";
const auxiliaryKinds = ["lista", "projeto", "categoria", "etiqueta"];
const viewAction = document.querySelector("#view-action");

function showProfile(session) {
  document.querySelector("#profile-name").textContent = session.name;
  document.querySelector("#profile-avatar").textContent = session.name
    .split(/\s+/).slice(0, 2).map(part => part[0]).join("").toUpperCase();
  const account = document.querySelector("#settings-account");
  if (account) account.textContent = session.name + " (@" + session.username + ")";
}

function updateThemeChoices() {
  document.querySelectorAll("[data-theme-choice]").forEach(button => {
    button.setAttribute("aria-pressed", String(button.dataset.themeChoice === theme));
  });
  document.querySelector("#portal-theme").textContent =
    {auto: "◐", light: "☼", dark: "☾"}[theme];
}

function chooseTheme(value) {
  theme = value;
  localStorage.setItem("taskone.theme", value);
  applyTheme(value);
  updateThemeChoices();
}

document.querySelector("#portal-theme").onclick = () => {
  chooseTheme(themes[(themes.indexOf(theme) + 1) % themes.length]);
};
document.querySelectorAll("[data-theme-choice]").forEach(button => {
  button.onclick = () => chooseTheme(button.dataset.themeChoice);
});
updateThemeChoices();

async function loadServerSettings() {
  const form = document.querySelector("#server-settings");
  const result = document.querySelector("#connection-result");
  const test = document.querySelector("#test-connection");
  const endpoint = document.querySelector("#mobile-endpoint");
  const showEndpoint = ({address, port}) => {
    endpoint.textContent = address ? "https://" + address + ":" + port : "IP não configurado";
  };
  try {
    const server = await api("/settings/server");
    form.elements.address.value = server.address;
    showEndpoint(server);
  } catch (error) {
    result.textContent = error.message;
  }
  async function submit(route, method, button, success) {
    if (!form.reportValidity()) return;
    button.disabled = true;
    result.textContent = method === "POST" ? "Testando a API TLS…" : "Salvando IP…";
    try {
      success(await api("/settings/" + route, method, {address: form.elements.address.value.trim()}));
    } catch (error) {
      result.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  }
  form.onsubmit = event => {
    event.preventDefault();
    submit("server", "PUT", event.submitter, response => {
      showEndpoint(response);
      result.textContent = "IP salvo.";
    });
  };
  test.onclick = () => submit("test", "POST", test, response => {
    result.textContent = response.message;
  });
}

function setViewCount(count) {
  const counter = document.querySelector("#view-counter");
  counter.textContent = count;
  counter.hidden = false;
}

function badge(text, style) {
  const chip = element("span", text);
  chip.className = "chip";
  chip.dataset.style = style;
  return chip;
}

function updateNavCounts(summary) {
  for (const [url, count] of Object.entries(summary.navigation)) {
    const counter = document.querySelector('nav a[href="' + url + '"] .nav-count');
    if (counter) {
      counter.textContent = count;
      counter.hidden = false;
    }
  }
}

async function toggleComplete(record) {
  const status = record.status === "concluida" ? "pendente" : "concluida";
  const {title, description, due, version} = record;
  await api("/items/tarefa/" + record.id, "PUT", {title, description, due, version, status});
  await render();
  notice.textContent = status === "concluida" ? "Tarefa concluída." : "Tarefa reaberta.";
}

function recordCard(record, trash) {
  const row = element("article");
  row.className = "record-card";
  const done = record.status === "concluida";
  if (!trash && record.kind === "tarefa") {
    const check = action(done ? "✓" : "", () => toggleComplete(record), true);
    check.className = "check-task";
    check.setAttribute("aria-label", (done ? "Reabrir " : "Concluir ") + record.title);
    check.setAttribute("aria-pressed", String(done));
    row.append(check);
  }
  const details = element("div");
  const title = element("h2", record.title);
  if (done) title.className = "completed-title";
  details.append(title);
  if (record.description) details.append(element("p", record.description));
  const chips = element("div");
  chips.className = "record-chips";
  chips.append(badge("● " + statuses[record.status], record.status));
  if (record.due) {
    const current = day();
    const formatted = record.due.split("-").reverse().join("/");
    chips.append(badge(record.due === current ? "Hoje" : formatted,
      !done && record.due < current ? "overdue" : record.due === current ? "andamento" : "arquivada"));
  }
  details.append(chips);
  row.append(details);
  const buttons = element("div");
  buttons.className = "record-actions";
  if (trash) {
    const restore = action("↶ Restaurar", async () => {
      await moveToTrash(record, false);
      notice.textContent = "Registro restaurado.";
    }, true);
    restore.classList.add("restore");
    buttons.append(restore);
  } else {
    const remove = action("Mover para lixeira", async () => {
      await moveToTrash(record, true);
      notice.textContent = "Registro movido para a lixeira.";
    }, true);
    remove.classList.add("destructive");
    buttons.append(action("Editar", () => editor(record), true), remove);
  }
  row.append(buttons);
  return row;
}

function timeline(events) {
  const list = element("ol");
  list.className = "timeline";
  const labels = {"login": "Login", "logout": "Saída", "conta criada": "Conta criada"};
  for (const row of events) {
    const item = element("li");
    const current = JSON.parse(row.current ?? "null");
    const eventStyle = {"cadastro": "concluida", "exclusão": "overdue", "alteração": "andamento"};
    item.append(badge(labels[row.action] ?? row.action, eventStyle[row.action] ?? "arquivada"));
    const date = element("time", row.created_at);
    date.dateTime = row.created_at.replace(" ", "T") + "Z";
    item.append(date, element("p", current?.title ?? labels[row.action] ?? row.action));
    list.append(item);
  }
  return list;
}

function todayRecord(record) {
  return record.status !== "arquivada" && (!record.due || record.due <= day());
}

function buildFilters(summary, trash, listRecords) {
  const toolbar = element("div");
  toolbar.className = "records-toolbar";
  const filters = element("div");
  filters.className = "filter-tabs";
  let options;
  if (path === "/cadastros" || trash) {
    options = (trash ? Object.keys(kinds) : auxiliaryKinds).map(value =>
      [value, kinds[value], (trash ? summary.deleted : summary.active)[value]]);
  } else if (path !== "/concluidas") {
    options = [["", "Todos"], ["pendente", "Pendentes"], ["andamento", "Em andamento"], ["concluida", "Concluídas"]];
  } else {
    options = [];
  }
  for (const [value, label, count] of options) {
    const isKind = path === "/cadastros" || trash;
    const button = action(label, async () => {
      if (isKind) kind = value;
      else statusFilter = value;
      await render();
    }, true);
    button.setAttribute("aria-pressed", String(value === (isKind ? kind : statusFilter)));
    if (count !== undefined) {
      const counter = element("span", count);
      counter.className = "tab-count";
      button.append(counter);
    }
    filters.append(button);
  }
  const search = element("input");
  search.type = "search";
  search.placeholder = "Buscar por título ou descrição…";
  search.setAttribute("aria-label", search.placeholder);
  search.value = searchQuery;
  search.oninput = () => {
    searchQuery = search.value;
    listRecords();
  };
  toolbar.append(filters, search);
  return toolbar;
}

async function render() {
  const version = ++renderVersion;
  const summary = await api("/items-summary?today=" + day());
  if (version !== renderVersion) return;
  updateNavCounts(summary);
  if (!workspace) return;
  const trash = path === "/lixeira";
  const history = path === "/historico";
  const data = await api(history ? "/history" : "/items/" + kind + (trash ? "?deleted=true" : ""));
  if (version !== renderVersion) return;

  workspace.replaceChildren();
  viewAction.replaceChildren();
  if (history) {
    setViewCount(data.length);
    workspace.append(data.length ? timeline(data) : element("p", "Nenhuma operação registrada."));
    return;
  }
  if (!trash && path !== "/concluidas") viewAction.append(action("+ Novo registro", () => editor()));
  const records = element("div");
  records.className = "records";
  function listRecords() {
    const query = searchQuery.trim().toLocaleLowerCase("pt-BR");
    const filtered = data.filter(record => {
      if (path === "/concluidas" && record.status !== "concluida") return false;
      if (path === "/" && !todayRecord(record)) return false;
      if (statusFilter && record.status !== statusFilter) return false;
      return [record.title, record.description].some(text => text.toLocaleLowerCase("pt-BR").includes(query));
    });
    records.replaceChildren(...filtered.map(record => recordCard(record, trash)));
    if (!filtered.length) records.append(element("p", "Nenhum registro encontrado."));
    setViewCount(filtered.length);
  }
  workspace.append(buildFilters(summary, trash, listRecords), records);
  listRecords();
}
