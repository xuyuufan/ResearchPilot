# ResearchPilot — 产品需求文档（PRD）

> **文档状态**：MVP v1.0 冻结版（对应 `SPEC.md` v1.0.0）
> **适用范围**：Computer Science / AI / Machine Learning 领域英文论文
> **协作角色**：Antigravity（产品/UI/统筹）× Codex（后端/Schema/SPEC 反向审查）

---

## 1. 产品概述与核心定位

### 1.1 一句话定位（Proposal / Demo 锁定版）

> `"ResearchPilot is an evidence-grounded research ideation assistant that helps researchers move from a broad topic to multiple testable research directions through literature exploration, full-text analysis, prior-art checking, and experiment planning."`

### 1.2 核心定位与设计哲学

- **项目性质**：面向课程与科研实践的 Proof-of-Concept **Creative Support Tool**，聚焦 **Exploration Support** 与 **Ideation Support**，不试图替代研究者成为“全自动 AI Scientist”。
- **核心价值闭环**：**`Explore → Diversify → Validate`**
  1. **Explore**：从宽泛研究主题出发，检索真实学术文献，借助轻量 RAG 与结构化综述帮助用户理解领域版图。
  2. **Diversify**：选定细分方向后，对关键论文做深度阅读与局限性抽取，并强制沿多个正交创新维度发散出 4 个互异的研究点（`IdeaCard`）。
  3. **Validate**：对每个研究点自动执行二次文献检索与碰撞检测（Prior-Art Collision Check），最终将用户选中的研究点转化为可快速上手验证的 `ResearchPlan`（含 Baselines、Datasets、Metrics、Comparison Experiment、Ablations 与 Smoke Test）。
- **Human-in-the-Loop（非聊天框套壳）**：用户在工作流中至少做出 **两次显式关键决策**：
  - **决策点 1**：从 `ResearchLandscape` 归纳的 3–5 个细分方向中自主选择一个方向进入深度阅读；
  - **决策点 2**：对比 4 个差异化 `IdeaCard` 及其 Prior-Art 碰撞结果，选择一个最有潜力的 Idea 展开成实验计划。
- **探索性研究问题（Design Research Question）**：
  > `"How can an interactive evidence-grounded AI system support divergent research ideation from broad literature exploration to testable research plans?"`
  - 本项目采用形成性原型评估（Formative Prototype Evaluation），**不做**与通用 ChatGPT 的受控 A/B 统计对照实验。

### 1.3 与最接近相关工作的差异（vs. Microsoft Research `ResearchStudio-Idea`, 2026）

| 维度 | `ResearchStudio-Idea`（Closest Related Work） | `ResearchPilot`（本项目） |
| :--- | :--- | :--- |
| **起点** | 用户已有较明确的 `research problem / direction` | 用户只有宽泛、尚未收敛的 `broad / uncertain topic` |
| **核心交互链路** | `Research problem → Grounding → Bottleneck → ONE idea → Prior-art check → Idea card` | `Broad topic → Explore landscape → User picks branch → Deep-read key papers → MULTIPLE diverse ideas → Prior-art check → User compares & picks → Research plan` |
| **输出重点** | 产出 1 个可应对审稿人的 Idea Card | 产出 4 个覆盖不同 `InnovationDimension` 的候选组合，并附带 `Smoke Test` 与 `Ablation` 计划 |
| **共同原则** | Evidence-grounded + Prior-art collision check（不宣称绝对新颖） | 严格继承“仅报告 overlap 与 remaining difference，永不宣称 `Novel: YES`” |

---

## 2. 目标用户与核心使用场景

### 2.1 目标画像（Persona）

- **核心用户**：AI/ML 方向的本科高年级学生、硕士生以及刚进入新子领域的早期研究者。
- **典型痛点**：只有一个模糊的大主题（例如 `"Retrieval-Augmented Generation"`），面对大量论文不知从何切入；直接问通用聊天大模型容易出现幻觉文献、想法空泛同质、缺乏基线与可运行的第一步验证计划。

### 2.2 真实学术权限场景：摘要定方向 + 图书馆全文按需上传

