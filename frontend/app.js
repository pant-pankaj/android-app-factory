(() => {
  const tokenKey = "androidFactoryApiToken";
  const $ = (id) => document.getElementById(id);
  const state = { token: sessionStorage.getItem(tokenKey) || "", apps: [] };

  function setConnection(online, label) {
    $("connectionDot").classList.toggle("online", online);
    $("connectionText").textContent = label;
    $("apiStatus").textContent = online ? "API status: online" : "API status: disconnected";
    $("logoutButton").hidden = !state.token;
  }

  function message(id, text, success = false) {
    const node = $(id);
    node.textContent = text;
    node.classList.toggle("success", success);
  }

  async function api(path, options = {}) {
    const response = await fetch(`/api${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(state.token ? { Authorization: `Bearer ${state.token}` } : {}),
        ...(options.headers || {})
      }
    });
    const body = response.status === 204 ? null : await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body?.detail || `Request failed (${response.status})`);
    return body;
  }

  function make(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  const exportOptions = [
    ["source_code", "Complete source repository", true],
    ["build_artifacts", "Successful APK / AAB builds", true],
    ["project_documentation", "Handover document, technology and certificate details", true],
    ["visual_assets", "App icons, screenshots and image assets", true],
    ["build_inventory", "Build history and SHA-256 checksums", true],
    ["signing_keystore", "Private JKS keystore", false],
    ["signing_credentials", "Keystore and key passwords (sensitive)", false],
    ["public_certificate", "Public PEM certificate", false]
  ];

  function createExportPanel(app) {
    const panel = make("section", "export-panel");
    panel.append(make("h3", "", "Client handover export"));
    panel.append(make("p", "hint", "Choose individual assets or export everything. The ZIP is AES-256 encrypted. The archive passphrase is not stored by the Factory."));
    const options = make("div", "export-options");
    for (const [key, label, checked] of exportOptions) {
      const wrapper = make("label", "export-option");
      const checkbox = make("input");
      checkbox.type = "checkbox";
      checkbox.name = "exportAsset";
      checkbox.value = key;
      checkbox.checked = checked;
      wrapper.append(checkbox, make("span", "", label));
      options.append(wrapper);
    }
    panel.append(options);
    const actions = make("div", "app-actions");
    const selectedButton = make("button", "button button-quiet", "Download selected assets");
    const completeButton = make("button", "button button-primary", "Complete client package");
    selectedButton.type = completeButton.type = "button";
    selectedButton.addEventListener("click", () => {
      const assets = [...options.querySelectorAll('input[name="exportAsset"]:checked')].map(node => node.value);
      exportClientPackage(app, assets, false, selectedButton);
    });
    completeButton.addEventListener("click", () => exportClientPackage(app, [], true, completeButton));
    actions.append(selectedButton, completeButton);
    panel.append(actions);
    const status = make("p", "message", "");
    status.setAttribute("role", "status");
    panel.append(status);
    return panel;
  }

  async function exportClientPackage(app, assets, completePackage, button) {
    if (!completePackage && !assets.length) {
      message("createMessage", "Select at least one export item.");
      return;
    }
    const passphrase = window.prompt("Create an archive passphrase (minimum 12 characters). Keep it separate from the downloaded ZIP:");
    if (!passphrase) return;
    if (passphrase.length < 12) {
      message("createMessage", "The archive passphrase must be at least 12 characters.");
      return;
    }
    const confirmation = window.prompt("Re-enter the archive passphrase to confirm:");
    if (confirmation !== passphrase) {
      message("createMessage", "Passphrases did not match. No export was created.");
      return;
    }
    const originalText = button.textContent;
    button.disabled = true;
    button.textContent = "Preparing encrypted package…";
    const panel = button.closest(".export-panel");
    const status = panel.querySelector(".message");
    status.textContent = "Generating the client-specific export. Large source repositories may take a moment.";
    status.classList.remove("success");
    try {
      const response = await fetch(`/api/apps/${encodeURIComponent(app.id)}/export`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${state.token}`
        },
        body: JSON.stringify({ assets, complete_package: completePackage, passphrase })
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || `Export failed (${response.status})`);
      }
      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = `${app.package_id}-client-handover.zip`;
      document.body.append(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 30000);
      status.textContent = "Encrypted client package downloaded. Store the archive passphrase separately; it cannot be recovered by the Factory.";
      status.classList.add("success");
    } catch (error) {
      status.textContent = error.message;
    } finally {
      button.disabled = false;
      button.textContent = originalText;
    }
  }

  function renderApps() {
    const root = $("appsList");
    root.replaceChildren();
    if (!state.apps.length) {
      root.append(make("p", "empty", "No apps registered yet. Create your first app to get started."));
      return;
    }
    for (const app of state.apps) {
      const card = make("article", "app-card");
      const top = make("div", "app-card-top");
      const identity = make("div");
      identity.append(make("div", "app-name", app.name), make("div", "package", app.package_id));
      top.append(identity, make("span", "status", "Registered"));
      card.append(top);
      if (app.description) card.append(make("p", "description", app.description));
      const actions = make("div", "app-actions");
      const apk = make("button", "button button-quiet", "Queue APK");
      const aab = make("button", "button button-primary", "Queue AAB");
      apk.type = aab.type = "button";
      apk.addEventListener("click", () => queueBuild(app.id, "apk", apk));
      aab.addEventListener("click", () => queueBuild(app.id, "aab", aab));
      actions.append(apk, aab);
      card.append(actions);
      const jobArea = make("div", "jobs-area");
      jobArea.dataset.appId = app.id;
      card.append(jobArea);
      card.append(createExportPanel(app));
      root.append(card);
      loadJobs(app, jobArea);
    }
  }

  async function loadApps() {
    state.apps = await api("/apps");
    renderApps();
    setConnection(true, "Connected");
  }

  async function loadJobs(app, target) {
    const appId = app.id;
    try {
      const jobs = await api(`/apps/${encodeURIComponent(appId)}/jobs`);
      target.replaceChildren();
      for (const job of jobs.slice(0, 3)) {
        const line = make("p", "package", `Latest job: ${job.build_type.toUpperCase()} · ${job.status.toUpperCase()} · ${job.id.slice(0, 8)}`);
        target.append(line);
        if (job.github_run_url) {
          const runLink = make("a", "package", "Open GitHub Actions run");
          runLink.href = job.github_run_url;
          runLink.target = "_blank";
          runLink.rel = "noopener noreferrer";
          target.append(runLink);
        }
        if (job.status === "succeeded") {
          const download = make("button", "button button-quiet", "Download artifact");
          download.type = "button";
          download.addEventListener("click", async () => {
            download.disabled = true;
            try {
              const response = await fetch(`/api/jobs/${encodeURIComponent(job.id)}/artifact`, {
                headers: { Authorization: `Bearer ${state.token}` }
              });
              if (!response.ok) {
                const body = await response.json().catch(() => ({}));
                throw new Error(body.detail || "Artifact download failed");
              }
              const blob = await response.blob();
              const objectUrl = URL.createObjectURL(blob);
              const anchor = document.createElement("a");
              anchor.href = objectUrl;
              anchor.download = `${app.package_id}-${job.id}.${job.build_type}`;
              document.body.append(anchor);
              anchor.click();
              anchor.remove();
              URL.revokeObjectURL(objectUrl);
            } catch (error) {
              message("createMessage", error.message);
            } finally {
              download.disabled = false;
            }
          });
          target.append(download);
        }
      }
    } catch (error) {
      target.textContent = error.message;
    }
  }

  async function queueBuild(appId, buildType, button) {
    button.disabled = true;
    try {
      const job = await api(`/apps/${encodeURIComponent(appId)}/jobs`, {
        method: "POST",
        body: JSON.stringify({ build_type: buildType })
      });
      const target = document.querySelector(`.jobs-area[data-app-id="${CSS.escape(appId)}"]`);
      if (target) loadJobs(state.apps.find(item => item.id === appId) || { id: appId }, target);
      message("createMessage", `${buildType.toUpperCase()} build dispatched to GitHub Actions (${job.id.slice(0, 8)}). Refresh the workspace to update its status.`, true);
    } catch (error) {
      message("createMessage", error.message);
    } finally {
      button.disabled = false;
    }
  }

  $("authForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    state.token = $("apiToken").value.trim();
    try {
      await api("/apps");
      sessionStorage.setItem(tokenKey, state.token);
      $("apiToken").value = "";
      message("authMessage", "Connected to Android App Factory.", true);
      await loadApps();
    } catch (error) {
      state.token = "";
      sessionStorage.removeItem(tokenKey);
      setConnection(false, "Not connected");
      message("authMessage", error.message);
    }
  });

  $("logoutButton").addEventListener("click", () => {
    state.token = "";
    state.apps = [];
    sessionStorage.removeItem(tokenKey);
    $("appsList").replaceChildren(make("p", "empty", "Connect to load your apps."));
    setConnection(false, "Not connected");
    message("authMessage", "Disconnected.", true);
  });

  $("createAppForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const payload = Object.fromEntries(form.entries());
    for (const key of ["description", "source_repository"]) if (!payload[key]) delete payload[key];
    try {
      await api("/apps", { method: "POST", body: JSON.stringify(payload) });
      formElement.reset();
      message("createMessage", "App created. Private GitHub repository and signing credentials are configured.", true);
      await loadApps();
    } catch (error) {
      message("createMessage", error.message);
      if (error.message.includes("Failed to fetch")) {
        message("createMessage", "The request outcome is unknown. Refresh Your apps before trying again to avoid creating a duplicate.");
      }
    }
  });

  $("refreshButton").addEventListener("click", async () => {
    try { await loadApps(); message("authMessage", "Workspace refreshed.", true); }
    catch (error) { message("authMessage", error.message); setConnection(false, "Connection error"); }
  });

  if (state.token) {
    $("apiToken").value = state.token;
    loadApps().then(() => { $("apiToken").value = ""; }).catch((error) => {
      state.token = "";
      sessionStorage.removeItem(tokenKey);
      setConnection(false, "Not connected");
      message("authMessage", error.message);
    });
  } else {
    setConnection(false, "Not connected");
  }
  window.setInterval(() => {
    if (state.token && state.apps.length) {
      for (const app of state.apps) {
        const target = document.querySelector(`.jobs-area[data-app-id="${CSS.escape(app.id)}"]`);
        if (target) loadJobs(app, target);
      }
    }
  }, 15000);
})();