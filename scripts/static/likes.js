/* 保留原有 localStorage 键与 data/likes.json 格式。读取公开数据不需要令牌。 */
(() => {
  "use strict";

  const REPO = "thu-yn/frontier-notes";
  const API = "https://api.github.com/repos/" + REPO + "/contents/data/likes.json";
  const PUBLIC_FILE = "https://raw.githubusercontent.com/" + REPO + "/main/data/likes.json";
  const TOKEN = "fn_gh_token";
  const CACHE = "fn_likes_store";
  const list = document.getElementById("likes-list");
  const domains = list ? JSON.parse(document.getElementById("domain-map").textContent) : {};
  const sections = { papers: "论文", repos: "开源", news: "资讯", ideas: "研究点" };

  function read(key) {
    try { return localStorage.getItem(key) || ""; } catch { return ""; }
  }
  function store(key, value) {
    try {
      if (value) localStorage.setItem(key, value);
      else localStorage.removeItem(key);
      return true;
    } catch { return false; }
  }
  function cached() {
    try {
      const rows = JSON.parse(read(CACHE));
      if (Array.isArray(rows)) return rows;
    } catch { /* 忽略旧版或损坏的本地镜像 */ }
    return [];
  }

  function decode(content) {
    const bytes = Uint8Array.from(atob(content), c => c.charCodeAt(0));
    const data = JSON.parse(new TextDecoder().decode(bytes));
    // 解析异常时禁止写回空数组，避免误删已有收藏。
    if (!Array.isArray(data?.items)) throw new Error("收藏文件格式异常");
    return data;
  }
  function encode(data) {
    const bytes = new TextEncoder().encode(JSON.stringify(data, null, 2) + "\n");
    let text = "";
    for (const byte of bytes) text += String.fromCharCode(byte);
    return btoa(text);
  }
  function apply(items, change) {
    const next = items.filter(it => it.id !== change.item.id);
    if (change.liked) next.unshift(change.item);
    return next;
  }
  async function fetchLatest(headers = {}) {
    const response = await fetch(API, { headers, cache: "no-store" });
    if (!response.ok) throw new Error("读取失败（" + response.status + "）");
    const { content, sha } = await response.json();
    return { data: decode(content), sha };
  }
  // 匿名读优先走公开文件，避免耗尽同一出口的 GitHub API 配额。
  // 已登录时读取最新版本，写入始终从 Contents API 取得当前 SHA。
  async function readCollection() {
    const token = read(TOKEN);
    if (token) {
      try {
        return (await fetchLatest({ Authorization: "Bearer " + token })).data.items;
      } catch { /* 令牌过期或限流时仍允许只读 */ }
    }
    try {
      const response = await fetch(PUBLIC_FILE, { cache: "no-store", credentials: "omit" });
      if (response.ok) {
        const data = await response.json();
        if (Array.isArray(data?.items)) return data.items;
      }
    } catch { /* 公开文件不可用时尝试匿名 API */ }
    return (await fetchLatest()).data.items;
  }
  async function write(change) {
    const token = read(TOKEN);
    if (!token) throw new Error("请先设置 GitHub 令牌");
    const headers = { Authorization: "Bearer " + token, "Content-Type": "application/json" };
    for (let attempt = 0; attempt < 2; attempt++) {
      const { data, sha } = await fetchLatest(headers);
      data.items = apply(data.items, change);
      const response = await fetch(API, {
        method: "PUT", headers,
        body: JSON.stringify({
          message: (change.liked ? "like: " : "unlike: ") + change.item.title,
          content: encode(data), sha
        })
      });
      if (response.ok) return data.items;
      if (attempt || ![409, 422].includes(response.status)) {
        throw new Error("写入失败（" + response.status + "）");
      }
    }
  }

  let toastTimer;
  function notify(message) {
    const toast = document.getElementById("fn-toast");
    toast.textContent = message;
    toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("show"), 3600);
  }
  function element(tag, css, text) {
    const el = document.createElement(tag);
    el.className = css;
    if (text) el.textContent = text;
    return el;
  }
  function card(item) {
    const article = element("article", "entry");
    const button = element("button", "like-btn liked");
    button.type = "button";
    button.title = "取消喜欢";
    button.setAttribute("aria-label", "取消喜欢 " + item.title);
    button.setAttribute("aria-pressed", "true");
    for (const key of ["id", "date", "section", "domain", "url", "title"]) button.dataset[key] = item[key] || "";
    button.append(document.getElementById("like-icon").content.cloneNode(true));
    const h = document.createElement("h3");
    const link = element("a", "", item.title || item.id);
    const permalink = "issues/" + encodeURIComponent(item.date) + ".html#" + encodeURIComponent(item.id);
    link.href = /^https?:\/\//i.test(item.url) ? item.url : permalink;
    h.append(link);
    const meta = element("div", "byline");
    const domain = domains[item.domain];
    if (domain) {
      const chip = element("span", "domain-chip", domain[0]);
      chip.style.setProperty("--dot", domain[1]);
      meta.append(chip);
    }
    const back = element("a", "", "回到原文 ↗");
    back.href = permalink;
    meta.append(sections[item.section] || "", back);
    article.append(button, h, meta);
    return article;
  }
  function renderList(items, status) {
    if (!list) return;
    const count = document.getElementById("likes-count");
    count.textContent = [items.length ? "已收藏 " + items.length + " 条" : "", status].filter(Boolean).join(" · ");
    document.getElementById("likes-empty").hidden = Boolean(items.length || status);
    list.replaceChildren();
    const byDate = new Map();
    for (const item of items) {
      if (!byDate.has(item.date)) byDate.set(item.date, []);
      byDate.get(item.date).push(item);
    }
    for (const date of Array.from(byDate.keys()).sort().reverse()) {
      const group = element("section", "likes-group");
      group.append(element("h2", "likes-date", date));
      byDate.get(date).forEach(item => group.append(card(item)));
      list.append(group);
    }
  }

  // 同一时刻只有一次远端写入。每次确认或回滚后，按顺序重放仍未完成的操作。
  let confirmed = cached();
  let generation = 0;
  const pending = [];
  function render(status = "") {
    const items = pending.reduce(apply, confirmed);
    if (list) return renderList(items, status);
    const selected = new Set(items.map(item => item.id));
    for (const button of document.querySelectorAll(".like-btn")) {
      const liked = selected.has(button.dataset.id);
      button.classList.toggle("liked", liked);
      button.setAttribute("aria-pressed", String(liked));
      button.title = liked ? "取消喜欢" : "喜欢";
    }
  }
  async function refresh() {
    const request = ++generation;
    try {
      const items = await readCollection();
      if (request !== generation || pending.length) return;
      confirmed = items;
      store(CACHE, JSON.stringify(confirmed));
      render();
    } catch {
      if (request === generation && !pending.length) {
        render(confirmed.length ? "同步失败，当前显示本机缓存" : "暂时无法读取收藏，请稍后重试。");
      }
    }
  }
  async function flush() {
    while (pending.length) {
      try {
        confirmed = await write(pending[0]);
        store(CACHE, JSON.stringify(confirmed));
      } catch (error) {
        notify("收藏未同步，已撤回本次更改。" + error.message);
      }
      pending.shift();
      render();
    }
  }
  function toggle(button) {
    if (!read(TOKEN)) return settings();
    const { id, title, url, date, section, domain } = button.dataset;
    generation++;
    pending.push({
      item: { id, title, url, date, section, domain, liked_at: new Date().toISOString() },
      liked: button.getAttribute("aria-pressed") !== "true"
    });
    render();
    if (pending.length === 1) flush();
  }

  function settings() {
    const dialog = document.createElement("dialog");
    dialog.id = "fn-token-panel";
    dialog.setAttribute("aria-labelledby", "settings-title");
    dialog.innerHTML = `
      <form>
        <h2 id="settings-title">喜欢设置</h2>
        <p>收藏将写入公开仓库 <code>thu-yn/frontier-notes</code>。只有具备仓库写入权限的账号可以同步。</p>
        <p>在 <a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noopener noreferrer">GitHub 创建细粒度令牌 ↗</a>，仅选择这个仓库，将 Contents 设置为 Read and write。令牌仅保存在当前浏览器，用于访问 GitHub。</p>
        <label for="fn-token-input">GitHub 令牌</label>
        <input type="password" id="fn-token-input" autocomplete="off" placeholder="github_pat_…" spellcheck="false" required autofocus>
        <p role="alert" hidden></p>
        <div class="fn-token-actions">
          <button type="button" id="fn-token-clear">清除</button>
          <button type="button" id="fn-token-cancel">取消</button>
          <button type="submit" id="fn-token-save" class="primary">保存</button>
        </div>
      </form>`;
    document.body.append(dialog);
    const input = dialog.querySelector("input");
    const clear = dialog.querySelector("#fn-token-clear");
    clear.disabled = !read(TOKEN);
    if (!clear.disabled) input.placeholder = "已保存，输入新令牌可替换";
    function save(value) {
      if (!store(TOKEN, value)) {
        const error = dialog.querySelector('[role="alert"]');
        error.hidden = false;
        error.textContent = "浏览器拒绝本地存储，设置没有保存。";
        return;
      }
      dialog.close();
      notify(value ? "令牌已保存" : "令牌已清除");
    }
    clear.onclick = () => save("");
    dialog.querySelector("#fn-token-cancel").onclick = () => dialog.close();
    dialog.querySelector("form").onsubmit = event => {
      event.preventDefault();
      if (input.value.trim()) save(input.value.trim());
    };
    dialog.addEventListener("close", () => dialog.remove(), { once: true });
    dialog.showModal();
  }

  document.getElementById("fn-token-gear").addEventListener("click", settings);
  if (!list && !document.querySelector(".like-btn")) return;
  render("正在同步…");
  refresh();
  document.addEventListener("click", event => {
    const button = event.target.closest(".like-btn");
    if (button) toggle(button);
  });
})();
