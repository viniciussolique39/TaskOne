const content = document.querySelector("#private-content");
const workspace = document.querySelector("#workspace");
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
      showLogin("login");
    }
    throw new Error(typeof data.detail === "string" ? data.detail : "Confira os campos informados.");
  }
  return data;
}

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

async function openWorkspace() {
  const session = await api("/account/session");
  showProfile(session);
  updateThemeChoices();
  document.querySelector("#auth-screen").hidden = true;
  document.querySelector("#portal-shell").hidden = false;
  content.hidden = false;
  await render();
  if (path === "/ajustes") await loadServerSettings();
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

