# 前沿手记 Frontier Notes

每天早晨自动出版的 AI 前沿摘录:论文(HF Daily Papers)、开源仓库(GitHub Trending)、科技资讯(多源 RSS + Hacker News),由 GPT-6.1 Sol(Max 推理)在私有 GitHub Actions 里实时搜索、筛选、总结并写编者按,静态站点发布到 GitHub Pages。

每期还附 2–3 条「今日可做的研究点」——从定向抓取的 arXiv 新论文里提炼单人可完成(1–2 卡量级)的研究切入点,历史点子汇总在「研究方向」页;每条内容可点 ♥ 收藏,收藏直接写回仓库 `data/likes.json`,在「喜欢」页跨设备查看。

每期还有三个固定专栏。

- **故事里的原理**从任意学科选一个冷门又有用的思想，用三段原创故事讲清楚。读到最后点「揭晓原理」，就能看到名字、一段解读和出处。[首篇《姑姑多留了一分钟》](https://thu-yn.github.io/frontier-notes/issues/2026-12-27.html#story)。
- **每日一理**——讲透一个经典数学定理(说的是什么、由来、怎么推出来、能用在哪),公式由 KaTeX 排版,多数还配一块能拖着玩的交互图。
- **思想碰撞**——拿一个数学或物理理论去撞点云处理的一个具体痛点,给出 3–4 条带量级估计的可行思路(复杂度、存储、算法优化等维度),附最小验证路径、已有工作核查,以及一句「最可能栽在哪」。理论侧的灵感来自每天定向抓的数学/物理 arXiv 新提交。历史碰撞汇总在「思想碰撞」页。

## 阅读

- 首页和往期都先展示专栏目录。点选后一次只读一栏，电脑用右侧目录切换，手机用正文上方的专栏入口切换。右下角的「专栏」可以回到目录。
- 筛选和批量展开只作用于正在读的专栏。切换到相邻期时，若那一期也有这个专栏，就继续读同一栏。旧的条目链接和浏览器的前进、后退仍可用。
- 研究点先显示选题和动机，展开后可看可行性、实验路线、风险和相关工作。定理、交互图与思想碰撞也能按需展开。
- 「归档」支持按日期、期号、编者按和标题搜索。也可按专栏浏览各期内容，点击标题直达原文。「故事里的原理」索引只给标题和开头，保留悬念。
- 「归档」中的[每日一理](https://thu-yn.github.io/frontier-notes/math.html)按主题列出最新讲解。可以搜中英文名、别名、领域和日期，展开同一主题的其他版本后可直接阅读当期推导。
- 「喜欢」中的条目可返回原刊对应位置。收藏同步到公开仓库，其他读者也能看到。

## 工作原理

```
每天 03:00 (北京时间) 私有出版仓库 GitHub Actions 触发
  └─ scripts/fetch.py        抓取原始数据 → data/raw/<date>.json
  └─ scripts/summarize.py    Codex 订阅登录 + gpt-6.1-sol / max + 实时搜索
                             按 prompts/summarize.md 编辑 → data/daily/<date>.json
  └─ scripts/validate.py     校验日期、必需栏目、内容结构和数学选题
  └─ scripts/build.py        渲染静态页面 → site/
  └─ 提交 data/daily 到公开仓库 → 触发本仓库构建、部署 GitHub Pages
```

历史每期数据都在 `data/daily/`,git 即归档。

## 故事里的原理如何选题

从 2026-12-27 起，每期的 `story` 记录标题、学科、三个故事段落、原理名、一段解读和来源。旧期没有故事时跳过该栏。每日编辑参考文件附带往期故事的学科、原理名和标题。编辑按 `prompts/summarize.md` 选题并核对文献，校验脚本检查段落数、提前出现的原理名、来源链接和同名重复。不同译名、故事的推理和文献内容仍需编辑核实。

## 每日一理如何避免重复

编辑前，`scripts/math_topics.py` 从目标日期之前的所有期刊提取已讲主题、近期讲法和演示，生成本地选题参考 `data/raw/<日期>.math-history.json`。编辑从不同领域选择候选，先查中英文名与已知别名，再对照旧稿判断核心结论是否新鲜。下面的命令可单独试查，省略名称参数即可查看完整选题参考。

```bash
python scripts/math_topics.py --date 2026-12-28 --name "压缩映射原理" --en "Contraction mapping theorem"
```

校验会拦截与往期或同日「思想碰撞」同名、别名相同的选题，也会检查定理陈述和推导讲解是否高度相似。至少 60 个有效字符的段落使用连续四字符片段比较，Dice 相似度达到 0.8 即判为重复。全新译名加大幅改写仍需编辑甄别。可在 `ALIAS_GROUPS` 补充同义译名。

首轮编辑后仍有重复时，`scripts/summarize.py` 只给数学栏一次额外的换题机会。再次重复或改动其他栏目都会中止出版。已发布的期刊保留原文和链接，归档按名称与别名归组。

## 首次部署

1. 推送本仓库到 GitHub。
2. 仓库 **Settings → Pages → Source** 选 **GitHub Actions**。
3. 每日抓取和编辑在私有仓库 [`frontier-notes-publisher`](https://github.com/thu-yn/frontier-notes-publisher) 运行,使用独立的 ChatGPT/Codex 订阅登录,无需 OpenAI API key。本公开仓库只负责校验、构建和 Pages 部署,不保存订阅凭证。
4. 私有仓库每次恢复加密的登录状态,由 Codex 自动刷新,再加密回写供下次使用;任务串行执行,与桌面登录分开。凭证被撤销或无法刷新时需重新登录。部署配置和恢复说明见私有仓库 README。
5. 在私有仓库 **Actions** 页手动触发「每日编辑与出版」验证全流程。原 `CLAUDE_CODE_OAUTH_TOKEN` 已不再使用。

## 喜欢按钮(♥)的一次性配置

站点是纯静态页面,点「喜欢」时由浏览器直接调 GitHub API 写 `data/likes.json`,需要一个只授权本仓库的 fine-grained PAT:

1. GitHub → **Settings → Developer settings → Fine-grained personal access tokens → Generate new token**。
2. Repository access 只选本仓库;Permissions 里 **Contents** 给 **Read and write**,其余不动。
3. 打开站点任意页，点心形按钮或页脚的「喜欢设置」，把令牌粘进设置框。令牌保存在当前浏览器的 localStorage，换浏览器或设备需要重新设置。同步写入需要仓库写权限。

## 本地调试

```bash
pip install -r requirements.txt
python -m unittest discover -s tests
python scripts/build.py
python -m http.server 8000 --bind 127.0.0.1 --directory site
```

打开 [本地预览](http://127.0.0.1:8000/)。预览已有期刊无需登录 GPT，也无需重新抓取数据。收藏按钮仍连接线上仓库。

如需在本机编辑新一期，另开一个终端运行下列命令。

```bash
python scripts/fetch.py    # 抓当天原始数据
codex login               # 本地使用自己的订阅登录,不复制私有 CI 的登录
python scripts/summarize.py # Sol 6.1 Max 实时搜索、编辑、校验
python scripts/validate.py  # 独立校验当天期刊
python scripts/build.py    # 生成 site/
open site/index.html
```

## 构建与前端

- `scripts/edition.py` 整理日期、栏目、领域、收藏 ID 和归档搜索标题。条目锚点与收藏 ID 相同，保留历史链接。
- `scripts/build.py` 负责路由、静态资源和页面渲染。先在临时目录完整生成，再替换 `site/`。日期或 JSON 错误会中止构建，保留上次成功的预览。
- `scripts/templates/base.html` 定义页头、导航、页脚。期刊和汇总页通过 `macros.html` 共用研究点、思想碰撞、领域筛选和收藏按钮。
- 根目录 `tokens.css` 和 `scripts/static/site.css` 构建为一个共享样式表。公共样式与脚本附带内容版本号。页面保留原生锚点和 `details`，正文可以直接阅读。
- `scripts/static/reader.js` 负责目录、筛选、搜索和公式。归档页首次输入时加载标题索引。交互演示展开后在沙箱 iframe 中运行，和站点的本地存储隔离。
- `scripts/static/likes.js` 负责 GitHub 同步。匿名浏览优先读取仓库的公开文件，已配置令牌的设备优先通过 API 获取最新收藏。写入按顺序执行，遇到冲突重新读取并重试一次。同步失败时撤销对应操作，保留后续点击。

## 调口味

- **选题标准 / 文风**:改 `prompts/summarize.md`
- **资讯来源**:改 `scripts/fetch.py` 里的 `NEWS_FEEDS` 和 `HN_KEYWORDS`
- **研究点方向**:改 `scripts/fetch.py` 里的 `RESEARCH_QUERIES`(查询串依据见 `docs/research-radar-2026-07.md`)
- **思想碰撞的理论口味**:改 `scripts/fetch.py` 里的 `THEORY_QUERIES`(数学/物理 arXiv 分支);碰撞怎么写、点云侧靶子有哪些,改 `prompts/summarize.md` 的「思想碰撞」一节
- **页面设计** 参见 [design.md](design.md)，调整 `tokens.css`、`scripts/static/site.css` 与 `scripts/templates/`
- **发布时间**:改私有出版仓库 `.github/workflows/daily.yml` 里的 cron(注意是 UTC);本仓库在期刊推送后自动部署
