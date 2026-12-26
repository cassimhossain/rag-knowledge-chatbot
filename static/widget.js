/*
 * Knowledge chatbot widget — add an AI assistant to any website with one line:
 *
 *   <script src="https://YOUR-SERVER/widget.js" defer></script>
 *
 * Optional attributes on the script tag:
 *   data-color="#26385A"   brand colour for the header and send button
 *   data-accent="#E0A93B"  colour of the round launcher button
 *   data-open="true"       open the chat as soon as the page loads
 *   data-server="https://…" API server (defaults to where widget.js came from)
 *
 * Renders inside a Shadow DOM, so the host site's CSS cannot break it and it
 * cannot break the host site.
 */
(function () {
  "use strict";
  if (window.__kbWidgetLoaded) return;
  window.__kbWidgetLoaded = true;

  var script = document.currentScript || document.querySelector('script[src*="widget.js"]');
  var ds = (script && script.dataset) || {};
  var server = (ds.server || (script ? new URL(script.src, location.href).origin : location.origin)).replace(/\/$/, "");
  var color = ds.color || "#26385A";
  var accent = ds.accent || "#E0A93B";
  var autoOpen = ds.open === "true";
  var STORE_KEY = "kb-widget-chat:" + server;

  var host = document.createElement("div");
  host.setAttribute("data-kb-widget", "");
  document.body.appendChild(host);
  var root = host.attachShadow({ mode: "open" });

  root.innerHTML =
    "<style>" +
    ":host{all:initial}" +
    "*{box-sizing:border-box}" +
    ".kb{--c:" + color + ";--a:" + accent + ";font:15px/1.5 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;color:#1E2430;position:fixed;right:20px;bottom:20px;z-index:2147483000}" +
    ".launch{width:60px;height:60px;border-radius:50%;border:0;background:var(--a);color:#1E2430;cursor:pointer;box-shadow:0 6px 20px rgba(30,36,48,.28);display:grid;place-items:center;transition:transform .15s}" +
    ".launch:hover{transform:scale(1.06)}" +
    ".launch:focus-visible,button:focus-visible,textarea:focus-visible{outline:3px solid var(--a);outline-offset:2px}" +
    ".panel{position:absolute;right:0;bottom:76px;width:380px;max-width:calc(100vw - 32px);height:min(600px,calc(100vh - 120px));background:#fff;border-radius:16px;box-shadow:0 18px 50px rgba(30,36,48,.25);display:flex;flex-direction:column;overflow:hidden;transform-origin:bottom right;transition:opacity .18s,transform .18s}" +
    ".panel[hidden]{display:flex;opacity:0;transform:scale(.92);pointer-events:none;visibility:hidden}" +
    "header{background:var(--c);color:#fff;padding:14px 16px;display:flex;align-items:center;gap:10px}" +
    "header .t{flex:1;min-width:0}" +
    "header h2{margin:0;font-size:16px;font-weight:650;line-height:1.3}" +
    "header p{margin:2px 0 0;font-size:13px;opacity:.85}" +
    ".dot{width:9px;height:9px;border-radius:50%;background:#7ED69B;flex:none}" +
    ".dot.off{background:#E8A0A0}" +
    ".x{background:transparent;border:0;color:#fff;cursor:pointer;padding:6px;border-radius:8px;display:grid}" +
    ".x:hover{background:rgba(255,255,255,.15)}" +
    ".log{flex:1;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:10px;background:#F6F7F5}" +
    ".m{max-width:86%;padding:9px 13px;border-radius:14px;word-wrap:break-word;white-space:normal}" +
    ".m p{margin:0 0 6px}.m p:last-child{margin:0}.m ul,.m ol{margin:4px 0 6px;padding-left:20px}" +
    ".bot{background:#fff;border:1px solid #E2E5E1;align-self:flex-start;border-bottom-left-radius:4px}" +
    ".me{background:var(--c);color:#fff;align-self:flex-end;border-bottom-right-radius:4px}" +
    ".err{background:#FFF1F0;border:1px solid #F3C4C0;color:#8A2A22;align-self:flex-start}" +
    ".src{font-size:12px;color:#5D6675;margin-top:6px;padding-top:6px;border-top:1px solid #EEF0ED}" +
    ".typing{display:inline-flex;gap:4px;padding:4px 0}.typing i{width:6px;height:6px;border-radius:50%;background:#9AA3AF;animation:b 1s infinite}" +
    ".typing i:nth-child(2){animation-delay:.15s}.typing i:nth-child(3){animation-delay:.3s}" +
    "@keyframes b{0%,60%,100%{opacity:.3;transform:none}30%{opacity:1;transform:translateY(-3px)}}" +
    ".chips{display:flex;flex-wrap:wrap;gap:6px;padding:0 16px 10px;background:#F6F7F5}" +
    ".chip{font:inherit;font-size:13px;background:#fff;border:1px solid var(--c);color:var(--c);border-radius:999px;padding:5px 12px;cursor:pointer}" +
    ".chip:hover{background:var(--c);color:#fff}" +
    "form{display:flex;gap:8px;padding:10px 12px;border-top:1px solid #E2E5E1;background:#fff;align-items:flex-end}" +
    "textarea{flex:1;font:inherit;resize:none;border:1px solid #CDD2CC;border-radius:10px;padding:9px 11px;max-height:110px;min-height:40px;color:#1E2430}" +
    ".send{width:40px;height:40px;border:0;border-radius:10px;background:var(--c);color:#fff;cursor:pointer;display:grid;place-items:center;flex:none}" +
    ".send:disabled{opacity:.45;cursor:default}" +
    ".foot{font-size:11px;color:#8A919C;text-align:center;padding:0 0 8px;background:#fff}" +
    "@media (max-width:480px){.kb{right:12px;bottom:12px}.panel{position:fixed;inset:0;width:auto;max-width:none;height:auto;border-radius:0}}" +
    "@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}" +
    "</style>" +
    '<div class="kb">' +
    '<section class="panel" hidden role="dialog" aria-label="Chat">' +
    '<header><span class="dot" aria-hidden="true"></span><div class="t"><h2></h2><p></p></div>' +
    '<button class="x" type="button" aria-label="Close chat"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg></button></header>' +
    '<div class="log" aria-live="polite"></div>' +
    '<div class="chips"></div>' +
    '<form><label style="position:absolute;left:-9999px" for="kb-q">Your question</label>' +
    '<textarea id="kb-q" rows="1" placeholder="Type your question…"></textarea>' +
    '<button class="send" type="submit" aria-label="Send"><svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><path d="M3.4 20.4 21 12 3.4 3.6 3.4 10l12.6 2-12.6 2z"/></svg></button></form>' +
    '<div class="foot">AI answers from this business\'s own documents</div>' +
    "</section>" +
    '<button class="launch" type="button" aria-label="Open chat" aria-expanded="false">' +
    '<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M4 5h16v11H9l-5 4z"/><path d="M8 10h8M8 13h5" stroke-linecap="round"/></svg>' +
    "</button></div>";

  var $ = function (s) { return root.querySelector(s); };
  var panel = $(".panel"), launch = $(".launch"), log = $(".log"), chips = $(".chips");
  var form = $("form"), input = $("textarea"), send = $(".send"), dot = $(".dot");
  var cfg = { title: "Assistant", subtitle: "", greeting: "Hi! How can I help?", examples: [], max_question_chars: 1000 };
  var history = [];
  var busy = false;

  try { history = JSON.parse(sessionStorage.getItem(STORE_KEY) || "[]"); } catch (e) { history = []; }
  function save() { try { sessionStorage.setItem(STORE_KEY, JSON.stringify(history.slice(-20))); } catch (e) {} }

  // --- tiny, safe Markdown: escape everything first, then add formatting ---
  function esc(s) {
    return s.replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function inline(s) {
    return esc(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
  }
  function md(text) {
    var out = [], list = null;
    text.split("\n").forEach(function (line) {
      var bullet = line.match(/^\s*[-*•]\s+(.*)$/), num = line.match(/^\s*\d+[.)]\s+(.*)$/);
      var item = bullet || num;
      if (item) {
        var tag = bullet ? "ul" : "ol";
        if (list !== tag) { if (list) out.push("</" + list + ">"); out.push("<" + tag + ">"); list = tag; }
        out.push("<li>" + inline(item[1]) + "</li>");
        return;
      }
      if (list) { out.push("</" + list + ">"); list = null; }
      if (line.trim()) out.push("<p>" + inline(line) + "</p>");
    });
    if (list) out.push("</" + list + ">");
    return out.join("");
  }
  function prettySource(name) {
    var base = name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim();
    return base.replace(/\b\w/g, function (c) { return c.toUpperCase(); });
  }

  function bubble(kind, html) {
    var el = document.createElement("div");
    el.className = "m " + kind;
    el.innerHTML = html;
    log.appendChild(el);
    log.scrollTop = log.scrollHeight;
    return el;
  }
  function addSources(el, sources) {
    if (!sources || !sources.length) return;
    var s = document.createElement("div");
    s.className = "src";
    s.textContent = "Source: " + sources.map(prettySource).join(", ");
    el.appendChild(s);
  }

  function renderChips() {
    chips.textContent = "";
    if (history.length) return;
    cfg.examples.forEach(function (q) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "chip"; b.textContent = q;
      b.addEventListener("click", function () { ask(q); });
      chips.appendChild(b);
    });
  }

  function renderAll() {
    log.textContent = "";
    bubble("bot", md(cfg.greeting));
    history.forEach(function (m) {
      var el = bubble(m.role === "user" ? "me" : "bot", m.role === "user" ? esc(m.content) : md(m.content));
      if (m.sources) addSources(el, m.sources);
    });
    renderChips();
  }

  function setOpen(open) {
    panel.hidden = !open;
    launch.setAttribute("aria-expanded", String(open));
    launch.setAttribute("aria-label", open ? "Close chat" : "Open chat");
    if (open) setTimeout(function () { input.focus(); }, 50);
  }

  function setBusy(b) { busy = b; send.disabled = b; }

  function ask(question) {
    question = (question || "").trim();
    if (!question || busy) return;
    if (question.length > cfg.max_question_chars) question = question.slice(0, cfg.max_question_chars);
    chips.textContent = "";
    bubble("me", esc(question));
    var priorHistory = history.map(function (m) { return { role: m.role, content: m.content }; });
    history.push({ role: "user", content: question });
    save();
    input.value = ""; autosize();
    setBusy(true);

    var el = bubble("bot", '<span class="typing" aria-label="Typing"><i></i><i></i><i></i></span>');
    var text = "", sources = [];

    fetch(server + "/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: question, history: priorHistory.slice(-6) }),
    }).then(function (res) {
      if (!res.ok) {
        return res.json().catch(function () { return {}; }).then(function (j) {
          throw new Error(j.detail || "The assistant could not answer. Try again in a moment.");
        });
      }
      var reader = res.body.getReader(), decoder = new TextDecoder(), buf = "";
      function pump() {
        return reader.read().then(function (r) {
          if (r.done) return;
          buf += decoder.decode(r.value, { stream: true });
          var parts = buf.split("\n\n"); buf = parts.pop();
          parts.forEach(function (chunk) {
            var line = chunk.replace(/^data: ?/, "");
            if (!line) return;
            var ev; try { ev = JSON.parse(line); } catch (e) { return; }
            if (ev.type === "sources") sources = ev.sources;
            else if (ev.type === "delta") { text += ev.text; el.innerHTML = md(text); log.scrollTop = log.scrollHeight; }
            else if (ev.type === "error") throw new Error(ev.message);
          });
          return pump();
        });
      }
      return pump();
    }).then(function () {
      if (!text) throw new Error("No answer came back. Try again.");
      addSources(el, sources);
      history.push({ role: "assistant", content: text, sources: sources });
      save();
    }).catch(function (err) {
      el.className = "m err";
      el.textContent = err.message || "Connection lost. Check your internet and try again.";
      history.pop(); save();
    }).then(function () { setBusy(false); input.focus(); });
  }

  function autosize() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 110) + "px"; }

  launch.addEventListener("click", function () { setOpen(panel.hidden); });
  $(".x").addEventListener("click", function () { setOpen(false); launch.focus(); });
  root.addEventListener("keydown", function (e) { if (e.key === "Escape" && !panel.hidden) { setOpen(false); launch.focus(); } });
  form.addEventListener("submit", function (e) { e.preventDefault(); ask(input.value); });
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(input.value); }
  });

  fetch(server + "/api/config").then(function (r) { return r.json(); }).then(function (c) {
    cfg = Object.assign(cfg, c);
    input.maxLength = cfg.max_question_chars;
  }).catch(function () {}).then(function () {
    $("h2").textContent = cfg.title;
    $("header p").textContent = cfg.subtitle;
    renderAll();
    // On phones the open chat fills the screen, so let visitors see the page first.
    if (autoOpen && window.innerWidth > 480) setTimeout(function () { setOpen(true); }, 600);
  });

  fetch(server + "/api/health").then(function (r) { return r.json(); }).then(function (h) {
    if (h.status === "error") dot.classList.add("off");
  }).catch(function () { dot.classList.add("off"); });

  // Let the host page open the chat, e.g. a "Chat with us" button.
  window.kbWidget = { open: function () { setOpen(true); }, ask: function (q) { setOpen(true); ask(q); } };
})();
