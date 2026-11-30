const auth = document.querySelector("#auth");
const form = document.querySelector("#auth-form");
const content = document.querySelector("#private-content");
const workspace = document.querySelector("#workspace");
const message = document.querySelector("#auth-message");
const notice = document.querySelector("#notice");
const path = location.pathname;
const kinds = {
  tarefa: "Tarefas", lista: "Listas", projeto: "Projetos",
  categoria: "Categorias", etiqueta: "Etiquetas", lembrete: "Lembretes",
};
const statuses = {
  pendente: "Pendente", andamento: "Em andamento",
  concluida: "Concluída", arquivada: "Arquivada",
};
let kind = path === "/cadastros" ? "lista" : path === "/lembretes" ? "lembrete" : "tarefa";
let mode = "login";
let listingVersion = 0;

async function api(route, method = "GET", body) {
  const response = await fetch("/api/v1" + route, {
    method,
    cache: "no-store",
    headers: body === undefined ? {} : {"Content-Type": "application/json"},
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401 && !route.startsWith("/account/")) {
      content.hidden = true;
      setMode("login");
    }
    throw new Error(typeof data.detail === "string" ? data.detail : "Confira os campos informados.");
  }
  return data;
}

function setMode(value) {
  mode = value;
  auth.hidden = false;
  document.querySelector("#name-row").hidden = value !== "setup";
  document.querySelector("#confirm-row").hidden = value === "login";
  document.querySelector("#recovery-row").hidden = value !== "recover";
  document.querySelector("#remember-row").hidden = value !== "login";
  document.querySelector("#recover").hidden = value === "setup";
  document.querySelector("#recover").textContent = value === "recover" ? "Voltar" : "Recuperar senha";
  const label = {setup: "Criar conta", login: "Entrar", recover: "Redefinir senha"}[value];
  document.querySelector("#auth-title").textContent = label;
  document.querySelector("#submit-auth").textContent = label;
}

document.querySelector("#recover").onclick = () => {
  message.textContent = "";
  setMode(mode === "recover" ? "login" : "recover");
};
document.querySelector("#show-password").onchange = event => {
  form.elements.password.type = event.target.checked ? "text" : "password";
  form.elements.confirmation.type = form.elements.password.type;
};
form.onsubmit = async event => {
  event.preventDefault();
  const submit = document.querySelector("#submit-auth");
  submit.disabled = true;
  message.textContent = "";
  const {username, name, password, confirmation, recovery} = Object.fromEntries(new FormData(form));
  try {
    if (mode !== "login" && password !== confirmation) throw new Error("As senhas precisam ser iguais.");
    if (mode === "login") {
      await api("/account/login", "POST", {username, password, remember: form.elements.remember.checked});
      form.reset();
      await openWorkspace();
    } else {
      const result = await api("/account/" + mode, "POST", {username, name, password, recovery});
      form.reset();
      form.elements.username.value = username;
      setMode("login");
      message.textContent = "Guarde sua chave de recuperação: " + result.recovery;
    }
  } catch (error) {
    message.textContent = error.message;
  } finally {
    submit.disabled = false;
  }
};

function element(tag, text) {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = text;
  return result;
}

