(() => {
  const urlParams = new URLSearchParams(window.location.search);
  let sessionId = urlParams.get("session_id") || localStorage.getItem("aff_session_id") || `sess_${Math.random().toString(36).slice(2, 10)}`;
  localStorage.setItem("aff_session_id", sessionId);

  const chatMessages = document.getElementById("chatMessages");
  const welcomeView = document.getElementById("welcomeView");
  const chatScroll = document.getElementById("chatScroll");
  const promptInput = document.getElementById("promptInput");
  const sendBtn = document.getElementById("sendBtn");
  const uploadBtn = document.getElementById("uploadBtn");
  const uploadInput = document.getElementById("uploadInput");
  const slashMenu = document.getElementById("slashMenu");
  const newChatBtn = document.getElementById("newChatBtn");

  // Preview Drawer
  const previewDrawer = document.getElementById("previewDrawer");
  const drawerFilename = document.getElementById("drawerFilename");
  const drawerVersionBadge = document.getElementById("drawerVersionBadge");
  const drawerDownloadBtn = document.getElementById("drawerDownloadBtn");
  const drawerContent = document.getElementById("drawerContent");
  const drawerCloseBtn = document.getElementById("drawerCloseBtn");

  let directives = [];
  let isStreaming = false;
  let currentPreviewData = null;
  let activeDrawerTab = "preview";

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function renderMarkdownBasic(md) {
    let html = escapeHtml(md);
    html = html.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, "<pre><code>$2</code></pre>");
    html = html.replace(/```([\s\S]*?)```/g, "<pre><code>$1</code></pre>");
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    html = html.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/^### (.+)$/gm, "<h4>$1</h4>");
    html = html.replace(/^## (.+)$/gm, "<h3>$1</h3>");
    html = html.replace(/^# (.+)$/gm, "<h2>$1</h2>");
    html = html.replace(/\n/g, "<br/>");
    return html;
  }

  function renderRichMarkdownWithInlineHtml(container, mdText) {
    container.innerHTML = "";
    const parts = String(mdText || "").split(/(```html\s*\n[\s\S]*?```)/gi);
    for (const part of parts) {
      const m = part.match(/^```html\s*\n([\s\S]*?)```$/i);
      if (m) {
        const rawHtml = m[1];
        const wrap = document.createElement("div");
        wrap.style.position = "relative";
        wrap.style.margin = "10px 0";

        const host = document.createElement("div");
        host.className = "inline-html-view";
        host.innerHTML = rawHtml;
        host.querySelectorAll("button[data-prompt]").forEach((btn) => {
          btn.classList.add("btn", "btn-sm");
          btn.style.margin = "4px 6px 4px 0";
          btn.addEventListener("click", () => sendTask(btn.getAttribute("data-prompt")));
        });
        host.querySelectorAll("script").forEach((oldScript) => {
          const s = document.createElement("script");
          s.textContent = oldScript.textContent;
          oldScript.replaceWith(s);
        });
        wrap.appendChild(host);
        container.appendChild(wrap);
      } else if (part.trim()) {
        const span = document.createElement("div");
        span.innerHTML = renderMarkdownBasic(part);
        container.appendChild(span);
      }
    }
  }

  function scrollToBottom() {
    chatScroll.scrollTop = chatScroll.scrollHeight;
  }

  async function loadDirectives() {
    try {
      const res = await fetch("/api/directives");
      const data = await res.json();
      directives = data.directives || [];
    } catch {}
  }

  async function loadConversation() {
    try {
      const res = await fetch(`/api/session/${encodeURIComponent(sessionId)}/conversation`);
      const data = await res.json();
      if (data.messages && data.messages.length > 0) {
        if (welcomeView) welcomeView.style.display = "none";
        for (const msg of data.messages) {
          if (msg.role === "user") {
            appendUserMessage(msg.content);
          } else {
            const turn = createAssistantTurn();
            if (msg.steps && msg.steps.length) {
              for (const st of msg.steps) {
                turn.addStep(st);
              }
              turn.markActivityComplete(msg.steps.length);
            }
            turn.setText(msg.content || "");
            if (msg.widgets) {
              msg.widgets.forEach((w) => turn.addWidget(w));
            }
            if (msg.artifacts) {
              turn.renderArtifacts(msg.artifacts);
            }
          }
        }
        scrollToBottom();
      }
    } catch {}
  }

  function appendUserMessage(text) {
    if (welcomeView) welcomeView.style.display = "none";
    const row = document.createElement("div");
    row.className = "msg-row user";
    row.innerHTML = `<div class="user-bubble">${escapeHtml(text)}</div>`;
    chatMessages.appendChild(row);
    scrollToBottom();
  }

  function createAssistantTurn() {
    if (welcomeView) welcomeView.style.display = "none";
    const row = document.createElement("div");
    row.className = "msg-row assistant";
    row.innerHTML = `
      <div class="assistant-avatar">A</div>
      <div class="assistant-body">
        <div class="activity-card" style="display:none;">
          <div class="activity-header">
            <div class="activity-header-left">
              <span class="pulse-dot running"></span>
              <span class="activity-title">Working on task...</span>
            </div>
            <span class="activity-count" style="color:#64748b;">0 steps ▾</span>
          </div>
          <div class="activity-steps"></div>
        </div>
        <div class="interactive-slot"></div>
        <div class="answer-text"></div>
        <div class="widgets-slot"></div>
        <div class="artifacts-slot"></div>
      </div>
    `;
    chatMessages.appendChild(row);

    const activityCard = row.querySelector(".activity-card");
    const activityHeader = row.querySelector(".activity-header");
    const activitySteps = row.querySelector(".activity-steps");
    const activityTitle = row.querySelector(".activity-title");
    const activityCount = row.querySelector(".activity-count");
    const pulseDot = row.querySelector(".pulse-dot");
    const answerEl = row.querySelector(".answer-text");
    const widgetsSlot = row.querySelector(".widgets-slot");
    const artifactsSlot = row.querySelector(".artifacts-slot");
    const interactiveSlot = row.querySelector(".interactive-slot");

    activityHeader.addEventListener("click", () => {
      activitySteps.style.display = activitySteps.style.display === "none" ? "block" : "none";
    });

    let stepCount = 0;
    let accumulatedText = "";
    const stepNodes = new Map();

    return {
      addStep(step) {
        activityCard.style.display = "block";
        if (stepNodes.has(step.id)) {
          const node = stepNodes.get(step.id);
          const dur = step.duration_sec != null ? `${step.duration_sec}s ✓` : "✓";
          node.querySelector(".step-dur").textContent = dur;
          return;
        }
        stepCount += 1;
        activityCount.textContent = `${stepCount} step${stepCount === 1 ? "" : "s"} ▾`;
        const el = document.createElement("div");
        el.className = "activity-step";
        el.innerHTML = `
          <span>⚡ ${escapeHtml(step.title || step.tool_name || "Step")}</span>
          <span class="step-dur" style="color:#16a34a;">${step.duration_sec != null ? `${step.duration_sec}s ✓` : "..."}</span>
        `;
        activitySteps.appendChild(el);
        stepNodes.set(step.id, el);
        scrollToBottom();
      },
      addThought(thought) {
        activityCard.style.display = "block";
        let lastThought = activitySteps.querySelector(".activity-thought:last-child");
        if (!lastThought) {
          lastThought = document.createElement("div");
          lastThought.className = "activity-thought";
          activitySteps.appendChild(lastThought);
        }
        lastThought.textContent += thought;
        scrollToBottom();
      },
      markActivityComplete(count) {
        if (stepCount === 0 && !count) return;
        activityCard.style.display = "block";
        pulseDot.classList.remove("running");
        activityTitle.textContent = "Task activity complete";
        const n = count || stepCount;
        activityCount.textContent = `${n} step${n === 1 ? "" : "s"} ›`;
        activitySteps.style.display = "none";
      },
      appendDelta(delta) {
        accumulatedText += delta;
        answerEl.innerHTML = renderMarkdownBasic(accumulatedText);
        scrollToBottom();
      },
      setText(full) {
        accumulatedText = full;
        renderRichMarkdownWithInlineHtml(answerEl, full);
        scrollToBottom();
      },
      addWidget(widget) {
        const card = document.createElement("div");
        card.className = "gen-ui-card";
        const frame = document.createElement("iframe");
        frame.className = "gen-ui-frame";
        frame.sandbox = "allow-scripts";
        frame.srcdoc = widget.html || "";
        frame.onload = () => {
          try {
            const h = frame.contentDocument?.body?.scrollHeight;
            if (h) frame.style.height = Math.min(680, Math.max(240, h + 24)) + "px";
          } catch {}
        };
        card.appendChild(frame);
        widgetsSlot.appendChild(card);
        scrollToBottom();
      },
      renderArtifacts(artifacts) {
        if (!artifacts || artifacts.length === 0) return;
        artifactsSlot.innerHTML = `<div class="generated-files-section"><div class="generated-files-label">Generated Files</div></div>`;
        const sec = artifactsSlot.querySelector(".generated-files-section");
        for (const art of artifacts) {
          const isImg = art.category === "Image";
          const chip = document.createElement("div");
          chip.className = "file-chip-card";
          chip.innerHTML = `
            <div class="file-chip-left">
              <div class="file-type-icon ${isImg ? "img" : ""}">${isImg ? "🖼" : "📄"}</div>
              <div>
                <div class="file-chip-name">${escapeHtml(art.path)}</div>
                <span class="file-chip-cat">${escapeHtml(art.category || "File")}</span>
              </div>
            </div>
            <div class="file-chip-actions">
              <button class="circle-btn preview-btn" title="Preview">👁</button>
              <a class="circle-btn primary" href="/api/files/${encodeURIComponent(art.path)}?download=1" download title="Download">⬇</a>
            </div>
          `;
          chip.querySelector(".preview-btn").addEventListener("click", () => openPreviewDrawer(art.path));
          sec.appendChild(chip);
        }
        scrollToBottom();
      },
      showInteractiveBanner(htmlContent) {
        const div = document.createElement("div");
        div.className = "interactive-banner";
        div.innerHTML = htmlContent;
        interactiveSlot.appendChild(div);
        scrollToBottom();
        return div;
      },
    };
  }

  async function sendTask(taskText, extraBody = {}) {
    const trimmed = (taskText || "").trim();
    if (!trimmed || isStreaming) return;
    isStreaming = true;
    sendBtn.textContent = "■";
    sendBtn.title = "Cancel";

    appendUserMessage(trimmed);
    const turn = createAssistantTurn();

    try {
      const response = await fetch("/api/task/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ task: trimmed, session_id: sessionId, ...extraBody }),
      });

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let sawPartialText = false;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split("\n\n");
        buffer = blocks.pop() || "";

        for (const block of blocks) {
          if (!block.trim() || block.startsWith(":")) continue;
          let evType = "message";
          let evData = {};
          for (const line of block.split("\n")) {
            if (line.startsWith("event:")) evType = line.slice(6).trim();
            else if (line.startsWith("data:")) {
              try { evData = JSON.parse(line.slice(5).trim()); } catch {}
            }
          }

          if (evType === "thought_delta") {
            turn.addThought(evData.text || "");
          } else if (evType === "text_delta") {
            if (evData.partial) {
              sawPartialText = true;
              turn.appendDelta(evData.text || "");
            } else if (!sawPartialText && evData.text) {
              turn.setText(evData.text);
            }
          } else if (evType === "tool_call" || evType === "tool_result") {
            if (evData.step) turn.addStep(evData.step);
          } else if (evType === "inline_html") {
            turn.addWidget(evData);
          } else if (evType === "artifact" && evData.artifact) {
            turn._liveArtifacts = turn._liveArtifacts || [];
            turn._liveArtifacts = turn._liveArtifacts.filter(a => a.path !== evData.artifact.path);
            turn._liveArtifacts.push(evData.artifact);
            turn.renderArtifacts(turn._liveArtifacts);
          } else if (evType === "hitl") {
            const box = turn.showInteractiveBanner(`
              <div><strong>Approval Required:</strong> ${escapeHtml(evData.reason || evData.tool_name)}</div>
              <div style="margin-top:8px; display:flex; gap:8px;">
                <button class="btn btn-sm btn-primary hitl-yes">Approve</button>
                <button class="btn btn-sm hitl-no">Deny</button>
              </div>
            `);
            box.querySelector(".hitl-yes").onclick = () => fetch("/api/task/hitl", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ request_id: evData.request_id, approved: true }) });
            box.querySelector(".hitl-no").onclick = () => fetch("/api/task/hitl", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ request_id: evData.request_id, approved: false }) });
          } else if (evType === "clarify") {
            const box = turn.showInteractiveBanner(`
              <div><strong>Clarifying Question:</strong> ${escapeHtml(evData.question)}</div>
              <div style="margin-top:8px; display:flex; gap:8px;">
                <input class="input clarify-ans" placeholder="Type your answer..." />
                <button class="btn btn-sm btn-primary clarify-send">Reply</button>
              </div>
            `);
            box.querySelector(".clarify-send").onclick = () => {
              const ans = box.querySelector(".clarify-ans").value;
              fetch("/api/task/clarify", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ question_id: evData.question_id, answer: ans }) });
            };
          } else if (evType === "limit") {
            const box = turn.showInteractiveBanner(`
              <div><strong>Tool Call Limit Reached:</strong> ${escapeHtml(evData.message)}</div>
              <div style="margin-top:8px; display:flex; gap:8px;">
                <button class="btn btn-sm btn-primary lim-yes">Continue</button>
                <button class="btn btn-sm lim-no">Stop</button>
              </div>
            `);
            box.querySelector(".lim-yes").onclick = () => fetch("/api/task/continue", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ session_id: sessionId, approve: true }) });
            box.querySelector(".lim-no").onclick = () => fetch("/api/task/continue", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ session_id: sessionId, approve: false }) });
          } else if (evType === "goal_plan" && evData.plan?.status === "awaiting_approval") {
            const box = turn.showInteractiveBanner(`
              <div><strong>Goal Plan:</strong> ${escapeHtml(evData.plan.objective)}</div>
              <div style="margin-top:8px; display:flex; gap:8px;">
                <button class="btn btn-sm btn-primary goal-approve">Approve and start</button>
                <button class="btn btn-sm goal-cancel">Cancel</button>
              </div>
            `);
            box.querySelector(".goal-approve").onclick = () => sendTask("Approve and start", { goal_decision: "approve" });
            box.querySelector(".goal-cancel").onclick = () => sendTask("Cancel", { goal_decision: "cancel" });
          } else if (evType === "done") {
            const res = evData.result || {};
            turn.markActivityComplete((res.steps || []).length);
            if (res.answer && !sawPartialText) {
              turn.setText(res.answer);
            } else if (res.answer) {
              turn.setText(res.answer);
            }
            if (res.artifacts) {
              turn.renderArtifacts(res.artifacts);
            }
            if (res.last_plan) {
              const box = turn.showInteractiveBanner(`
                <div style="display:flex; justify-content:space-between; align-items:center;">
                  <span><strong>${escapeHtml(res.last_plan.kind || "workflow")} complete</strong></span>
                  <button class="btn btn-sm btn-primary save-tpl-btn">Save as template</button>
                </div>
              `);
              box.querySelector(".save-tpl-btn").onclick = async () => {
                const name = prompt("Template name:");
                if (!name) return;
                await fetch("/api/workflow-templates", {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    name,
                    mode: res.last_plan.kind === "swarm" ? "swarm" : "workflow",
                    goal: res.last_plan.goal || "",
                  }),
                });
                alert("Saved to Workflows!");
              };
            }
          }
        }
      }
    } catch (err) {
      turn.setText(`Request failed: ${err.message}`);
    } finally {
      isStreaming = false;
      sendBtn.textContent = "➤";
      sendBtn.title = "Send";
    }
  }

  async function openPreviewDrawer(relPath) {
    previewDrawer.classList.add("open");
    drawerFilename.textContent = relPath.split("/").pop();
    drawerDownloadBtn.href = `/api/files/${encodeURIComponent(relPath)}?download=1`;
    const res = await fetch(`/api/artifacts/preview/${encodeURIComponent(relPath)}`);
    currentPreviewData = await res.json();
    const meta = currentPreviewData.meta || {};
    drawerVersionBadge.textContent = `v${meta.latest_version || 1}`;
    renderDrawerTab(activeDrawerTab);
  }

  function renderDrawerTab(tab) {
    activeDrawerTab = tab;
    document.querySelectorAll(".drawer-tab").forEach((el) => {
      el.classList.toggle("active", el.dataset.tab === tab);
    });
    if (!currentPreviewData) return;
    const d = currentPreviewData;
    const meta = d.meta || {};

    if (tab === "preview") {
      if (d.kind === "pdf") {
        drawerContent.innerHTML = `<iframe src="${d.url}" style="width:100%; height:100%; min-height:600px; border:none;"></iframe>`;
      } else if (d.kind === "image") {
        drawerContent.innerHTML = `<img src="${d.url}" style="max-width:100%; border-radius:8px;" />`;
      } else if (d.kind === "html") {
        const frame = document.createElement("iframe");
        frame.style = "width:100%; height:100%; min-height:600px; border:none;";
        frame.sandbox = "allow-scripts";
        frame.srcdoc = d.html || "";
        drawerContent.innerHTML = "";
        drawerContent.appendChild(frame);
      } else {
        drawerContent.innerHTML = d.html || "";
      }
    } else if (tab === "details") {
      drawerContent.innerHTML = `
        <div class="card">
          <div><strong>Path:</strong> ${escapeHtml(meta.path)}</div>
          <div><strong>Category:</strong> ${escapeHtml(meta.category)}</div>
          <div><strong>Size:</strong> ${meta.size_bytes} bytes</div>
          <div><strong>MIME:</strong> ${escapeHtml(meta.mime_type)}</div>
          <div><strong>Modified:</strong> ${escapeHtml(meta.modified_at)}</div>
        </div>
      `;
    } else if (tab === "versions") {
      const vers = d.versions || [];
      drawerContent.innerHTML = vers.map((v) => `
        <div class="file-chip-card">
          <div>
            <strong>v${v.version}</strong> — ${escapeHtml(v.filename)}
            <div style="font-size:11px; color:#64748b;">${escapeHtml(v.created_at)} (${v.size_bytes} B)</div>
          </div>
          <button class="btn btn-sm restore-ver" data-ver="${v.version}">Restore</button>
        </div>
      `).join("") || "<p>No versions recorded yet.</p>";
      drawerContent.querySelectorAll(".restore-ver").forEach((btn) => {
        btn.onclick = async () => {
          await fetch(`/api/artifacts/restore/${encodeURIComponent(meta.path)}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ version: Number(btn.dataset.ver) }),
          });
          openPreviewDrawer(meta.path);
        };
      });
    } else if (tab === "activity") {
      const acts = d.activity || [];
      drawerContent.innerHTML = acts.map((a) => `
        <div class="activity-step">
          <span><strong>${escapeHtml(a.action)}</strong> — ${escapeHtml(a.detail)}</span>
          <span style="font-size:11px; color:#64748b;">${escapeHtml(a.timestamp)}</span>
        </div>
      `).join("") || "<p>No activity recorded.</p>";
    }
  }

  document.querySelectorAll(".drawer-tab").forEach((el) => {
    el.addEventListener("click", () => renderDrawerTab(el.dataset.tab));
  });
  drawerCloseBtn?.addEventListener("click", () => previewDrawer.classList.remove("open"));

  // Slash directive autocomplete
  promptInput.addEventListener("input", () => {
    const val = promptInput.value;
    if (val.startsWith("/") && !val.includes(" ")) {
      const q = val.toLowerCase();
      const matches = directives.filter((d) => d.name.startsWith(q));
      if (matches.length) {
        slashMenu.innerHTML = matches.map((d) => `
          <div class="slash-item" data-val="${d.name}">
            <strong>${d.name}</strong>
            <span style="color:#64748b;">${escapeHtml(d.description)}</span>
          </div>
        `).join("");
        slashMenu.classList.add("open");
        slashMenu.querySelectorAll(".slash-item").forEach((item) => {
          item.onclick = () => {
            promptInput.value = item.dataset.val + " ";
            slashMenu.classList.remove("open");
            promptInput.focus();
          };
        });
        return;
      }
    }
    slashMenu.classList.remove("open");
  });

  sendBtn.addEventListener("click", () => {
    if (isStreaming) {
      fetch("/api/task/cancel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId }),
      });
      return;
    }
    const text = promptInput.value;
    promptInput.value = "";
    sendTask(text);
  });

  promptInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendBtn.click();
    }
  });

  document.querySelectorAll(".starter-card").forEach((card) => {
    card.addEventListener("click", () => sendTask(card.dataset.prompt));
  });

  uploadBtn.addEventListener("click", () => uploadInput.click());
  uploadInput.addEventListener("change", async () => {
    const file = uploadInput.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    const res = await fetch("/api/uploads", { method: "POST", body: form });
    const data = await res.json();
    if (data.upload) {
      promptInput.value = `Analyze uploaded file '${data.upload.path}': ` + promptInput.value;
      promptInput.focus();
    }
    uploadInput.value = "";
  });

  newChatBtn?.addEventListener("click", () => {
    sessionId = `sess_${Math.random().toString(36).slice(2, 10)}`;
    localStorage.setItem("aff_session_id", sessionId);
    window.location.href = `/chat?session_id=${encodeURIComponent(sessionId)}`;
  });

  const prefillPrompt = urlParams.get("prompt");
  loadDirectives();
  loadConversation().then(() => {
    if (prefillPrompt) {
      promptInput.value = prefillPrompt;
      promptInput.focus();
    }
  });
})();