本产品针对高校科研的真实论文获取环境设计了两段式证据策略：
1. **探索定方向阶段（无需全文）**：哪怕部分顶会/期刊论文存在付费墙（paywall），其 **title 与 abstract/summary 几乎总是公开可查的**。系统利用这 15–30 篇真实论文的摘要即可完成领域聚类、展示 `ResearchLandscape`，帮助用户先明确想深挖的细分方向，不要求一上来就上传大量 PDF。
2. **深度阅读阶段（自动获取为主，校内图书馆手动上传为辅）**：用户锁定细分方向并聚焦到 **2–4 篇关键论文** 后，系统自动按 `arXiv PDF → OpenAlex OA PDF → Semantic Scholar OA PDF → OpenAlex content API` 顺序尝试获取开放获取全文。若个别关键论文因出版商付费墙或反爬限制无法自动获取，用户往往可以通过**自己所在大学的图书馆 / 机构订阅权限**合法下载 PDF，并在该论文旁点击上传。
3. **非阻塞降级原则**：PDF 上传是**推荐但非强制（Recommended, Not Blocking）**。对于未获取到全文且用户暂不上传的论文，系统允许用户直接以 `abstract_only` 证据级别继续分析，并在后续所有结论与引用徽章上明确标示证据来源边界，严禁将仅读过摘要的论文伪装成全文分析。

---

## 3. 功能优先级冻结（Scope Freeze / MoSCoW）

以下列表构成 MVP v1.0 范围冻结契约。所有 **P0（Must Have）** 跑通即可完成核心交付与课程演示；**P1（Should Have）** 已在 `SPEC.md` 中锁定全部数据结构与字段名，按模块逐步接入；**Out of Scope** 明确不做。

### 3.1 P0 — Must Have（MVP 演示阻塞项）

| 功能模块 | MVP 交付标准 | 对应阶段 |
| :--- | :--- | :--- |
| **Broad Topic 输入** | 极简首页输入框（如 `"Retrieval-Augmented Generation"`）+ 示例快捷填充 | `Stage 1` |
| **真实论文检索与去重** | `OpenAlex` 主源 + `arXiv` 补充 + 可选 `Semantic Scholar` 增强，返回 15–30 篇去重论文，元数据 100% 来自真实 API | `Stage 1 → 2` |
| **Paper Cards 与证据灯** | 展示 `title`、`authors`、`year`、`abstract`、`citation_count` 及三态 `evidence_level` 徽章（`full_text` / `abstract_only` / `metadata_only`） | `Stage 2, 3` |
| **轻量 RAG 领域地图** | 基于 `title + abstract` 向量检索聚合生成 3–5 个 `ResearchDirection`（含 `summary`、`rationale` 与代表论文） | `Stage 2` |
| **用户自主选择方向** | 用户点击选定 1 个方向后才触发全文获取，绝不自动替用户做决定 | `Stage 2 → 3` |
| **关键论文全文自动获取** | 仅对所选方向的 2–4 篇关键论文尝试自动下载 PDF 并用 PyMuPDF 提取页码与章节结构 | `Stage 3` |
| **条件触发 PDF 上传与降级** | 仅在自动全文失败的论文卡片旁显示 `Upload PDF for deeper analysis`；支持用户选择不上传并以 `abstract_only` 降级继续 | `Stage 3` |
| **扫描件检测（不做 OCR）** | 检测总字符数不足或页均文本过低的 PDF，直接提示换用文本可读 PDF，不引入 OCR 链路 | `Stage 3` |
| **全文/混合深度解析** | 抽取 `core_problem`、`method_summary`、`experiments_and_datasets`、`key_findings`、`limitations`、`open_questions`，重要结论带 `EvidenceRef`（论文 ID + 章节/页码） | `Stage 4` |
| **多维度发散 Idea 生成** | 一次生成 4 个互异 `IdeaCard`，强制覆盖 `method_innovation`、`robustness`、`efficiency`、`cross_domain` 四个维度 | `Stage 4` |
| **Prior-Art 碰撞检查** | 对每个 Idea 自动再检索相关论文并排序，输出 `overlap_level`、`closest_works`、`remaining_difference` 与免责声明，**绝不输出 `"Novel: YES"`** | `Stage 4` |
| **实验计划生成** | 用户选中 1 个 Idea 后生成完整 `ResearchPlan`（含 `recommended_baselines`、`datasets`、`metrics`、`comparison_experiment`、`ablations`、`smoke_test`、`failure_signals`、`estimated_difficulty`） | `Stage 5` |
| **双运行模式** | 支持 `Live Mode` 与 `Cached Demo Mode`（加载 `examples/demo_topic.json`，与线上共用同一套 Schema 与 UI 渲染逻辑） | 全局 |