function action(label, callback, secondary = false) {
  const button = element("button", label);
  button.type = "button";
  if (secondary) button.className = "secondary";
  button.onclick = async () => {
    button.disabled = true;
    notice.textContent = "";
    try {
      await callback();
    } catch (error) {
      notice.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  };
  return button;
}

function field(parent, label, node, name) {
  const wrapper = element("label", label);
  node.name = name;
  wrapper.append(node);
  parent.append(wrapper);
  return node;
}

function select(options, current) {
  const node = element("select");
  for (const [value, label] of Object.entries(options)) {
    const option = element("option", label);
    option.value = value;
    node.append(option);
  }
  node.value = current;
  return node;
}

function editor(record) {
  const dialog = element("dialog");
  let operationId = crypto.randomUUID();
  let previousPayload = "";
  const editorForm = element("form");
  editorForm.append(element("h2", record ? "Editar registro" : "Novo registro"));
  const title = field(editorForm, "Título", element("input"), "title");
  title.required = true;
  title.maxLength = 160;
  title.value = record?.title ?? "";
  const description = field(editorForm, "Descrição", element("textarea"), "description");
  description.maxLength = 4000;
  description.value = record?.description ?? "";
  const due = field(editorForm, "Data", element("input"), "due");
  due.type = "date";
  due.value = record?.due ?? "";
  field(editorForm, "Situação", select(statuses, record?.status ?? "pendente"), "status");
  const controls = element("div");
  controls.className = "actions";
  const save = element("button", "Salvar");
  controls.append(save, action("Cancelar", () => dialog.close(), true));
  const errorMessage = element("p");
  errorMessage.setAttribute("role", "status");
  editorForm.append(controls, errorMessage);
  editorForm.onsubmit = async event => {
    event.preventDefault();
    save.disabled = true;
    const body = Object.fromEntries(new FormData(editorForm));
    body.due ||= null;
    try {
      if (record) {
        body.version = record.version;
      } else {
        const payload = JSON.stringify(body);
        if (previousPayload && previousPayload !== payload) operationId = crypto.randomUUID();
        previousPayload = payload;
        body.operation_id = operationId;
      }
      await api("/items/" + kind + (record ? "/" + record.id : ""), record ? "PUT" : "POST", body);
      dialog.close();
      await render();
    } catch (error) {
      errorMessage.textContent = error.message;
    } finally {
      save.disabled = false;
    }
  };
  dialog.append(editorForm);
  dialog.addEventListener("close", () => dialog.remove(), {once: true});
  workspace.append(dialog);
  dialog.showModal();
}

async function moveToTrash(record, deleted) {
  await api("/items/" + kind + "/" + record.id + "/trash", "PATCH", {
    deleted,
    version: record.version,
  });
  await render();
}

function day() {
  const now = new Date();
  return [now.getFullYear(), now.getMonth() + 1, now.getDate()]
    .map(part => String(part).padStart(2, "0")).join("-");
}

async function render() {
  if (!workspace) return;
  const version = ++listingVersion;
  const selectedKind = kind;
  const history = path === "/historico";
  const trash = path === "/lixeira";
  const data = await api(history ? "/history" : "/items/" + selectedKind + (trash ? "?deleted=true" : ""));
  if (version !== listingVersion) return;
  workspace.replaceChildren();
  if (history) {
    const list = element("ul");
    for (const row of data) {
      const snapshot = JSON.parse(row.current ?? "null");
      list.append(element("li", [row.created_at, row.action, snapshot?.title].filter(Boolean).join(" · ")));
    }
    workspace.append(data.length ? list : element("p", "Nenhuma operação registrada."));
    return;
  }
  const controls = element("div");
  controls.className = "actions";
  if (path === "/cadastros" || trash) {
    const options = path === "/cadastros" ? Object.fromEntries(
      Object.entries(kinds).filter(([key]) => !["tarefa", "lembrete"].includes(key))
    ) : kinds;
    const category = field(controls, "Tipo de registro", select(options, kind), "kind");
    category.onchange = async () => {
      kind = category.value;
      try {
        await render();
      } catch (error) {
        notice.textContent = error.message;
      }
    };
  }
  if (!trash && path !== "/concluidas") controls.append(action("Novo registro", () => editor()));
  workspace.append(controls);
  const records = data.filter(record => {
    if (path === "/concluidas") return record.status === "concluida";
    if (path === "/") return record.status !== "arquivada" && (!record.due || record.due <= day());
    return true;
  });
  if (!records.length) workspace.append(element("p", "Nenhum registro nesta tela."));
  for (const record of records) {
    const row = element("article");
    row.className = "record";
    row.append(element("h2", record.title), element("p", record.description));
    row.append(element("p", [statuses[record.status], record.due].filter(Boolean).join(" · ")));
    const buttons = element("div");
    buttons.className = "actions";
    if (trash) {
      buttons.append(action("Restaurar", () => moveToTrash(record, false), true));
    } else {
      buttons.append(action("Editar", () => editor(record), true));
      buttons.append(action("Mover para lixeira", () => moveToTrash(record, true), true));
    }
    row.append(buttons);
    workspace.append(row);
  }
}

async function openWorkspace() {
  await api("/account/session");
  auth.hidden = true;
  content.hidden = false;
  await render();
}

document.querySelector("#logout").onclick = async () => {
  try {
    await api("/account/logout", "POST");
    location.reload();
  } catch (error) {
    if (error.message.includes("Sessão")) location.reload();
    else notice.textContent = error.message;
  }
};

(async () => {
  try {
    const state = await api("/account/state");
    if (!state.configured) setMode("setup");
    else {
      try {
        await openWorkspace();
      } catch (error) {
        setMode("login");
        if (!error.message.includes("Entre")) message.textContent = error.message;
      }
    }
  } catch (error) {
    content.hidden = false;
    notice.textContent = error.message;
  }
})();
