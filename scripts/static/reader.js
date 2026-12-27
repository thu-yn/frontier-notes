/* 阅读增强。目录锚点、全文和折叠区在关闭 JS 时仍可用。 */
(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const all = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const pad = n => String(n).padStart(2, "0");
  const normalize = text => text.toLowerCase().replace(/\s+/g, "");

  // 用当期论文、开源和资讯的数量调节三组峰线。只绘制一次，缩放交给 SVG。
  function drawCover(svg) {
    const [papers, repos, news] = svg.dataset.counts.split(",").map(Number);
    const peak = x => Math.exp(-x * x);
    const group = $("g", svg);
    const lines = (svg.clientWidth || svg.parentElement.clientWidth / 2) < 240 ? 20 : 42;
    for (let row = 0; row < lines; row++) {
      const t = row / (lines - 1);
      const path = document.createElementNS(svg.namespaceURI, "path");
      const points = [];
      for (let x = 0; x <= 520; x += 4) {
        const left = (32 + Math.min(repos, 12) * 4) * peak((x - 98 - 97*t) / 61);
        const middle = (65 + Math.min(papers, 12) * 4) * peak((x - 325 + 81*t) / (54 + 44*t));
        const right = (32 + Math.min(news, 15) * 3) * peak((x - 396 - 54*t) / 60);
        const y = 105 + 50*t - left * (1 - 0.6*t) - middle * peak(1.7*t - 0.35)
                - right * peak(2.5*t - 1.7) + 7 * Math.sin(x / 45 + 4*t);
        points.push(x + "," + y.toFixed(1));
      }
      path.setAttribute("d", "M" + points.join(" "));
      path.setAttribute("opacity", (0.24 + 0.59 * Math.sin(Math.PI * t)).toFixed(2));
      group.append(path);
    }
  }

  function initNote(button) {
    const note = $("#editor-text");
    function measure() {
      button.hidden = !note.classList.contains("full") && note.scrollHeight <= note.clientHeight;
    }
    button.addEventListener("click", () => {
      const open = note.classList.toggle("full");
      button.setAttribute("aria-expanded", String(open));
      button.textContent = open ? "收起全文" : "展开全文";
      measure();
    });
    new ResizeObserver(measure).observe(note);
  }

  // CSS 用 :target 显示所属专栏。链接保留浏览器的前进、后退和新标签页行为。
  function initDirectory(nav) {
    const links = all("a", nav);
    const floating = $(".floating-toc");
    const adjacent = all(".issue-nav [data-columns]");
    const top = $('.foot-line a[href="#top"]');
    const skip = $(".skip");
    const title = document.title;
    function select() {
      // 首次直达链接时，DOMContentLoaded 可能比浏览器设置 :target 更早。
      let id = location.hash.slice(1);
      try { id = decodeURIComponent(id); } catch { /* 残缺的转义按原样匹配 */ }
      const target = document.getElementById(id);
      const current = target?.closest(".issue-body > section");
      const key = current?.id;
      for (const link of links) {
        if (link.hash === "#" + key) link.setAttribute("aria-current", "location");
        else link.removeAttribute("aria-current");
      }
      // 只有相邻期也有该专栏时才继续同栏阅读。
      for (const link of adjacent) {
        link.hash = link.dataset.columns.split(" ").includes(key) ? key : "";
      }
      top.hash = key || "top";
      skip.hash = key || "content";
      document.title = key ? current.getAttribute("aria-label") + " · " + title : title;
      if (current?.matches(".theorem, .crossover")) $("details", current).open = true;
      if (current && target.matches(".entry[hidden]")) {
        $('.filter-bar [data-domain="all"]', current)?.click();
        target.scrollIntoView();
      }
    }
    window.addEventListener("hashchange", select);
    select();
    new IntersectionObserver(([entry]) => {
      floating.hidden = entry.boundingClientRect.bottom > 0;
    }).observe(nav);
  }

  function initExpand(button) {
    const section = button.closest("section");
    const visible = () => all(".entry:not([hidden]) details.reading", section);
    function update() {
      const details = visible();
      button.hidden = details.length < 2;
      $("span", button).textContent = details.every(el => el.open) ? "收起本栏" : "展开本栏";
    }
    button.addEventListener("click", () => {
      const details = visible();
      const open = details.some(el => !el.open);
      details.forEach(el => { el.open = open; });
    });
    section.addEventListener("toggle", update, true);
    section.addEventListener("click", update);
    update();
  }

  function initFeeds(bar, field) {
    const buttons = bar ? all("button", bar) : [];
    const local = bar?.closest("[data-feed]");
    const status = local ? $(".filter-status", local) : $("#search-status");
    const byTopic = !!$(".topic-list");
    // 同一个译名可能带不同的连字符或重音符号。
    const searchKey = byTopic
      ? text => normalize(text.normalize("NFKD")).replace(/[\p{M}\p{Pd}'’]/gu, "")
      : normalize;
    const feeds = (local ? [local] : all("[data-feed]")).map(section => {
      const date = $(".column-head time", section)?.textContent || "";
      const link = section.id && $('.toc a[href="#' + section.id + '"]');
      return {
        section, link,
        items: all(".entry, .crossover", section).map(el => {
          if (!field) return { el, text: "" };
          const aliases = byTopic ? [el, ...all("[data-aliases]", el)].map(node => node.dataset.aliases) : [];
          return { el, text: searchKey([date, el.textContent, ...aliases].join(" ")) };
        })
      };
    });
    let domain = "all";
    function filter() {
      const query = searchKey(field?.value || "");
      let total = 0;
      for (const { section, items, link } of feeds) {
        let count = 0;
        for (const { el, text } of items) {
          el.hidden = (domain !== "all" && el.dataset.domain !== domain) || !text.includes(query);
          if (el.hidden) continue;
          count++;
          if (byTopic && /^\d{8}$/.test(query)) {
            const oldDate = all(".topic-version time", el).find(time => searchKey(time.dateTime) === query);
            if (oldDate) oldDate.closest("details").open = true;
          }
        }
        total += count;
        if (local) {
          $("small", link).textContent = pad(count);
          $(".toc-lead", link).textContent = $(".entry:not([hidden]) .like-btn", section)?.dataset.title || "";
          $("[data-count]", section).textContent = pad(count);
        } else {
          section.hidden = count === 0;
        }
      }
      status.textContent = !query && domain === "all" ? "" :
        total ? "符合条件的条目共 " + total + " 条" : "没有匹配的条目，请换个关键词或清除筛选。";
    }
    for (const button of buttons) {
      button.addEventListener("click", () => {
        if (domain === button.dataset.domain) return;
        domain = button.dataset.domain;
        buttons.forEach(other => other.setAttribute("aria-pressed", String(other === button)));
        filter();
      });
    }
    field?.addEventListener("input", filter);
    if (field?.value) filter();
  }

  function initArchive(field) {
    const status = $("#search-status");
    const issues = all(".archive-list li").map(el => ({
      el, date: el.dataset.date, text: normalize(el.textContent), matches: $(".matches", el)
    }));
    let loading = false;
    let failed = false;
    function search() {
      const query = normalize(field.value);
      if (query && !window.FN_TITLES && !loading && !failed) {
        loading = true;
        const script = document.createElement("script");
        script.src = field.dataset.index;
        script.onload = () => { loading = false; search(); };
        script.onerror = () => { failed = true; loading = false; search(); };
        document.head.append(script);
      }
      let found = 0;
      for (const { el, date, text, matches } of issues) {
        matches.replaceChildren();
        if (query && window.FN_TITLES) {
          for (const [anchor, title] of window.FN_TITLES[date] || []) {
            if (!title || !normalize(title).includes(query)) continue;
            const link = document.createElement("a");
            link.textContent = title;
            link.href = "issues/" + date + ".html#" + encodeURIComponent(anchor);
            matches.append(link);
          }
        }
        el.hidden = !text.includes(query) && !matches.childElementCount;
        if (!el.hidden) found++;
      }
      status.textContent = !query ? "" : loading ? "正在加载标题…" :
        (failed ? "标题索引加载失败，当前只搜索日期、期号和编者按。 " : "") +
        (found ? "找到 " + found + " 期" : "没有找到匹配的期刊，请换个关键词。");
    }
    field.addEventListener("input", search);
    if (field.value) search();
  }

  function initMath() {
    if (!window.renderMathInElement) return;
    const observer = new IntersectionObserver(entries => {
      for (const { isIntersecting, target } of entries) {
        if (!isIntersecting) continue;
        observer.unobserve(target);
        window.renderMathInElement(target, {
          delimiters: [
            { left: "$$", right: "$$", display: true },
            { left: "$", right: "$", display: false },
            { left: "\\(", right: "\\)", display: false },
            { left: "\\[", right: "\\]", display: true }
          ],
          throwOnError: false
        });
      }
    }, { rootMargin: "500px" });
    all(".theorem, .crossover").forEach(el => observer.observe(el));
  }

  function initDiagram(frame) {
    window.addEventListener("message", event => {
      if (event.source !== frame.contentWindow) return;
      const height = event.data?.figureHeight;
      if (Number.isFinite(height)) frame.height = Math.min(Math.max(80, height), 1400);
    });
    const panel = frame.closest("details");
    function load() {
      if (!panel.open || frame.hasAttribute("srcdoc")) return;
      frame.srcdoc = frame.dataset.document;
      frame.removeAttribute("data-document");
    }
    panel.addEventListener("toggle", load);
    load();
  }

  document.addEventListener("DOMContentLoaded", () => {
    const nav = $(".toc");
    const field = $("#search");
    if (nav) {
      const noteToggle = $(".note-toggle");
      if (noteToggle) initNote(noteToggle);
      all(".filter-bar").forEach(bar => initFeeds(bar));
      all(".expand").forEach(initExpand);
      initDirectory(nav);
    } else if (field?.dataset.index) initArchive(field);
    else if (field) initFeeds($(".filter-bar"), field);
    all(".cover-art").forEach(drawCover);
    all("iframe[data-document]").forEach(initDiagram);
    initMath();
    document.documentElement.classList.add("enhanced");
  });
})();