### 3.2 P1 — Should Have（Schema 已在 Spec 写死，模块化接入）

| 功能模块 | 交付说明 | 个人 Demo 范围 |
| :--- | :--- | :--- |
| **Idea Portfolio 评估标签与排序** | 每张 `IdeaCard` 附带 `novelty`、`feasibility`、`evidence_strength`、`risk`（`low`/`medium`/`high`）及排序下拉框 | **纳入个人 Demo** |
| **Session 导出** | 一键导出结构化 `Markdown` 研究计划与完整 `JSON` (`SessionBundle`) | **纳入个人 Demo** |
| **Verified GitHub 代码库发现** | 仅展示经过真实 HTTP/API 验证的代码仓库；未验证到则显示 `"No verified repository found"` | Schema 锁定，可拔插服务 |
| **简易 Research Tree 视图** | 展示 `Topic → Directions → Ideas` 的轻量树状层级卡片（非 Graph DB） | Schema 锁定，可选 UI 面板 |

### 3.3 Out of Scope / Future Work（明确排除）

- 用户登录/注册、账户体系、PostgreSQL 等外部持久化数据库、支付模块；
- CS/AI/ML 之外的全学科通用科研支持（如湿实验、社科问卷、法学检索等）；
- 扫描件 OCR（Tesseract / 视觉模型 OCR）；
- 本地/云端自动模型训练或自动执行实验代码；
- 复杂多 Agent 自洽对话编排框架（如 AutoGen/CrewAI）或知识图谱（Graph DB）；
- 任何形式宣称“已证明该 Idea 全球绝对无人做过”。

---

## 4. 端到端 5 阶段用户旅程与交互状态机

### 4.1 工作流状态流转图

```mermaid
flowchart TD
    S1["Stage 1: Topic Input<br/>(Enter broad AI/ML topic)"] -->|Live Search + RAG or Cached Demo| S2["Stage 2: Explore & Research Landscape<br/>(15-30 papers + 3-5 directions)"]
    S2 -->|Decision 1: User selects 1 direction| S3["Stage 3: Key Papers & Evidence Acquisition<br/>(2-4 key papers auto full-text fetch)"]
    S3 -->|Unavailable paper?| UP{"User Action for Missing PDF"}
    UP -->|Recommended: Upload library PDF| PARSE["PyMuPDF In-Memory Parse"]
    PARSE -->|Valid text PDF| S3OK["Paper upgraded to full_text"]
    PARSE -->|Scanned / Corrupt| WARN["Show error, keep abstract_only"]
    UP -->|Optional: Skip upload| S3DEG["Proceed with abstract_only degradation"]
    S3OK --> S4["Stage 4: Deep Synthesis, 4 Diverse Ideas & Prior-Art Check"]
    S3DEG --> S4
    S4 -->|Decision 2: User compares & selects 1 Idea| S5["Stage 5: Actionable Research Plan & Export<br/>(Baselines, Ablation, Smoke Test, MD/JSON)"]
    S5 -.->|Jump back / Change Direction| S2
    S4 -.->|Add missing PDF later| S3
```

### 4.2 各阶段交互细节

1. **全局侧边栏（Persistent Sidebar）**
   - `Run Mode` 切换：`Live Mode` / `Cached Demo Mode`（未配置 LLM API Key 时默认停留在 `Cached Demo Mode` 并发出提示）。
   - `API Health` 状态指示灯：展示 LLM、OpenAlex、arXiv、Semantic Scholar（可选）、GitHub（可选）就绪状态。
   - `Workflow Stepper`：显示当前所在阶段（Stage 1–5），允许用户回退查看或从某阶段重新出发（回退修改上游选择时自动触发下游级联重置，避免脏状态残留）。
   - `Reset Session` 与快捷 `Export` 入口。

