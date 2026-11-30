const loginScreen = document.querySelector("#auth-screen");
const loginForm = document.querySelector("#auth-form");
const loginFeedback = document.querySelector("#auth-feedback");
const recoveryBanner = document.querySelector("#recovery-banner");
const recoveryCode = document.querySelector("#generated-recovery-code");
const loginModes = {
  login: ["Bem-vindo de volta", "Acesse seu espaço de trabalho local do TaskOne.", "Senha", "Entrar"],
  setup: ["Primeiro acesso", "Crie sua conta local para começar a organizar suas tarefas.", "Crie uma senha (mín. 12 caracteres)", "Criar conta"],
  recover: ["Redefinir senha", "Informe seu usuário e a chave de recuperação salva.", "Nova senha", "Redefinir senha"],
};
let loginMode = "login";
let configured = true;

function byId(id) { return document.getElementById(id); }

function feedback(text) {
  loginFeedback.textContent = text;
  loginFeedback.classList.toggle("hidden", !text);
}

function showLogin(mode) {
  loginScreen.hidden = false;
  byId("portal-shell").hidden = true;
  loginMode = mode;
  feedback("");
  const isLogin = mode === "login";
  const isSetup = mode === "setup";
  const isRecover = mode === "recover";
  for (const value of Object.keys(loginModes)) {
    byId("tab-" + value).setAttribute("aria-pressed", String(value === mode));
  }
  byId("tab-setup").disabled = configured;
  byId("tab-recover").disabled = !configured;
  for (const [id, shown] of Object.entries({
    "field-name": isSetup, "field-confirm": !isLogin, "field-recovery": isRecover,
    "row-remember": isLogin, "link-forgot": isLogin && configured,
    "btn-auth-back": !isLogin && configured,
  })) byId(id).classList.toggle("hidden", !shown);
  byId("input-name").required = isSetup;
  byId("input-confirm").required = !isLogin;
  byId("input-recovery").required = isRecover;
  byId("input-password").autocomplete = isLogin ? "current-password" : "new-password";
  byId("input-confirm").autocomplete = "new-password";
  const [heading, subheading, label, submit] = loginModes[mode];
  byId("auth-heading").textContent = heading;
  byId("auth-subheading").textContent = subheading;
  byId("label-password").textContent = label;
  byId("btn-auth-submit").querySelector("span").textContent = submit;
}

for (const mode of Object.keys(loginModes)) {
  byId("tab-" + mode).onclick = () => showLogin(mode);
}
byId("link-forgot").onclick = () => showLogin("recover");
byId("btn-auth-back").onclick = () => showLogin("login");

function showPassword(visible) {
  byId("chk-show-pass").checked = visible;
  for (const id of ["input-password", "input-confirm"]) {
    byId(id).type = visible ? "text" : "password";
  }
  byId("eye-icon").parentElement.setAttribute("aria-pressed", String(visible));
}

byId("chk-show-pass").onchange = event => showPassword(event.target.checked);
byId("eye-icon").parentElement.onclick = () => showPassword(!byId("chk-show-pass").checked);
recoveryBanner.querySelector("button").onclick = async () => {
  try {
    await navigator.clipboard.writeText(recoveryCode.textContent);
    recoveryBanner.querySelector("button").textContent = "Chave copiada";
  } catch {
    feedback("Selecione a chave e copie manualmente.");
  }
};

function updateThemeLabel() {
  byId("auth-theme-label").textContent = {auto: "Automático", light: "Claro", dark: "Escuro"}[theme];
  byId("auth-theme-icon").textContent = {auto: "◐", light: "☼", dark: "☾"}[theme];
}

loginScreen.querySelector(".auth-theme button").onclick = () => {
  theme = themes[(themes.indexOf(theme) + 1) % themes.length];
  localStorage.setItem("taskone.theme", theme);
  applyTheme(theme);
  if (themeSelect) themeSelect.value = theme;
  updateThemeLabel();
};
updateThemeLabel();

fetch("/api/v1/health", {cache: "no-store", signal: AbortSignal.timeout(5000)})
  .then(async response => {
    if (!response.ok || (await response.json()).status !== "ok") throw new Error();
    byId("auth-status").textContent = "API conectada";
  })
  .catch(() => {
    byId("auth-status").textContent = "API indisponível";
    byId("auth-status").parentElement.classList.add("offline");
  });

loginForm.onsubmit = async event => {
  event.preventDefault();
  const button = byId("btn-auth-submit");
  button.disabled = true;
  feedback("");
  const {username, name, password, confirmation, recovery} = Object.fromEntries(new FormData(loginForm));
  try {
    if (loginMode !== "login" && password !== confirmation) throw new Error("As senhas precisam ser iguais.");
    if (loginMode === "login") {
      await api("/account/login", "POST", {username, password, remember: byId("input-remember").checked});
      recoveryCode.textContent = "";
      recoveryBanner.classList.add("hidden");
      loginForm.reset();
      showPassword(false);
      await openWorkspace();
    } else {
      const result = await api("/account/" + loginMode, "POST", {username, name, password, recovery});
      configured = true;
      loginForm.reset();
      showPassword(false);
      loginForm.elements.username.value = username;
      recoveryCode.textContent = result.recovery;
      recoveryBanner.classList.remove("hidden");
      showLogin("login");
    }
  } catch (error) {
    feedback(error.message);
  } finally {
    button.disabled = false;
  }
};

(async () => {
  try {
    configured = (await api("/account/state")).configured;
    if (configured) {
      try {
        await openWorkspace();
      } catch {
        showLogin("login");
      }
    } else {
      showLogin("setup");
    }
  } catch (error) {
    showLogin("login");
    feedback(error.message);
  }
})();
