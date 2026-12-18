(() => {
  const tokenKey = "androidFactoryApiToken";
  const userKey = "androidFactoryUser";
  const $ = (id) => document.getElementById(id);
  const state = { token: sessionStorage.getItem(tokenKey) || "", apps: [], page: 1, pageSize: 10, search: "", sort: "newest", expanded: new Set() };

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

  function setButtonLoading(button, loading, label) {
    if (!button) return;
    if (loading) {
      if (!button.dataset.idleLabel) button.dataset.idleLabel = button.textContent.trim();
      button.disabled = true;
      button.setAttribute("aria-busy", "true");
      button.replaceChildren(make("span", "spinner", ""), document.createTextNode(" " + (label || "Working…")));
    } else {
      button.disabled = false;
      button.removeAttribute("aria-busy");
      button.textContent = button.dataset.idleLabel || label || "Done";
    }
  }

  function showSkeleton(target, count = 2) {
    target.replaceChildren();
    for (let i = 0; i < count; i++) {
      const skeleton = make("div", "skeleton-card");
      skeleton.setAttribute("aria-hidden", "true");
      skeleton.append(make("span", "skeleton-line skeleton-title"), make("span", "skeleton-line"), make("span", "skeleton-line skeleton-short"));
      target.append(skeleton);
    }
  }

  const exportOptions = [
    ["source_code", "Complete source repository", true],
    ["build_artifacts", "Successful APK / AAB builds", true],
    ["project_documentation", "Handover document, technology and certificate details", true],
    ["visual_assets", "Source repository icons and images", true],
    ["publishing_assets", "Google Play listing metadata, icon, feature graphic and screenshots", true],
    ["build_inventory", "Build history and SHA-256 checksums", true],
    ["client_signing_package", "Client signing package — original JKS + passwords + certificate + future-build guide (sensitive)", false],
    ["signing_keystore", "Original JKS keystore only", false],
    ["signing_credentials", "Raw JKS store password, key password and alias (sensitive)", false],
    ["signing_pkcs12", "Optional PKCS#12 conversion (.p12) + its password (sensitive)", false],
    ["public_certificate", "Public PEM certificate", false]
  ];

  function createExportPanel(app) {
    const panel = make("section", "export-panel");
    panel.append(make("h3", "", "Client handover export"));
    panel.append(make("p", "hint", "Choose individual assets or export everything. The dedicated Client signing package includes the original JKS, its actual passwords and alias, public certificate, and future-build guide. Optional PKCS#12 creates a genuine .p12 conversion and verifies its certificate fingerprint against the original JKS. Signing files are never included in Complete Package unless explicitly selected. Standard ZIP is not password-protected."));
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
    setButtonLoading(button, true, "Preparing ZIP…");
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
        body: JSON.stringify({ assets, complete_package: completePackage })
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
      status.textContent = "Standard ZIP downloaded. It opens in Windows File Explorer and WinRAR. It is not password-protected; private signing files are excluded from Complete Package unless selected separately.";
      status.classList.add("success");
    } catch (error) {
      status.textContent = error.message;
    } finally {
      setButtonLoading(button, false);
    }
  }

  function createPublishingPanel(app) {
    const panel = make("section", "publishing-panel");
    panel.append(make("h3", "", "Google Play Store listing"));
    panel.append(make("p", "hint", "Save listing details and upload real publishing images for this app. Assets are stored separately per app and included in its handover export."));
    const form = make("form", "publishing-form");
    const fields = [
      ["title", "Store title (30 characters)", "text", 30],
      ["short_description", "Short description (80 characters)", "text", 80],
      ["full_description", "Full description (4,000 characters)", "textarea", 4000],
      ["category", "Category", "text", 80],
      ["default_language", "Default language", "text", 20],
      ["developer_name", "Developer display name", "text", 100],
      ["support_email", "Support email", "email", 254],
      ["website", "Website URL", "url", 500],
      ["privacy_policy_url", "Privacy policy URL", "url", 500]
    ];
    const controls = {};
    for (const [key, label, type, max] of fields) {
      form.append(make("label", "", label));
      const input = type === "textarea" ? make("textarea") : make("input");
      if (type !== "textarea") input.type = type;
      input.name = key;
      input.maxLength = max;
      if (type === "textarea") input.rows = 5;
      input.placeholder = label;
      controls[key] = input;
      form.append(input);
    }
    const save = make("button", "button button-primary", "Save store listing details");
    save.type = "submit";
    form.append(save);
    const status = make("p", "message", "");
    status.setAttribute("role", "status");
    form.append(status);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      save.disabled = true;
      try {
        const metadata = Object.fromEntries(fields.map(([key]) => [key, controls[key].value.trim()]));
        await api(`/apps/${encodeURIComponent(app.id)}/publishing/metadata`, {
          method: "PUT", body: JSON.stringify(metadata)
        });
        status.textContent = "Store listing details saved for this app.";
        status.classList.add("success");
      } catch (error) {
        status.textContent = error.message;
        status.classList.remove("success");
      } finally { save.disabled = false; }
    });
    panel.append(form);

    const upload = make("div", "publishing-upload");
    upload.append(make("h4", "", "Upload publishing images"));
    const role = make("select");
    for (const [value, label] of [
      ["app_icon", "Play Store app icon — 512 × 512"],
      ["feature_graphic", "Feature graphic — 1024 × 500"],
      ["phone_screenshot", "Phone screenshot"],
      ["tablet_screenshot", "Tablet screenshot"],
      ["other", "Other publishing image"]
    ]) {
      const option = make("option", "", label);
      option.value = value;
      role.append(option);
    }
    const file = make("input");
    file.type = "file";
    file.accept = "image/png,image/jpeg,image/webp";
    const send = make("button", "button button-quiet", "Upload image");
    send.type = "button";
    const assetStatus = make("p", "message", "");
    send.addEventListener("click", async () => {
      if (!file.files || !file.files[0]) {
        assetStatus.textContent = "Choose a PNG, JPEG or WebP image first.";
        return;
      }
      const selected = file.files[0];
      if (selected.size > 15 * 1024 * 1024) {
        assetStatus.textContent = "Each image must be 15 MB or smaller.";
        return;
      }
      setButtonLoading(send, true, "Uploading…");
      try {
        const dataUrl = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(reader.result);
          reader.onerror = () => reject(new Error("Could not read selected image."));
          reader.readAsDataURL(selected);
        });
        const mime = selected.type;
        if (!["image/png", "image/jpeg", "image/webp"].includes(mime)) throw new Error("Use PNG, JPEG or WebP.");
        const bitmap = await createImageBitmap(selected);
        const dimensions = [bitmap.width, bitmap.height];
        bitmap.close();
        if (role.value === "app_icon" && (dimensions[0] !== 512 || dimensions[1] !== 512)) throw new Error("The Play Store icon must be exactly 512 × 512 pixels.");
        if (role.value === "feature_graphic" && (dimensions[0] !== 1024 || dimensions[1] !== 500)) throw new Error("The feature graphic must be exactly 1024 × 500 pixels.");
        if (role.value.includes("screenshot") && Math.min(...dimensions) < 320) throw new Error("Screenshots must be at least 320 pixels on each side.");
        await api(`/apps/${encodeURIComponent(app.id)}/publishing/assets`, {
          method: "POST",
          body: JSON.stringify({ role: role.value, filename: selected.name, mime_type: mime, content_base64: String(dataUrl).split(",")[1] })
        });
        file.value = "";
        assetStatus.textContent = "Image uploaded.";
        assetStatus.classList.add("success");
        await loadPublishingAssets(app, assetList);
      } catch (error) {
        assetStatus.textContent = error.message;
        assetStatus.classList.remove("success");
      } finally { setButtonLoading(send, false); }
    });
    upload.append(role, file, send, assetStatus);
    panel.append(upload);
    const assetList = make("div", "publishing-assets");
    panel.append(make("h4", "", "Saved assets"));
    panel.append(assetList);
    loadPublishingAssets(app, assetList);
    api(`/apps/${encodeURIComponent(app.id)}/publishing`).then(data => {
      for (const [key, input] of Object.entries(controls)) input.value = data.metadata?.[key] || (key === "title" ? app.name : "");
    }).catch(error => { status.textContent = error.message; });
    return panel;
  }

  async function loadPublishingAssets(app, target) {
    try {
      const data = await api(`/apps/${encodeURIComponent(app.id)}/publishing`);
      target.replaceChildren();
      if (!data.assets.length) {
        target.append(make("p", "hint", "No Play Store publishing images uploaded yet."));
        return;
      }
      for (const asset of data.assets) {
        const row = make("div", "publishing-asset-row");
        row.append(make("span", "", `${asset.role.replaceAll("_", " ")} · ${asset.filename} · ${Math.ceil(asset.size_bytes / 1024)} KB`));
        const remove = make("button", "button button-quiet", "Remove");
        remove.type = "button";
        remove.addEventListener("click", async () => {
          setButtonLoading(remove, true, "Removing…");
          try {
            await api(`/apps/${encodeURIComponent(app.id)}/publishing/assets/${encodeURIComponent(asset.id)}`, { method: "DELETE" });
            await loadPublishingAssets(app, target);
          } catch (error) {
            target.append(make("p", "message", error.message));
            setButtonLoading(remove, false);
          }
        });
        row.append(remove);
        target.append(row);
      }
    } catch (error) { target.replaceChildren(make("p", "message", error.message)); }
  }

  function renderApps() {
    const root = $("appsList");
    root.replaceChildren();
    const query = state.search.trim().toLowerCase();
    let filtered = state.apps.filter(app =>
      !query || [app.name, app.package_id, app.description, app.source_repository]
        .some(value => String(value || "").toLowerCase().includes(query))
    );
    filtered.sort((a, b) => state.sort === "name" ? a.name.localeCompare(b.name)
      : state.sort === "oldest" ? new Date(a.created_at) - new Date(b.created_at)
      : new Date(b.created_at) - new Date(a.created_at));
    const total = filtered.length;
    const pages = Math.max(1, Math.ceil(total / state.pageSize));
    state.page = Math.min(state.page, pages);
    const offset = (state.page - 1) * state.pageSize;
    const visible = filtered.slice(offset, offset + state.pageSize);
    $("appsCount").textContent = total === state.apps.length ? `${total} application${total === 1 ? "" : "s"}` : `${total} of ${state.apps.length} applications`;
    $("pageInfo").textContent = total ? `Showing ${offset + 1}–${Math.min(offset + visible.length, total)} of ${total} · Page ${state.page} of ${pages}` : "No matching applications";
    $("prevPage").disabled = state.page <= 1;
    $("nextPage").disabled = state.page >= pages;
    $("expandAllButton").disabled = visible.length === 0;
    $("collapseAllButton").disabled = visible.length === 0;
    if (!state.apps.length) { root.append(make("p", "empty", "No apps registered yet. Create your first app to get started.")); return; }
    if (!visible.length) { root.append(make("p", "empty", "No applications match your search. Try another app name or package ID.")); return; }
    for (const app of visible) {
      const card = make("article", "app-card");
      const details = make("details", "app-details");
      details.open = state.expanded.has(app.id);
      const summary = make("summary", "app-summary");
      const summaryIdentity = make("div", "app-summary-identity");
      summaryIdentity.append(make("div", "app-name", app.name), make("div", "package", app.package_id));
      const summaryMeta = make("div", "app-summary-meta");
      summaryMeta.append(make("span", "status", "Registered"), make("span", "expand-hint", details.open ? "Hide details" : "View details"));
      summary.append(summaryIdentity, summaryMeta);
      details.append(summary);
      const body = make("div", "app-details-body");
      const identityPanel = make("div", "identity-profile");
      identityPanel.append(make("h4", "", "Application & signing identity"));
      identityPanel.append(make("p", "package", `System ID: ${app.id}`));
      identityPanel.append(make("p", "package", `Certificate owner: ${app.certificate_common_name || "Not recorded"} · ${app.certificate_organization || ""}`));
      identityPanel.append(make("p", "package", `Department: ${app.certificate_organizational_unit || "Not recorded"}`));
      identityPanel.append(make("p", "package", `Location: ${[app.certificate_city, app.certificate_state, app.certificate_country].filter(Boolean).join(", ") || "Not recorded"}`));
      identityPanel.append(make("p", "package", `Key alias: ${app.signing_key_alias || "Pending"} · RSA 3072 · JKS · X.509`));
      identityPanel.append(make("p", "package", `Certificate serial: ${app.certificate_serial_number || "Unavailable"}`));
      identityPanel.append(make("p", "package", `Certificate validity: ${app.certificate_validity_days || 10000} days · Registered: ${app.created_at ? new Date(app.created_at).toLocaleDateString() : "Unknown"}`));
      identityPanel.append(make("p", "package", `SHA-256 fingerprint: ${app.certificate_fingerprint_sha256 || "Unavailable"}`));
      body.append(identityPanel);
      if (app.description) body.append(make("p", "description", app.description));
      const actions = make("div", "app-actions");
      const apk = make("button", "button button-quiet", "Queue APK");
      const aab = make("button", "button button-primary", "Queue AAB");
      apk.type = aab.type = "button";
      apk.addEventListener("click", () => queueBuild(app.id, "apk", apk));
      aab.addEventListener("click", () => queueBuild(app.id, "aab", aab));
      actions.append(apk, aab);
      body.append(actions);
      const jobArea = make("div", "jobs-area");
      jobArea.dataset.appId = app.id;
      body.append(jobArea);
      details.append(body);
      details.addEventListener("toggle", () => {
        if (details.open) {
          state.expanded.add(app.id);
          const target = details.querySelector(".jobs-area");
          if (target) loadJobs(app, target);
          if (!details.querySelector(".publishing-panel")) body.append(createPublishingPanel(app));
          if (!details.querySelector(".export-panel")) body.append(createExportPanel(app));
        } else state.expanded.delete(app.id);
        const hint = details.querySelector(".expand-hint");
        if (hint) hint.textContent = details.open ? "Hide details" : "View details";
      });
      card.append(details);
      root.append(card);
      if (details.open) { loadJobs(app, jobArea); body.append(createPublishingPanel(app), createExportPanel(app)); }
    }
  }

  function refreshAppView() { state.page = 1; renderApps(); }
  $("appSearch").addEventListener("input", event => { state.search = event.target.value; refreshAppView(); });
  $("appSort").addEventListener("change", event => { state.sort = event.target.value; refreshAppView(); });
  $("pageSize").addEventListener("change", event => { state.pageSize = Number(event.target.value) || 10; refreshAppView(); });
  $("prevPage").addEventListener("click", () => { state.page = Math.max(1, state.page - 1); renderApps(); });
  $("nextPage").addEventListener("click", () => { state.page += 1; renderApps(); });
  $("expandAllButton").addEventListener("click", () => {
    const query = state.search.trim().toLowerCase();
    let matches = state.apps.filter(app => !query || [app.name, app.package_id, app.description, app.source_repository].some(value => String(value || "").toLowerCase().includes(query)));
    matches.sort((a,b) => state.sort === "name" ? a.name.localeCompare(b.name) : state.sort === "oldest" ? new Date(a.created_at)-new Date(b.created_at) : new Date(b.created_at)-new Date(a.created_at));
    matches.slice((state.page-1)*state.pageSize, state.page*state.pageSize).forEach(app => state.expanded.add(app.id));
    renderApps();
  });
  $("collapseAllButton").addEventListener("click", () => {
    const query = state.search.trim().toLowerCase();
    state.apps.filter(app => !query || [app.name, app.package_id, app.description, app.source_repository].some(value => String(value || "").toLowerCase().includes(query))).forEach(app => state.expanded.delete(app.id));
    renderApps();
  });

  async function loadApps() {
    const root = $("appsList");
    if (!state.apps.length) showSkeleton(root, 3);
    $("refreshButton").classList.add("is-loading");
    $("refreshButton").disabled = true;
    try {
      state.apps = await api("/apps");
      renderApps();
      setConnection(true, sessionStorage.getItem(userKey) ? `Signed in as ${sessionStorage.getItem(userKey)}` : "Connected");
    } catch (error) {
      if (!state.apps.length) root.replaceChildren(make("p", "empty", error.message + " Use Retry or Refresh to try again."));
      throw error;
    } finally {
      $("refreshButton").classList.remove("is-loading");
      $("refreshButton").disabled = false;
    }
  }

  async function loadJobs(app, target) {
    const appId = app.id;
    if (!target.dataset.loaded) {
      target.replaceChildren(make("span", "inline-spinner"), make("span", "hint", "Loading build history…"));
    }
    try {
      const jobs = await api(`/apps/${encodeURIComponent(appId)}/jobs`);
      target.replaceChildren();
      target.dataset.loaded = "true";
      if (!jobs.length) target.append(make("p", "hint", "No builds have been queued for this app yet."));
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
      target.replaceChildren(make("p", "message", error.message), make("button", "button button-quiet", "Retry"));
      const retry = target.querySelector("button");
      retry.type = "button";
      retry.addEventListener("click", () => { delete target.dataset.loaded; loadJobs(app, target); });
    }
  }

  async function queueBuild(appId, buildType, button) {
    setButtonLoading(button, true, "Queuing…");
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
      setButtonLoading(button, false);
    }
  }

  async function connectWith(token, label) {
    state.token = token;
    try {
      await loadApps();
      sessionStorage.setItem(tokenKey, token);
      if (label) sessionStorage.setItem(userKey, label); else sessionStorage.removeItem(userKey);
      setConnection(true, label ? `Signed in as ${label}` : "Connected");
      message("authMessage", label ? `Signed in as ${label}.` : "Connected to Android App Factory.", true);
    } catch (error) {
      state.token = "";
      sessionStorage.removeItem(tokenKey);
      sessionStorage.removeItem(userKey);
      setConnection(false, "Not connected");
      throw error;
    }
  }

  $("authForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = event.currentTarget.querySelector('button[type="submit"]');
    setButtonLoading(button, true, "Signing in…");
    try {
      const session = await api("/auth/login", {
        method: "POST",
        body: JSON.stringify({ username: $("loginUsername").value.trim(), password: $("loginPassword").value })
      });
      $("loginPassword").value = "";
      await connectWith(session.token, session.username);
    } catch (error) {
      message("authMessage", error.message);
    } finally {
      setButtonLoading(button, false);
    }
  });

  $("tokenForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await connectWith($("apiToken").value.trim(), "");
      $("apiToken").value = "";
    } catch (error) {
      message("authMessage", error.message);
    }
  });

  $("logoutButton").addEventListener("click", () => {
    if (state.token) fetch("/api/auth/logout", { method: "POST", headers: { Authorization: `Bearer ${state.token}` } }).catch(() => {});
    state.token = "";
    state.apps = [];
    sessionStorage.removeItem(tokenKey);
    sessionStorage.removeItem(userKey);
    $("appsList").replaceChildren(make("p", "empty", "Sign in to load your apps."));
    setConnection(false, "Not connected");
    message("authMessage", "Signed out.", true);
  });

  $("createAppForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const payload = Object.fromEntries(form.entries());
    const submitButton = formElement.querySelector('button[type="submit"]');
    for (const key of ["description", "source_repository"]) if (!payload[key]) delete payload[key];
    setButtonLoading(submitButton, true, "Creating app & signing identity…");
    try {
      await api("/apps", { method: "POST", body: JSON.stringify(payload) });
      formElement.reset();
      message("createMessage", "App created with a new unique keystore, certificate, signing identity and System ID. Private GitHub repository and signing credentials are configured.", true);
      await loadApps();
    } catch (error) {
      message("createMessage", error.message);
      if (error.message.includes("Failed to fetch")) {
        message("createMessage", "The request outcome is unknown. Refresh Your apps before trying again to avoid creating a duplicate.");
      }
    } finally {
      setButtonLoading(submitButton, false);
    }
  });

  $("refreshButton").addEventListener("click", async () => {
    try { await loadApps(); message("authMessage", "Workspace refreshed.", true); }
    catch (error) { message("authMessage", error.message); setConnection(false, "Connection error"); }
  });

  if (state.token) {
    // A token saved by an older dashboard or an expired session: clear it quietly and show the sign-in form.
    connectWith(state.token, sessionStorage.getItem(userKey) || "").catch(() => message("authMessage", "Please sign in."));
  } else {
    setConnection(false, "Not connected");
  }
  window.setInterval(() => {
    if (state.token) document.querySelectorAll(".app-details[open] .jobs-area").forEach(target => {
      const app = state.apps.find(item => item.id === target.dataset.appId);
      if (app) loadJobs(app, target);
    });
  }, 15000);
})();