2. **Stage 1 — Topic Input**
   - 主区仅呈现聚焦入口，不堆积复杂仪表盘。
   - 标题提示：`"What research topic would you like to explore?"`
   - 提供可一键填入的示例主题（如 `"Retrieval-Augmented Generation"`），点击 `"Explore Literature"` 进入 Stage 2。

3. **Stage 2 — Explore & Research Landscape**
   - 顶部展示检索概览（命中论文数、去重后数量、领域综述 `overview`）。
   - 主体展示 3–5 张 `ResearchDirection` 卡片，每张包含：方向名称、`summary`、`rationale`、2–4 篇代表论文摘要卡（含年份、引用数、证据状态徽章）。
   - 每张方向卡片下方提供主动作按钮：`"Select This Direction & Acquire Key Papers"`。

4. **Stage 3 — Key Papers & Evidence Acquisition**
   - 针对选定方向列出 **2–4 篇关键论文**（用户亦可微调勾选），立即执行自动全文抓取，并逐篇显示三态证据灯：
     - 🟢 `Full text available`（标明来源如 `arxiv_pdf` / `openalex_oa_pdf` / `user_upload`，并显示页数与抽取字数）
     - 🟡 `Abstract only`
     - ⚪ `Metadata only`
   - **条件触发上传控件**：仅当某篇关键论文自动获取失败（`status != "acquired"`）时，才在该论文卡片内显示 `"Full text unavailable — please upload the PDF for deeper analysis"` 及单文件 `st.file_uploader`。
   - **明确非阻塞选项**：页面底部按钮 `"Continue to Deep Analysis & Ideation"` 始终可用；若仍有未获取全文的论文，按钮旁展示清晰提示（标注当前为混合/摘要级证据模式，推荐上传但不强制）。

5. **Stage 4 — Deep Analysis, Divergent Ideation & Prior-Art Check**
   - **上半区 — Evidence-Grounded Synthesis**（可折叠详情 + 汇总卡片）：
     - 明确展示当前 `ReadingMode` 徽章（如 `direct_fulltext` / `mixed_fulltext_and_abstract` / `section_rag_fallback` / `abstract_only`）。
     - 列出跨论文抽取的 `Existing Methods`、`Known Limitations`、`Open Questions` 与逐篇 `PaperAnalysis`，每条关键论断旁挂可追溯的 `EvidenceRef`（论文标题 + 章节 + 页码；若该篇仅为摘要级证据，页码强制为空且标注 `Abstract only`）。
   - **下半区 — Diverse Idea Portfolio & Prior-Art Check**：
     - 展示 4 张覆盖不同 `InnovationDimension` 的 `IdeaCard`，支持按 `default`、`novelty`、`feasibility`、`evidence_strength`、`risk` 排序。
     - 每张卡片展示核心问题、Gap、假设、方法、评估标签，以及独立的 **Prior-Art Collision Check** 区块：`overlap_level` 徽章、`closest_works`（可点击跳转论文链接）、`remaining_difference` 与强制免责声明。
     - 每张卡片底部提供动作按钮：`"Generate Research Plan for This Idea"`。

6. **Stage 5 — Actionable Research Plan & Export**
   - 展示选中 Idea 的完整实验蓝图：
     - `Research Question` & `Hypothesis`
     - `Recommended Baselines`（表格/卡片）
     - `Datasets` & `Metrics`
     - `Comparison Experiment` & `Ablation Study`（变体、改动组件、预期效果）
     - **项目特色：`Smoke Test`**（目标、最小数据切片、预计耗时、步骤列表、`Success Signal`、`Failure Signal`）
     - `Estimated Difficulty` & `Verified Code Availability`（未核实到则固定显示 `"No verified repository found"`）
     - `Supporting Evidence` 引用清单
   - 提供一键下载按钮：`"Download Research Plan (.md)"` 与 `"Download Full Session (.json)"`。

### 4.3 锁定英文 UI 核心文案表

