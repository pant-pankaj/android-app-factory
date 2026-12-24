(() => {
  const tokenKey = "androidFactoryApiToken";
  const userKey = "androidFactoryUser";
  const $ = (id) => document.getElementById(id);
  const technologyLabels = { native: "Native Android", flutter: "Flutter", maui: ".NET MAUI", react_native: "React Native", capacitor: "Ionic / Capacitor" };
  const state = { token: sessionStorage.getItem(tokenKey) || "", role: "", users: [], apps: [], page: 1, pageSize: 10, search: "", sort: "newest", expanded: new Set() };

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
    if (!response.ok) {
      const error = new Error(describeError(body?.detail) || `Request failed (${response.status})`);
      error.detail = body?.detail;
      throw error;
    }
    return body;
  }

  function describeError(detail) {
    if (!detail) return "";
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map(item => `${(item.loc || []).slice(1).join(" › ")}: ${item.msg}`).join("; ");
    const extra = (detail.problems || []).concat((detail.findings || []).map(f => f.message));
    return [detail.message, ...extra].filter(Boolean).join(" ");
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
    if (isAdmin()) {
      const checkButton = make("button", "button button-quiet", "Run separation check");
      checkButton.type = "button";
      checkButton.addEventListener("click", () => runSeparationCheck(app, panel, checkButton));
      actions.prepend(checkButton);
    }
    panel.append(actions);
    panel.append(make("div", "check-area"));
    const status = make("p", "message", "");
    status.setAttribute("role", "status");
    panel.append(status);
    return panel;
  }

  async function runSeparationCheck(app, panel, button) {
    const area = panel.querySelector(".check-area");
    setButtonLoading(button, true, "Checking…");
    try {
      const result = await api(`/apps/${encodeURIComponent(app.id)}/separation-check`);
      const box = make("div", "check-results");
      box.append(make("strong", "", result.ok ? "Separation check passed" : "Separation check found issues"));
      const list = make("ul");
      if (result.ok) list.append(make("li", "ok", `Nothing ties this app to you or to another client, and nothing is copied from another app${result.files_scanned ? ` (${result.files_scanned} source files scanned)` : ""}.`));
      for (const finding of result.findings) list.append(make("li", finding.level, finding.message));
      for (const note of result.notes) list.append(make("li", "", note));
      box.append(list);
      area.replaceChildren(box);
      panel.dataset.checked = result.ok ? "passed" : "issues";
      return result;
    } catch (error) {
      area.replaceChildren(make("p", "message", error.message));
      return null;
    } finally {
      setButtonLoading(button, false);
    }
  }

  async function exportClientPackage(app, assets, completePackage, button) {
    if (!completePackage && !assets.length) {
      message("createMessage", "Select at least one export item.");
      return;
    }
    const exportPanel = button.closest(".export-panel");
    if (isAdmin() && !exportPanel.dataset.checked) {
      const result = await runSeparationCheck(app, exportPanel, button);
      if (result && !result.ok) {
        exportPanel.querySelector(".message").textContent = "Review the issues above. Click the export button again to export anyway.";
        return;
      }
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
      !query || [app.name, app.package_id, app.description, app.source_repository, app.owner_display_name, technologyLabels[app.technology]]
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
      const nameLine = make("div", "app-name", app.name);
      nameLine.append(make("span", "badge tech", technologyLabels[app.technology] || "Native Android"));
      if (app.spec_id) nameLine.append(make("span", "badge owner", "Built from its spec"));
      if (isAdmin()) nameLine.append(make("span", app.owner_display_name ? "badge owner" : "badge", app.owner_display_name || "No client"));
      summaryIdentity.append(nameLine, make("div", "package", app.package_id));
      const summaryMeta = make("div", "app-summary-meta");
      summaryMeta.append(make("span", "status", "Registered"), make("span", "expand-hint", details.open ? "Hide details" : "View details"));
      summary.append(summaryIdentity, summaryMeta);
      details.append(summary);
      const body = make("div", "app-details-body");
      const identityPanel = make("div", "identity-profile");
      identityPanel.append(make("h4", "", "Application & signing identity"));
      identityPanel.append(make("p", "package", `System ID: ${app.id}`));
      identityPanel.append(make("p", "package", `Technology: ${technologyLabels[app.technology] || "Native Android"}`));
      if (app.spec_id && app.source_repository) identityPanel.append(make("p", "package", `Specification: spec/ folder in ${app.source_repository.replace("https://github.com/", "")}; also in the handover export`));
      if (isAdmin()) {
        const ownerRow = make("label", "package owner-row", "Client: ");
        const ownerSelect = make("select");
        ownerSelect.append(Object.assign(make("option", "", "No client (admins only)"), { value: "" }));
        clientOptions(ownerSelect, app.owner_user_id);
        ownerSelect.addEventListener("change", async () => {
          try {
            const updated = await api(`/apps/${encodeURIComponent(app.id)}/owner`, { method: "PUT", body: JSON.stringify({ owner_user_id: ownerSelect.value || null }) });
            Object.assign(app, updated);
            message("createMessage", `${app.name} is now assigned to ${updated.owner_display_name || "no client"}.`, true);
            renderApps(); loadUsers();
          } catch (error) { message("createMessage", error.message); }
        });
        ownerRow.append(ownerSelect);
        identityPanel.append(ownerRow);
      }
      identityPanel.append(make("p", "package", `Certificate owner: ${app.certificate_common_name || "Not recorded"} · ${app.certificate_organization || ""}`));
      identityPanel.append(make("p", "package", `Department: ${app.certificate_organizational_unit || "Not recorded"}`));
      identityPanel.append(make("p", "package", `Location: ${[app.certificate_city, app.certificate_state, app.certificate_country].filter(Boolean).join(", ") || "Not recorded"}`));
      identityPanel.append(make("p", "package", `Key alias: ${app.signing_key_alias || "Pending"} · RSA 3072 · JKS · X.509`));
      identityPanel.append(make("p", "package", `Certificate serial: ${app.certificate_serial_number || "Unavailable"}`));
      identityPanel.append(make("p", "package", `Certificate validity: ${app.certificate_validity_days || 10000} days · Registered: ${app.created_at ? new Date(app.created_at).toLocaleDateString() : "Unknown"}`));
      identityPanel.append(make("p", "package", `SHA-256 fingerprint: ${app.certificate_fingerprint_sha256 || "Unavailable"}`));
      body.append(identityPanel);
      if (app.has_specs && app.source_repository) {
        const specs = make("a", "package", "Open specifications on GitHub");
        specs.href = app.source_repository;
        specs.target = "_blank";
        specs.rel = "noopener noreferrer";
        body.append(specs);
      }
      if (app.description) body.append(make("p", "description", app.description));
      const actions = make("div", "app-actions");
      const apk = make("button", "button button-quiet", "Queue APK");
      const aab = make("button", "button button-primary", "Queue AAB");
      apk.type = aab.type = "button";
      apk.addEventListener("click", () => queueBuild(app.id, "apk", apk));
      aab.addEventListener("click", () => queueBuild(app.id, "aab", aab));
      actions.append(apk, aab);
      if (isAdmin()) body.append(actions);
      const jobArea = make("div", "jobs-area");
      jobArea.dataset.appId = app.id;
      body.append(jobArea);
      details.append(body);
      details.addEventListener("toggle", () => {
        if (details.open) {
          state.expanded.add(app.id);
          const target = details.querySelector(".jobs-area");
          if (target) loadJobs(app, target);
          if (isAdmin() && !details.querySelector(".publishing-panel")) body.append(createPublishingPanel(app));
          if (!details.querySelector(".export-panel")) body.append(createExportPanel(app));
        } else state.expanded.delete(app.id);
        const hint = details.querySelector(".expand-hint");
        if (hint) hint.textContent = details.open ? "Hide details" : "View details";
      });
      card.append(details);
      root.append(card);
      if (details.open) { loadJobs(app, jobArea); if (isAdmin()) body.append(createPublishingPanel(app)); body.append(createExportPanel(app)); }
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
    let matches = state.apps.filter(app => !query || [app.name, app.package_id, app.description, app.source_repository, app.owner_display_name, technologyLabels[app.technology]].some(value => String(value || "").toLowerCase().includes(query)));
    matches.sort((a,b) => state.sort === "name" ? a.name.localeCompare(b.name) : state.sort === "oldest" ? new Date(a.created_at)-new Date(b.created_at) : new Date(b.created_at)-new Date(a.created_at));
    matches.slice((state.page-1)*state.pageSize, state.page*state.pageSize).forEach(app => state.expanded.add(app.id));
    renderApps();
  });
  $("collapseAllButton").addEventListener("click", () => {
    const query = state.search.trim().toLowerCase();
    state.apps.filter(app => !query || [app.name, app.package_id, app.description, app.source_repository, app.owner_display_name, technologyLabels[app.technology]].some(value => String(value || "").toLowerCase().includes(query))).forEach(app => state.expanded.delete(app.id));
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

  const isAdmin = () => state.role === "admin";

  function applyRole() {
    $("createPanel").hidden = !isAdmin();
    $("clientsPanel").hidden = !isAdmin();
    $("specPanel").hidden = !isAdmin();
    if (isAdmin() && !state.samplesLoaded) loadSamples().catch(() => {});
    document.querySelector(".content-grid").classList.toggle("single", !isAdmin());
  }

  function clientOptions(select, selected) {
    const keep = select.querySelector('option[value=""]');
    select.replaceChildren(keep);
    for (const user of state.users.filter(u => u.role === "client")) {
      const option = make("option", "", `${user.display_name || user.username} (${user.username})${user.is_active ? "" : " · disabled"}`);
      option.value = user.id;
      option.selected = user.id === selected;
      select.append(option);
    }
  }

  async function loadUsers() {
    if (!isAdmin()) return;
    state.users = await api("/users");
    clientOptions($("appOwner"), $("appOwner").value);
    clientOptions($("briefOwner"), $("briefOwner").value);
    renderApps();  // refresh each app's client picker
    const list = $("clientsList");
    list.replaceChildren();
    const clients = state.users.filter(u => u.role === "client");
    if (!clients.length) { list.append(make("p", "hint", "No clients yet. Add one above, then pick them when you create an app.")); return; }
    for (const user of clients) {
      const row = make("div", "client-row");
      const count = state.apps.filter(a => a.owner_user_id === user.id).length;
      const name = make("span", "client-name", user.display_name || user.username);
      if (!user.is_active) name.append(make("span", "badge off", "disabled"));
      row.append(name, make("span", "client-meta", `username: ${user.username} · ${count} app${count === 1 ? "" : "s"} · last sign-in: ${user.last_login_at ? new Date(user.last_login_at).toLocaleString() : "never"}`));
      const toggle = make("button", "button button-quiet", user.is_active ? "Disable" : "Enable");
      toggle.type = "button";
      toggle.addEventListener("click", async () => {
        try { await api(`/users/${encodeURIComponent(user.id)}`, { method: "PATCH", body: JSON.stringify({ is_active: !user.is_active }) }); await loadUsers(); }
        catch (error) { message("clientMessage", error.message); }
      });
      const password = make("input");
      password.type = "password"; password.minLength = 12; password.placeholder = "New password"; password.autocomplete = "new-password";
      const reset = make("button", "button button-quiet", "Set password");
      reset.type = "button";
      reset.addEventListener("click", async () => {
        if (password.value.length < 12) { message("clientMessage", "Passwords need at least 12 characters."); return; }
        try {
          await api(`/users/${encodeURIComponent(user.id)}`, { method: "PATCH", body: JSON.stringify({ password: password.value }) });
          password.value = "";
          message("clientMessage", `Password changed for ${user.display_name || user.username}. They were signed out everywhere.`, true);
        } catch (error) { message("clientMessage", error.message); }
      });
      row.append(password, reset, toggle);
      list.append(row);
    }
  }

  $("clientForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const formElement = event.currentTarget;
    const payload = Object.fromEntries(new FormData(formElement).entries());
    const button = formElement.querySelector('button[type="submit"]');
    setButtonLoading(button, true, "Adding…");
    try {
      const user = await api("/users", { method: "POST", body: JSON.stringify(payload) });
      formElement.reset();
      message("clientMessage", `Client ${user.display_name || user.username} added. Share the username and password with them privately.`, true);
      await loadUsers();
      $("appOwner").value = user.id;
    } catch (error) {
      message("clientMessage", error.message);
    } finally {
      setButtonLoading(button, false);
    }
  });

  async function connectWith(token, label) {
    state.token = token;
    try {
      const me = await api("/auth/me");
      state.role = me.role;
      applyRole();
      await loadApps();
      await loadUsers();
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
    state.users = [];
    state.role = "";
    applyRole();
    $("createPanel").hidden = false;
    $("specPanel").hidden = true;
    sessionStorage.removeItem(tokenKey);
    sessionStorage.removeItem(userKey);
    $("appsList").replaceChildren(make("p", "empty", "Sign in to load your apps."));
    setConnection(false, "Not connected");
    message("authMessage", "Signed out.", true);
  });


  // ---------------------------------------------------------------- Step 1: client brief and specification
  const lines = (text) => String(text || "").split("\n").map(l => l.trim()).filter(Boolean);
  const list = (text) => String(text || "").split(",").map(v => v.trim()).filter(Boolean);
  const cells = (line) => line.split("|").map(v => v.trim());

  function readBrief(form) {
    const f = new FormData(form);
    const value = (name) => String(f.get(name) || "").trim();
    const brief = {
      client_name: value("client_name"), app_name: value("app_name"), purpose: value("purpose"),
      problem: value("problem"), audience: value("audience"), out_of_scope: lines(value("out_of_scope")),
      features: lines(value("features")).map(line => {
        const [name, priority, description, caps, entities, roles] = cells(line);
        return { name, priority: priority || "must", description: description || name, capabilities: list(caps), entities: list(entities), roles: list(roles) };
      }),
      user_roles: list(value("user_roles")).length ? list(value("user_roles")) : ["User"],
      screens: list(value("screens")),
      journeys: lines(value("journeys")).map(line => {
        const [name, role, steps, features] = cells(line);
        return { name, role: role || null, steps: String(steps || "").split(">").map(v => v.trim()).filter(Boolean), features: list(features) };
      }),
      entities: lines(value("entities")).map(line => {
        const [name, fields, sensitive, description] = cells(line);
        return { name, fields: list(fields), sensitive: /^(y|yes|true)$/i.test(sensitive || ""), description: description || null };
      }),
      brand: {
        primary_color: value("primary_color").toUpperCase(), secondary_color: value("secondary_color") || null,
        personality: value("personality"), font_preference: value("font_preference") || null,
        dark_mode: value("dark_mode"), tone_of_voice: value("tone_of_voice") || null,
      },
      target_devices: value("target_devices"), connectivity: value("connectivity"), backend: value("backend"),
      integrations: list(value("integrations")), authentication: value("authentication"),
      sensitive_data: list(value("sensitive_data")), languages: list(value("languages")).length ? list(value("languages")) : ["en"],
      accessibility_needs: list(value("accessibility_needs")), team_skills: list(value("team_skills")),
      existing_web_app: f.get("existing_web_app") === "on", future_platforms: list(value("future_platforms")),
      expected_users: value("expected_users"), analytics: value("analytics"), crash_reporting: f.get("crash_reporting") === "on",
      monetization: value("monetization"), store_category: value("store_category") || null,
      min_android_api: value("min_android_api") ? Number(value("min_android_api")) : null, notes: value("notes") || null,
    };
    return {
      brief,
      technology_override: value("technology_override") || null,
      override_reason: value("override_reason") || null,
      owner_user_id: value("owner_user_id") || null,
    };
  }

  function fillBrief(brief) {
    const form = $("briefForm");
    const set = (name, val) => {
      const node = form.elements[name];
      if (!node) return;
      if (node.type === "checkbox") node.checked = Boolean(val);
      else if (node.tagName === "SELECT" && (val === undefined || val === null || val === "")) node.selectedIndex = 0;
      else node.value = val ?? "";
    };
    const b = { user_roles: ["User"], languages: ["en"], ...brief };
    ["client_name", "app_name", "purpose", "problem", "audience", "target_devices", "connectivity", "backend", "authentication",
     "expected_users", "analytics", "monetization", "store_category", "notes", "min_android_api"].forEach(k => set(k, b[k]));
    set("out_of_scope", (b.out_of_scope || []).join("\n"));
    set("features", (b.features || []).map(x => [x.name, x.priority || "must", x.description, (x.capabilities || []).join(", "), (x.entities || []).join(", "), (x.roles || []).join(", ")].join(" | ")).join("\n"));
    set("journeys", (b.journeys || []).map(j => [j.name, j.role || "", (j.steps || []).join(" > "), (j.features || []).join(", ")].join(" | ")).join("\n"));
    set("entities", (b.entities || []).map(e => [e.name, (e.fields || []).join(", "), e.sensitive ? "yes" : "no", e.description || ""].join(" | ")).join("\n"));
    ["user_roles", "screens", "integrations", "sensitive_data", "languages", "accessibility_needs", "team_skills", "future_platforms"].forEach(k => set(k, (b[k] || []).join(", ")));
    set("existing_web_app", b.existing_web_app); set("crash_reporting", b.crash_reporting);
    const brand = b.brand || {};
    set("primary_color", (brand.primary_color || "#3355AA").toLowerCase()); set("secondary_color", brand.secondary_color || "");
    set("personality", brand.personality || "friendly"); set("font_preference", brand.font_preference || "");
    set("dark_mode", brand.dark_mode || "system"); set("tone_of_voice", brand.tone_of_voice || "");
    set("technology_override", ""); set("override_reason", "");
  }

  async function loadSamples() {
    const samples = await api("/specs/samples");
    state.samplesLoaded = true;
    const holder = $("sampleButtons");
    holder.replaceChildren();
    for (const sample of samples) {
      const button = make("button", "button button-quiet", `Sample: ${sample.brief.app_name}`);
      button.type = "button";
      button.addEventListener("click", () => { state.spec = null; $("specResult").hidden = true; fillBrief(sample.brief); message("specMessage", `Loaded the ${sample.brief.client_name} sample brief. Change anything, then draft.`, true); });
      holder.append(button);
    }
  }

  async function downloadSpec(spec, button) {
    setButtonLoading(button, true, "Preparing…");
    try {
      const response = await fetch(`/api/specs/${encodeURIComponent(spec.id)}/download`, { headers: { Authorization: `Bearer ${state.token}` } });
      if (!response.ok) throw new Error(`Download failed (${response.status})`);
      const url = URL.createObjectURL(await response.blob());
      const link = make("a"); link.href = url; link.download = `${spec.app_name.replace(/[^a-z0-9]+/gi, "-").toLowerCase()}-spec.zip`;
      document.body.append(link); link.click(); link.remove(); URL.revokeObjectURL(url);
    } catch (error) { message("specMessage", error.message); }
    finally { setButtonLoading(button, false); }
  }

  function renderSpec(spec) {
    state.spec = spec;
    const target = $("specResult");
    target.hidden = false;
    target.replaceChildren();
    const s = spec.summary;
    const summary = make("div", "spec-summary");
    const row = (label, text) => { const p = make("div"); p.append(make("b", "", `${label}: `), document.createTextNode(text)); return p; };
    const tech = spec.override_reason ? `${s.technology} (your choice; the brief pointed to ${technologyLabels[spec.recommended_technology]})` : s.technology;
    const look = make("div"); look.append(make("b", "", "Look: "));
    const swatch = make("span", "swatch"); swatch.style.background = s.primary_color; look.append(swatch, document.createTextNode(`${s.primary_color}, ${s.personality}`));
    summary.append(
      row("Status", spec.status === "draft" ? "Draft, waiting for your approval" : spec.status === "approved" ? `Approved by ${spec.approved_by}` : "Used for an app"),
      row("Technology", tech), row("Structure", `${s.pattern}; ${s.navigation.replace("_", " ")} navigation`),
      row("Data", s.data_strategy.replaceAll("_", " ")), look, row("Screens", s.screens.join(", ")),
      row("Libraries", s.dependencies.filter(d => d.status === "auto").flatMap(d => d.packages).join(", ") || "none, platform built-ins only"),
      row("Permissions", s.permissions.map(p => p.replace("android.permission.", "")).join(", ") || "none"),
    );
    target.append(summary);

    const checks = make("div", "check-results");
    if (spec.consistency.ok) checks.append(make("p", "ok", "The eight files agree with each other: every feature has a screen and a test, every library and permission is tied to a feature, and all colour pairs pass contrast."));
    else { checks.append(make("p", "error", "The files disagree. Fix the brief and draft again:")); const ul = make("ul"); spec.consistency.problems.forEach(p => ul.append(make("li", "error", p))); checks.append(ul); }
    target.append(checks);

    const reasons = {};
    if (spec.difference.length) {
      const box = make("div");
      box.append(make("p", "hint", "Close matches with earlier apps. Give a reason for each, or change the brief so this app fits its own client."));
      for (const finding of spec.difference) {
        const card = make("div", "finding");
        card.append(make("p", "", finding.message));
        const input = make("input"); input.placeholder = "Why both clients really need this (15+ characters)";
        input.value = spec.acknowledgements?.[finding.id]?.reason || "";
        input.disabled = spec.status !== "draft";
        reasons[finding.id] = input;
        card.append(input);
        box.append(card);
      }
      target.append(box);
    } else {
      target.append(make("p", "hint", "No close match with any earlier app."));
    }

    const docs = make("div", "spec-docs");
    for (const [name, text] of Object.entries(spec.documents)) {
      if (name === "spec.json") continue;
      const d = make("details"); d.append(make("summary", "", name), make("pre", "", text)); docs.append(d);
    }
    target.append(docs);

    const actions = make("div", "app-actions");
    const download = make("button", "button button-quiet", "Download the eight files");
    download.type = "button";
    download.addEventListener("click", () => downloadSpec(spec, download));
    actions.append(download);
    if (spec.status === "draft") {
      const approve = make("button", "button button-primary", "Approve specification");
      approve.type = "button";
      approve.disabled = !spec.consistency.ok;
      approve.addEventListener("click", async () => {
        const acknowledgements = Object.fromEntries(Object.entries(reasons).map(([id, input]) => [id, input.value.trim()]));
        setButtonLoading(approve, true, "Approving…");
        try {
          const approved = await api(`/specs/${encodeURIComponent(spec.id)}/approve`, { method: "POST", body: JSON.stringify({ acknowledgements }) });
          renderSpec(approved);
          useApprovedSpec(approved);
          message("specMessage", "Approved. Step 2 now uses this specification.", true);
        } catch (error) { message("specMessage", error.message); setButtonLoading(approve, false); }
      });
      actions.append(approve);
    }
    target.append(actions);
  }

  function useApprovedSpec(spec) {
    $("appSpecId").value = spec.id;
    $("appSpecStatus").textContent = `Using the approved specification for ${spec.app_name} (${spec.client_name}): ${spec.summary.technology}. The repository will hold its eight spec files and a project built from them.`;
    $("appName").value = spec.app_name;
    $("appTechnology").value = spec.technology;
    $("appSource").value = "spec";
    applySource();
    if (spec.owner_user_id) $("appOwner").value = spec.owner_user_id;
    if (!$("description").value) $("description").value = spec.brief.purpose;
  }

  function clearApprovedSpec() {
    $("appSpecId").value = "";
    $("appSpecStatus").textContent = "No approved specification yet. Draft and approve one in step 1, or choose another source below.";
    applySource();
  }

  $("briefForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = event.currentTarget.querySelector('button[type="submit"]');
    const payload = readBrief(event.currentTarget);
    setButtonLoading(button, true, "Designing this app…");
    try {
      const draft = state.spec?.status === "draft"
        ? await api(`/specs/${encodeURIComponent(state.spec.id)}`, { method: "PUT", body: JSON.stringify(payload) })
        : await api("/specs", { method: "POST", body: JSON.stringify(payload) });
      renderSpec(draft);
      message("specMessage", "Draft ready. Read the files, answer any close matches, then approve.", true);
    } catch (error) { message("specMessage", error.message); }
    finally { setButtonLoading(button, false); }
  });

  const sourceHints = {
    spec: "Uses the specification approved in step 1: its eight linked files plus a project built from it, so a signed APK or AAB can be built straight away.",
    spec_only: "Uses the specification approved in step 1, but writes only its eight files. Builds work once code is added.",
    new: "Creates a private repository with the eight specification files. Developers choose the structure, design and libraries that fit them.",
    scaffold: "Also adds the smallest project that builds, in the brand colours. It is a starting point, not a finished app.",
    existing: "The repository keeps its own code, specifications and build workflow."
  };

  function applySource() {
    const source = $("appSource").value;
    const existing = source === "existing";
    const fromSpec = source === "spec" || source === "spec_only";
    // A disabled fieldset is skipped by validation and by FormData.
    $("existingFields").hidden = $("existingFields").disabled = !existing;
    $("briefFields").hidden = $("briefFields").disabled = existing || fromSpec;
    $("appSpecStatus").hidden = !fromSpec;
    $("appName").readOnly = fromSpec && Boolean($("appSpecId").value);
    $("appTechnology").disabled = fromSpec && Boolean($("appSpecId").value);
    $("sourceHint").textContent = sourceHints[source];
    $("repositoryResult").replaceChildren();
  }

  function readHandBrief() {
    const brief = {};
    for (const field of document.querySelectorAll("#briefFields [data-brief]")) {
      const value = field.value.trim();
      if ("list" in field.dataset) brief[field.dataset.brief] = value.split("\n").map(line => line.trim()).filter(Boolean);
      else if (value) brief[field.dataset.brief] = value;
    }
    return brief;
  }

  $("appSource").addEventListener("change", applySource);
  $("createAppForm").addEventListener("reset", () => window.setTimeout(applySource));
  applySource();

  $("checkRepository").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const fields = [$("packageId"), $("sourceRepository")];
    if (!fields.every(field => field.reportValidity())) return;
    const target = $("repositoryResult");
    setButtonLoading(button, true, "Checking…");
    try {
      const result = await api("/apps/check-repository", {
        method: "POST",
        body: JSON.stringify({ source_repository: $("sourceRepository").value.trim(), technology: $("appTechnology").value, package_id: $("packageId").value.trim() })
      });
      const box = make("div", "check-results");
      box.append(make("strong", "", result.problems.length ? "Not ready to register" : "Ready to register"));
      const list = make("ul");
      for (const text of result.problems) list.append(make("li", "error", text));
      for (const text of result.warnings) list.append(make("li", "warning", text));
      box.append(list);
      target.replaceChildren(box);
    } catch (error) {
      target.replaceChildren(make("p", "message", error.message));
    } finally {
      setButtonLoading(button, false);
    }
  });

  $("createAppForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const payload = Object.fromEntries(form.entries());
    const submitButton = formElement.querySelector('button[type="submit"]');
    for (const key of ["description", "source_repository", "owner_user_id", "spec_id"]) if (!payload[key]) delete payload[key];
    const source = $("appSource").value;
    if (source === "spec" || source === "spec_only") {
      if (!payload.spec_id) {
        message("createMessage", "Draft and approve this client's specification in step 1 first, or choose another source.");
        return;
      }
      payload.name = $("appName").value;
      delete payload.technology;
      payload.include_scaffold = source === "spec";
    } else {
      delete payload.spec_id;
      if (source !== "existing") {
        payload.brief = readHandBrief();
        payload.include_scaffold = source === "scaffold";
      }
    }
    setButtonLoading(submitButton, true, "Creating app & signing identity…");
    try {
      await api("/apps", { method: "POST", body: JSON.stringify(payload) });
      formElement.reset();
      clearApprovedSpec();
      state.spec = null;
      $("specResult").hidden = true;
      message("createMessage", "App created with a new unique keystore, certificate, signing identity and System ID. Its private GitHub repository and signing credentials are configured.", true);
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