document.addEventListener("DOMContentLoaded", () => {
  let activeMoves = [...window.APP_CONFIG.defaultMoves];
  let draftMoves = [...activeMoves];
  let roundId = null;
  let currentHmac = "";
  let lastReveal = null;
  let locked = false;
  let dragIndex = null;

  const $ = (id) => document.getElementById(id);
  const settingsModal = new bootstrap.Modal($("settingsModal"));

  const CLASSIC_SVGS = {
    rock: `<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"><path d="M12 31 9 20l9-10 14 2 7 12-4 13-15 3z"/><path d="M16 20l8 2 6-5M24 22l2 11"/></svg>`,
    paper: `<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"><path d="M12 7h17l7 7v27H12z"/><path d="M29 7v7h7M17 22h14M17 28h14M17 34h9"/></svg>`,
    scissors: `<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"><circle cx="15" cy="34" r="5.5"/><circle cx="33" cy="34" r="5.5"/><path d="M19 30 31 9M29 30 17 9"/></svg>`,
  };

  function showArenaAlert(message) {
    $("arenaAlertText").textContent = message;
    $("arenaAlert").classList.remove("d-none");
  }

  function hideArenaAlert() {
    $("arenaAlert").classList.add("d-none");
  }

  function showSettingsError(message) {
    const el = $("settingsError");
    el.textContent = message;
    el.classList.remove("d-none");
  }

  function hideSettingsError() {
    $("settingsError").classList.add("d-none");
  }

  function getBeats(moves, index) {
    const n = moves.length;
    const half = (n - 1) / 2;
    const list = [];
    for (let s = 1; s <= half; s++) {
      list.push(moves[(index - s + n) % n]);
    }
    return list;
  }

  function formatList(items) {
    if (items.length <= 1) return items[0] || "";
    if (items.length === 2) return `${items[0]} and ${items[1]}`;
    return `${items.slice(0, -1).join(", ")}, and ${items[items.length - 1]}`;
  }

  async function postJson(url, body) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Request failed");
    return data;
  }

  async function copyText(text, btn) {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const temp = document.createElement("textarea");
      temp.value = text;
      temp.style.position = "fixed";
      temp.style.opacity = "0";
      document.body.appendChild(temp);
      temp.select();
      document.execCommand("copy");
      temp.remove();
    }
    const prev = btn.textContent;
    btn.textContent = "Copied";
    setTimeout(() => {
      btn.textContent = prev;
    }, 1200);
  }

  async function hmacSha256(key, message) {
    const enc = new TextEncoder();
    const cryptoKey = await crypto.subtle.importKey(
      "raw",
      enc.encode(key),
      { name: "HMAC", hash: "SHA-256" },
      false,
      ["sign"]
    );
    const signature = await crypto.subtle.sign("HMAC", cryptoKey, enc.encode(message));
    return [...new Uint8Array(signature)].map((b) => b.toString(16).padStart(2, "0")).join("");
  }

  function renderMoveButtons() {
    const grid = $("movesGrid");
    grid.innerHTML = "";
    const n = activeMoves.length;
    const colClass = n === 3 ? "col-6 col-md-4" : n <= 5 ? "col-6 col-md-4" : "col-6 col-md-3";

    activeMoves.forEach((move) => {
      const col = document.createElement("div");
      col.className = colClass;

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "move-btn";
      btn.dataset.move = move;

      const svg = CLASSIC_SVGS[move.trim().toLowerCase()];
      if (svg) {
        const icon = document.createElement("span");
        icon.className = "move-icon";
        icon.innerHTML = svg;
        btn.appendChild(icon);
      }

      const title = document.createElement("span");
      title.className = "move-title";
      title.textContent = move;
      btn.appendChild(title);

      btn.onclick = () => playMove(move);
      col.appendChild(btn);
      grid.appendChild(col);
    });
  }

  function highlightMoves(userMove, compMove) {
    document.querySelectorAll(".move-btn").forEach((btn) => {
      btn.disabled = true;
      const move = btn.dataset.move;
      if (move === userMove && move === compMove) {
        btn.classList.add("selected-both");
      } else if (move === userMove) {
        btn.classList.add("selected-user");
      } else if (move === compMove) {
        btn.classList.add("selected-comp");
      } else {
        btn.classList.add("dimmed-move");
      }
    });
  }

  async function startRound() {
    locked = false;
    roundId = null;
    currentHmac = "";
    lastReveal = null;
    hideArenaAlert();

    $("resultPanel").classList.add("d-none");
    $("verifyStatus").textContent = "";
    $("verifyStatus").className = "small mt-2";
    $("hmacDisplay").textContent = "Loading...";
    $("activeCountBadge").textContent = `${activeMoves.length} moves`;
    renderMoveButtons();

    try {
      const data = await postJson("/api/round/start", { moves: activeMoves });
      roundId = data.round_id;
      currentHmac = data.hmac;
      $("hmacDisplay").textContent = currentHmac;
    } catch (err) {
      $("hmacDisplay").textContent = "Unavailable";
      showArenaAlert(err.message);
    }
  }

  async function playMove(userMove) {
    if (locked || !roundId) return;
    locked = true;
    hideArenaAlert();

    document.querySelectorAll(".move-btn").forEach((b) => (b.disabled = true));

    try {
      const data = await postJson("/api/round/play", {
        round_id: roundId,
        user_move: userMove,
      });
      lastReveal = data;
      highlightMoves(data.user_move, data.computer_move);

      $("resultHeader").className = `card-header text-center py-3 head-${data.result}`;
      $("resultBadge").textContent =
        data.result === "win" ? "You win" :
        data.result === "lose" ? "You lose" : "Draw";

      $("resultReason").textContent =
        data.result === "win" ? `${data.user_move} beats ${data.computer_move}` :
        data.result === "lose" ? `${data.computer_move} beats ${data.user_move}` :
        `Both chose ${data.user_move}`;

      $("userMoveDisplay").textContent = data.user_move;
      $("compMoveDisplay").textContent = data.computer_move;
      $("secretKeyDisplay").textContent = data.secret_key;
      $("resultPanel").classList.remove("d-none");
    } catch (err) {
      showArenaAlert(err.message);
      startRound();
    }
  }

  $("verifyFairnessBtn").onclick = async () => {
    if (!lastReveal) return;
    const status = $("verifyStatus");
    if (!window.crypto?.subtle) {
      status.className = "small mt-2 text-warning-emphasis";
      status.textContent = "Browser verification requires HTTPS or localhost.";
      return;
    }
    const computed = await hmacSha256(lastReveal.secret_key, lastReveal.computer_move);
    const valid = computed === currentHmac;
    status.className = `small mt-2 fw-medium ${valid ? "text-success" : "text-danger"}`;
    status.textContent = valid ? "Verified: matches the HMAC shown before your pick." : "Mismatch: HMAC does not match.";
  };

  $("nextRoundBtn").onclick = startRound;
  $("dismissArenaAlertBtn").onclick = hideArenaAlert;
  $("copyHmacBtn").onclick = () => copyText(currentHmac, $("copyHmacBtn"));
  $("copyKeyBtn").onclick = () => copyText(lastReveal?.secret_key || "", $("copyKeyBtn"));

  function renderRulesPreview() {
    const list = $("rulesPreviewList");
    list.innerHTML = "";
    const names = draftMoves.map((m, i) => m.trim() || `Move ${i + 1}`);
    names.forEach((name, i) => {
      const beats = getBeats(names, i);
      const li = document.createElement("li");
      const strong = document.createElement("strong");
      strong.className = "text-dark";
      strong.textContent = name;
      li.append(strong, ` beats ${formatList(beats)}`);
      list.appendChild(li);
    });
  }

  function renderSettings() {
    hideSettingsError();
    const list = $("sortableMovesList");
    list.innerHTML = "";
    $("moveCountBadge").textContent = `${draftMoves.length} moves`;
    $("removeMovesBtn").disabled = draftMoves.length <= 3;

    draftMoves.forEach((move, i) => {
      const li = document.createElement("li");
      li.className = "list-group-item move-item d-flex align-items-center gap-2 py-2";
      li.draggable = true;

      const handle = document.createElement("span");
      handle.className = "drag-handle";
      handle.innerHTML = `<i class="bi bi-grip-vertical"></i>`;

      const input = document.createElement("input");
      input.type = "text";
      input.maxLength = 30;
      input.className = "form-control form-control-sm";
      input.value = move;
      input.oninput = (e) => {
        draftMoves[i] = e.target.value;
        renderRulesPreview();
      };

      const rerollBtn = document.createElement("button");
      rerollBtn.type = "button";
      rerollBtn.className = "btn btn-outline-secondary btn-sm py-0 px-2";
      rerollBtn.title = "Random name";
      rerollBtn.innerHTML = `<i class="bi bi-dice-5"></i>`;
      rerollBtn.onclick = async () => {
        rerollBtn.disabled = true;
        try {
          const data = await postJson("/api/generate-names", {
            existing_moves: draftMoves,
            count: 1,
          });
          if (data.names[0]) {
            draftMoves[i] = data.names[0];
            renderSettings();
          }
        } catch (err) {
          showSettingsError(err.message);
        } finally {
          rerollBtn.disabled = false;
        }
      };

      li.ondragstart = (e) => {
        dragIndex = i;
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", String(i));
        li.classList.add("dragging");
      };
      li.ondragend = () => {
        dragIndex = null;
        document.querySelectorAll(".move-item").forEach((el) => {
          el.classList.remove("dragging", "drag-over");
        });
      };
      li.ondragover = (e) => {
        e.preventDefault();
        if (dragIndex !== null && dragIndex !== i) {
          li.classList.add("drag-over");
        }
      };
      li.ondragleave = (e) => {
        if (!li.contains(e.relatedTarget)) {
          li.classList.remove("drag-over");
        }
      };
      li.ondrop = (e) => {
        e.preventDefault();
        li.classList.remove("drag-over");
        if (dragIndex === null || dragIndex === i) return;
        const [moved] = draftMoves.splice(dragIndex, 1);
        draftMoves.splice(i, 0, moved);
        renderSettings();
      };

      li.append(handle, input, rerollBtn);
      list.appendChild(li);
    });

    renderRulesPreview();
  }

  $("settingsModal").addEventListener("show.bs.modal", () => {
    draftMoves = [...activeMoves];
    renderSettings();
  });

  $("addMovesBtn").onclick = async () => {
    const btn = $("addMovesBtn");
    btn.disabled = true;
    try {
      const data = await postJson("/api/generate-names", {
        existing_moves: draftMoves,
        count: 2,
      });
      draftMoves.push(...data.names);
      renderSettings();
    } catch (err) {
      showSettingsError(err.message);
    } finally {
      btn.disabled = false;
    }
  };

  $("removeMovesBtn").onclick = () => {
    if (draftMoves.length > 3) {
      draftMoves.splice(-2, 2);
      renderSettings();
    }
  };

  $("resetDefaultBtn").onclick = () => {
    draftMoves = [...window.APP_CONFIG.defaultMoves];
    renderSettings();
  };

  $("saveSettingsBtn").onclick = () => {
    const cleaned = draftMoves.map((m) => m.trim());
    if (cleaned.length < 3 || cleaned.length % 2 === 0) {
      return showSettingsError("Keep an odd number of moves (3 or more).");
    }
    if (cleaned.some((m) => !m)) {
      return showSettingsError("Move names cannot be empty.");
    }
    if (cleaned.some((m) => m.length > 30)) {
      return showSettingsError("Move names must be 30 characters or shorter.");
    }
    if (new Set(cleaned.map((m) => m.toLowerCase())).size !== cleaned.length) {
      return showSettingsError("Move names must be unique.");
    }
    activeMoves = cleaned;
    settingsModal.hide();
    startRound();
  };

  function addBubble(text, role) {
    const box = $("chatMessages");
    const div = document.createElement("div");
    div.className = `chat-msg chat-msg-${role}`;
    div.textContent = text;
    box.appendChild(div);
    box.scrollTop = box.scrollHeight;
    return div;
  }

  $("chatForm").onsubmit = async (e) => {
    e.preventDefault();
    const question = $("chatInput").value.trim();
    if (!question) return;

    addBubble(question, "user");
    $("chatInput").value = "";
    const botBubble = addBubble("...", "bot");

    try {
      const data = await postJson("/api/chat", { question, moves: activeMoves });
      botBubble.textContent = data.answer;
    } catch (err) {
      botBubble.classList.add("chat-msg-error");
      botBubble.textContent = err.message;
    }
  };

  addBubble("Ask what beats what, or ask for the best strategy.", "bot");
  startRound();
});