| 场景 | 锁定英文文案 |
| :--- | :--- |
| Stage 1 首页主提问 | `"What research topic would you like to explore?"` |
| 全文自动获取失败提示 | `"Full text unavailable — please upload the PDF for deeper analysis."` |
| 推荐上传但可跳过提示 | `"Uploading institutional/library PDFs is recommended for deeper method & limitation analysis, or you can continue with abstract-level evidence."` |
| 扫描件 PDF 拒绝提示 | `"This appears to be a scanned/image-based PDF. OCR is not supported in the MVP. Please provide a text-readable version."` |
| 证据级别徽章 | `"Full text available"` / `"Abstract only"` / `"Metadata only"` |
| Prior-Art 固定免责声明 | `"Preliminary — further literature checking required."` |
| 无已验证代码仓库占位 | `"No verified repository found"` |

---

## 5. 非功能性需求与安全护栏

1. **证据真实性与反幻觉硬约束**：
   - 所有论文实体（标题、作者、年份、URL、ID）**只能**来自真实 API 返回或用户本次上传的 PDF。
   - `EvidenceRef` 必须经过后端白名单校验：`paper_id` 必须存在于当前会话；非 `full_text` 论文的 `page_numbers` 强制清空。
   - 禁止模型输出 `"Novel: YES"` 或未经验证的 GitHub 仓库链接。
2. **隐私与版权合规**：
   - 用户上传的高校图书馆 PDF 仅在内存字节流中解析文本，不写入仓库目录、不落盘持久化、不对外分发或共享。
3. **资源与部署约束**：
   - 优先保证本地 Python 3.12 环境丝滑演示，同时从架构选型上满足 **Streamlit Community Cloud** 免费实例（约 **1 GB RAM**）内存上限，不引入 PyTorch 重依赖。
4. **可重复与离线兜底**：
   - 演示前提供完整 `Cached Demo Mode`，保证即便现场断网、DeepSeek 额度耗尽或学术 API 波动，仍可 100% 走完从 Topic 到 Research Plan 的完整流程。

---

## 6. 评估计划与最低成功验收标准

### 6.1 轻量形成性评估方案（Week 10–11）

- **评估方式**：不进行受控 A/B 对比实验，采用 **Formative Prototype Evaluation**（功能测试 + 4–6 人轻量用户测试 + 典型输出案例 + 失败案例反思）。
- **测试流程**：邀请 4–6 名高年级本科生、硕士生或有科研经历的同学，输入各自熟悉的 AI/ML 主题，完成约 10–15 分钟端到端体验。
- **匿名化记录**：不保存参与者姓名与身份标识，统一记录为 `Participant 1–6`（符合课程 consent / privacy / anonymisation 要求）。
- **5 项 1–5 分评分指标**：
  1. `Exploration usefulness`：系统是否帮助你快速理解该领域有哪些方向？
  2. `Diversity`：生成的研究方向/Idea 是否足够不同？
  3. `Evidence traceability`：你是否能看清某个判断来自哪篇论文及依据级别？
  4. `Actionability`：Experiment / Smoke test 是否具体到能开始动手验证？
  5. `Overall usefulness`：你是否愿意用它来做下一次 project ideation？
- **2 个开放题**：
  - `"What was the most useful feature?"`
  - `"What was confusing or unreliable?"`

### 6.2 最低可交付 Demo 验收路径（Golden Path）

在个人 Demo 与最终课程答辩时，必须确保以下完整路径 **100% 稳定跑通**（`Cached Demo Mode` 与 `Live Mode` 均适用）：
1. 用户输入 `"Retrieval-Augmented Generation"` → 检索真实论文并生成包含 `"Adaptive Retrieval"` 在内的 3–5 个方向；
2. 用户选择 `"Adaptive Retrieval"` → 系统锁定 4 篇关键论文（例如 3 篇自动获取全文、1 篇提示 `"Full text unavailable — please upload the PDF for deeper analysis."`）；
3. 演示用户上传缺失 PDF（或选择 `abstract_only` 降级继续）；
4. 系统展示跨论文 `DirectionSynthesis`（含真实 `EvidenceRef`），并生成 4 个不同维度的 `IdeaCard` 及各自 `PriorArtAssessment`；
5. 用户选中其中 1 个 Idea → 展开含 `Recommended Baselines`、`Datasets`、`Metrics`、`Comparison Experiment`、`Ablations`、`Smoke Test` 与 `Code Availability` 的完整 `ResearchPlan`，并可成功导出 `.md` 与 `.json`。
