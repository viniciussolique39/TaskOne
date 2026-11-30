const themeSelect = document.querySelector("#theme");
const themes = ["auto", "light", "dark"];
let theme = localStorage.getItem("taskone.theme");
if (!themes.includes(theme)) theme = "auto";

function applyTheme(value) {
  document.documentElement.dataset.theme = value;
}

applyTheme(theme);
if (themeSelect) {
  themeSelect.value = theme;
  themeSelect.addEventListener("change", () => {
    const value = themeSelect.value;
    localStorage.setItem("taskone.theme", value);
    applyTheme(value);
  });
}

const status = document.querySelector("#status");
fetch("/api/v1/health", { cache: "no-store", signal: AbortSignal.timeout(5000) })
  .then(async response => {
    if (!response.ok || (await response.json()).status !== "ok") {
      throw new Error("API indisponível");
    }
    status.textContent = "API conectada";
    status.dataset.state = "online";
  })
  .catch(() => {
    status.textContent = "API indisponível";
    status.dataset.state = "offline";
  });
