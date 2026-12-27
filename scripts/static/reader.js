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
    const lines = svg.clientWidth < 240 ? 20 : 42;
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

  function initDirectory(nav) {
    const rows = all("a", nav).map(link => ({ link, section: document.getElementById(link.hash.slice(1)) }));
    const floating = $(".floating-toc");
    const top = $(".back-top");
    const expand = $(".expand");
    const details = all("details.reading");
    const toggle = $(".filter-toggle");
    toggle?.addEventListener("click", () => {
      const open = $(".rail").classList.toggle("filter-open");
      toggle.setAttribute("aria-expanded", String(open));
    });
    function updateToggle() {
      expand.hidden = !details.length;
      $("span", expand).textContent = details.every(el => el.open) ? "收起全部" : "展开全部";
    }
    expand.addEventListener("click", () => {
      const open = details.some(el => !el.open);
      details.forEach(el => { el.open = open; });
    });
    details.forEach(el => el.addEventListener("toggle", updateToggle));
    updateToggle();

    let scheduled = false;
    function update() {
      scheduled = false;
      const visible = rows.filter(row => !row.section.hidden);
      const threshold = Math.min(window.innerHeight * 0.3, 200);
      let active = visible[0];
      for (const row of visible) {
        if (row.section.getBoundingClientRect().top <= threshold) active = row;
      }
      if (window.scrollY + innerHeight >= document.documentElement.scrollHeight - 2) active = visible.at(-1);
      for (const row of rows) {
        if (row === active) row.link.setAttribute("aria-current", "location");
        else row.link.removeAttribute("aria-current");
      }
      floating.hidden = nav.getBoundingClientRect().bottom > 0;
      top.hidden = window.scrollY < innerHeight;
    }
    function schedule() {
      if (!scheduled) requestAnimationFrame(update);
      scheduled = true;
    }
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    new ResizeObserver(schedule).observe($(".issue-body"));
    update();
    return schedule;
  }

  function initFeeds(bar, field, updateDirectory) {
    const buttons = bar ? all("button", bar) : [];
    const status = $("#search-status") || $("#filter-status");
    const byTopic = !!$(".topic-list");
    // 同一个译名可能带不同的连字符或重音符号。
    const searchKey = byTopic
      ? text => normalize(text.normalize("NFKD")).replace(/[\p{M}\p{Pd}'’]/gu, "")
      : normalize;
    const feeds = all("[data-feed]").map(section => {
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
        section.hidden = count === 0;
        if (link) {
          link.hidden = section.hidden;
          $("small", link).textContent = pad(count);
          $("[data-count]", section).textContent = pad(count);
        }
      }
      status.textContent = !query && domain === "all" ? "" :
        total ? "符合条件的条目共 " + total + " 条" : "没有匹配的条目，请换个关键词或清除筛选。";
      updateDirectory?.();
    }
    for (const button of buttons) {
      button.addEventListener("click", () => {
        if (domain === button.dataset.domain) return;
        domain = button.dataset.domain;
        const toggleText = $(".filter-toggle span");
        if (toggleText) toggleText.textContent = domain === "all" ? "筛选" : button.textContent;
        buttons.forEach(other => other.setAttribute("aria-pressed", String(other === button)));
        const wasReading = $(".issue-body")?.getBoundingClientRect().top < -40;
        filter();
        if (wasReading) $(".issue-body [data-feed]:not([hidden])")?.scrollIntoView();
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
    const bar = $(".filter-bar");
    const field = $("#search");
    const updateDirectory = nav && initDirectory(nav);
    if (field?.dataset.index) initArchive(field);
    else if (bar || field) initFeeds(bar, field, updateDirectory);
    all(".cover-art").forEach(drawCover);
    // 从定理目录直达全文，期刊内正常扫读仍保持折叠。
    const theorem = $("#theorem details.reading");
    if (theorem && location.hash === "#theorem") theorem.open = true;
    all("iframe[data-document]").forEach(initDiagram);
    initMath();
    document.documentElement.classList.add("enhanced");
  });
})();
