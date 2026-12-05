# ResearchPilot — 系统技术设计文档（TECH_DESIGN）

> **文档状态**：MVP v1.0 冻结版（接口细节与字段以 `SPEC.md` 为唯一事实源）
> **目标运行环境**：本地 Python 3.12+ 优先验证，架构原生兼容 **Streamlit Community Cloud**（1 GB RAM 上限）

---

## 1. 系统总体架构

### 1.1 架构分层与数据流

MVP 采用 **单体模块化 Python + Streamlit** 架构，**不上 FastAPI 或微服务**，降低部署与四人协作集成成本，将主要精力集中在 Creative Workflow 与 Evidence Grounding 质量上。

```mermaid
flowchart TD
    UI["Streamlit UI Layer (app.py + ui/*.py)<br/>Reads/Writes st.session_state (rp_*)"]
    ENG["Orchestration Facade (services/workflow_engine.py)"]
    SCHEMA["Single Source of Truth Contracts (models/schemas.py)"]

    subgraph RetrievalLayer["Retrieval & Lightweight RAG"]
        PS["services/paper_search.py (Query + Dedup + Merge)"]
        OA["services/openalex_client.py"]
        AX["services/arxiv_client.py"]
        S2["services/semantic_scholar_client.py"]
        EMB["services/embeddings.py (FastEmbed ONNX)"]
        RAG["services/rag.py (FAISS IndexFlatIP / NumPy fallback)"]
    end

    subgraph FullTextLayer["Full-Text & Evidence"]
        FT["services/fulltext.py (Cascade Fetch + Upload Ingest)"]
        PDF["services/pdf_parser.py (PyMuPDF + Scan Detection)"]
    end

    subgraph GenLayer["LLM Reasoning & Verification"]
        LLM["services/llm_client.py (DeepSeek Flash / OpenAI-Compatible)"]
        PA["services/prior_art.py (Secondary Search + Overlap)"]
        RV["services/repo_verifier.py (Strict HTTP/GitHub Verify)"]
        EXP["services/exporter.py (Markdown + JSON SessionBundle)"]
    end

    UI --> ENG
    ENG --> PS
    PS --> OA
    PS --> AX
    PS --> S2
    ENG --> RAG
    RAG --> EMB
    ENG --> FT
    FT --> PDF
    ENG --> LLM
    ENG --> PA
    PA --> PS
    PA --> RAG
    PA --> LLM
    ENG --> RV
    UI --> EXP
    UI -.-> SCHEMA
    ENG -.-> SCHEMA
    RetrievalLayer -.-> SCHEMA
    FullTextLayer -.-> SCHEMA
    GenLayer -.-> SCHEMA
```

### 1.2 为什么不用 FastAPI / 微服务

- Streamlit 本身负责前后端状态调度与文件上传（`st.file_uploader` 直接提供内存 `UploadedFile` 字节流），`Streamlit -> Python service functions -> External APIs / local ONNX models` 链路最短；
- `services/` 完全不依赖 `streamlit`（仅 `embeddings.py` 的资源缓存可在 UI 层或通过轻量装饰器封装），未来若要迁移至 React + FastAPI，只需在 `services/workflow_engine.py` 外层套 HTTP 路由，**无需重写业务逻辑**。

---

## 2. 外部 API 选型、零 Key 兜底与限流策略（2026 实测政策）

与旧版提案相比，本设计将检索主次顺序做了工程化修正：**OpenAlex 为主源 + arXiv 为零 Key 补充与全文主源 + Semantic Scholar 为可选增强**，从根本上解决无 Key 时 Semantic Scholar 高频 `429` 导致 Demo 卡死的问题。

| 数据源 | 认证要求与获取方式 | 2026 限流与免费额度 | 系统使用策略 |
| :--- | :--- | :--- | :--- |
| **OpenAlex** (`api.openalex.org`) | **可选，强烈建议免费申请**<br/>在 [openalex.org](https://openalex.org) 注册账号 → `Settings → API key`（免绑卡、秒出） | **有免费 Key**：**\$1.00/天**（UTC 0 点重置），30 RPS；列表检索约 \$0.001/次，缓存 PDF 下载约 \$0.01/篇，单篇查询免费。<br/>**无 Key**：共享 IP 池 **\$0.10/天**，10 RPS。 | **主文献检索源**；必须实现 `abstract_inverted_index` 还原完整摘要；`content_url` PDF 下载仅作第 4 顺位兜底，避免白白消耗每日 \$1 额度。 |
| **arXiv API** (`export.arxiv.org`) | **完全不需要 API Key** | 无额度计费；官方礼貌规范要求单线程间隔约 **3 秒/次** 并携带自定义 `User-Agent` | **CS/AI/ML 核心补充源 + 最稳全文 PDF 源**；直接拼接 `https://arxiv.org/pdf/{arxiv_id}.pdf`，绕开出版商 Cloudflare 403 拦截。 |
| **Semantic Scholar** (`api.semanticscholar.org`) | **可选（需邮件审批）**<br/>无 Key 共享 1,000 RPS 公共池极易 429；免费 Key 需在官网填表申请（1 RPS） | 有 Key 稳定 1 RPS；无 Key 随时限流 | **可选增强源**：仅当配置了 `SEMANTIC_SCHOLAR_API_KEY`（或显式开启允许无 Key 尝试）时调用；任何异常仅记入 `warnings`，绝不阻塞检索。 |
| **DeepSeek API** (`api.deepseek.com`) | **必须配置 Key**（需注册并少量充值） | 默认 `deepseek-flash`（`DeepSeek-V4.1-Flash-1017`，1M context）：Peak 输入 \$0.30/1M、输出 \$1.20/1M，Off-Peak 半价 | **主生成引擎**：通过标准 `openai` Python SDK 调用，同时支持通过 `LLM_BASE_URL` / `LLM_MODEL` / `LLM_PROVIDER` 无缝切换任意 OpenAI-Compatible 模型。 |

### 2.1 OpenAlex `abstract_inverted_index` 还原算法

OpenAlex 默认不直接返回明文摘要，而是返回 `{word: [pos1, pos2, ...]}` 倒排索引。`reconstruct_abstract()` 必须：
1. 若输入为 `None` 或空字典，返回 `None`；
2. 收集所有 `(pos, token)` 对，按 `pos` 升序排列（允许异常数据中出现重复位置或非连续索引，稳定排序）；
3. 用空格拼接并清理多余空白，空串返回 `None`。

---

## 3. 多源去重、Canonical ID 与证据级别模型

### 3.1 去重与 Canonical `paper_id` 规则

多源并发/顺序检索后，按以下优先级生成去重键并合并同一篇论文：
1. **归一化 DOI**（小写、去掉 `https://doi.org/` 前缀与首尾空白）
2. **归一化 arXiv ID**（去掉 `arXiv:` / URL 前缀与版本号后缀 `v\d+`，如 `2310.11511v2 -> 2310.11511`）
3. **归一化标题 + 年份**（标题转小写、仅保留字母数字并折叠空格，年份允许 `±1` 误差以容忍预印本与顶会正式发表年份差）

Canonical `paper_id` 命名按优先级确定（保证跨阶段引用稳定可追踪）：
- `arxiv:{normalized_arxiv_id}`
- `doi:{normalized_doi}`
- `oa:{openalex_short_id}`（如 `oa:W4388123456`）
- `s2:{s2_paper_id}`
- `local:{sha256_prefix_12}`（仅针对无法匹配上游实体的本地补充 PDF，MVP 中主要由既有 `Paper` 挂载）

### 3.2 多源字段合并策略

合并同一论文的多源记录时：
- `sources`：合并并去重（如 `["openalex", "arxiv"]`）；
- `citation_count`：取各源最大值；
- `abstract`：取非空且字符数最长的摘要；
- `pdf_candidates`：合并全部候选下载地址并按优先级去重排序（`arxiv_pdf` → `openalex_oa_pdf` → `s2_oa_pdf` → `openalex_content_api`）；
- `evidence_level`：有可用摘要则初始化为 `abstract_only`，否则 `metadata_only`；成功解析全文后升级为 `full_text`。

---

## 4. RAG 与全文阅读边界（Option A — 兼容云端轻量方案）

### 4.1 为什么选择 Option A（`fastembed` + `faiss-cpu`/`numpy`）而非 `sentence-transformers`

- **实现成本对比**：`fastembed` + `faiss-cpu`（带 `numpy` 点积降级）与 `sentence-transformers` + `faiss-cpu` 代码量几乎完全一致（均约 60–90 行 `embeddings.py + rag.py`），**但收益差距巨大**。
- **内存对比（决定能否上 Streamlit Community Cloud）**：
  - 旧方案 `sentence-transformers` 会拉入完整 `torch` + `transformers`，仅基础依赖与模型常驻就占 **1.5 GB+ 内存**，在 Streamlit Community Cloud 免费容器（约 **1 GB RAM 上限**）上几乎必现 OOM 崩溃；
  - **Option A** 采用 Qdrant 开源的 **`fastembed`**（基于 Microsoft **ONNX Runtime** + INT8 量化版 `sentence-transformers/all-MiniLM-L6-v2`）：磁盘模型约 **90–120 MB**，运行时内存约 **150–350 MB**，加上 Streamlit、PyMuPDF 与 FAISS CPU 后整体峰值约 **400–550 MB**，可稳定跑在本地与 Streamlit Community Cloud。
- **安全配置约束**：
  - 使用 `@st.cache_resource` 单例缓存 Embedding 模型实例，避免每次 Streamlit 页面交互 rerun 重复加载模型；
  - 固定 `EMBEDDING_BATCH_SIZE = 32` 与单进程推理（不开启多 worker `parallel`，防止多进程翻倍占内存）；
  - `rag.py` 优先使用 `faiss.IndexFlatIP`（对 L2 归一化向量即等价余弦相似度），若特定运行环境 `faiss` 导入失败则自动回退到纯 `numpy` 矩阵乘法 `vectors @ query_vec`，确保 **0 故障启动**。

### 4.2 各阶段 RAG 与 Direct Full-Text 的精确边界

| 阶段 | 处理对象 | 技术路径与量化阈值 | 设计理由 |
| :--- | :--- | :--- | :--- |
| **Stage 2: Broad Exploration** | 15–30 篇 `title + abstract` | **Lightweight RAG**：构建 `VectorIndex`，用 `NormalizedQuery.search_queries` 检索 `top_k` 相关摘要送入 `landscape.txt` | 在用户还没确定方向前，用轻量向量检索聚合子方向，避免把杂乱全文塞入上下文 |
| **Stage 3–4: Key Papers (Normal)** | 2–4 篇已选方向关键论文 | **Direct Full-Text Reading**：单篇超过 `120_000` 字符时截断末尾 References/Appendix；若所有全文总字符数 `<= 240_000`，直接整篇/按结构化 Section 送入 LLM | 充分利用 `deepseek-flash` 1M 上下文，避免 chunk RAG 切碎“Method 与 Experiment/Limitations 的因果联系” |
| **Stage 3–4: Oversized Fallback** | 总字符数 `> 240_000` | **Section-Level RAG Fallback**：以 `PaperSection` 为粒度建立 `VectorIndex`；**强制保留每篇的 `Abstract`、`Introduction`、`Limitations/Conclusion`**，再按查询检索 `Method` 与 `Experiment` 相关 Section，并将 `reading_mode` 设为 `section_rag_fallback` | 防止超长综述/多篇长附录打爆单次输入预算或造成高延迟 |
| **Stage 4: Prior-Art Check** | 每个 `IdeaCard` | **Secondary Retrieval + RAG Rerank**：检索新论文（排除本方向种子论文）→ `VectorIndex` 算余弦相似度取 Top-5 → 送入 `prior_art.txt` 评估重合度 | 让碰撞检测基于最新检索到的真实文献，而非模型记忆 |

---

## 5. 全文自动获取与 PyMuPDF 解析流水线

### 5.1 全文下载级联策略（Cascade）

对 Stage 3 锁定的每篇关键论文，严格按以下顺序尝试获取：
1. `arxiv_pdf`：`https://arxiv.org/pdf/{arxiv_id}.pdf`（免费、无 Key、成功率最高）
2. `openalex_oa_pdf`：OpenAlex `best_oa_location.pdf_url` 或其他 `oa_locations` 中的直链 PDF
3. `s2_oa_pdf`：Semantic Scholar 返回的 `openAccessPdf.url`
4. `openalex_content_api`：OpenAlex `content_url`（需附带 `api_key`，每次约消耗 \$0.01，故排在前三项免费直链之后）
5. **仍失败**：标记 `status = "unavailable"`，保留 `evidence_level = "abstract_only"`（或 `metadata_only`），在 UI 卡片内解锁 `Upload PDF for deeper analysis`。

### 5.2 二进制校验与扫描件检测（不做 OCR）

1. **HTTP 下载校验**：超时 `15s`、流式读取上限 `25 MB`（超出报 `RP_PDF_TOO_LARGE`）；校验 `Content-Type` 包含 `pdf` 或前 5 字节等于 `b"%PDF-"`（否则经常是出版商 Cloudflare HTML 登录拦截页，记为下载失败并继续下一候选源，不把 HTML 喂给 PyMuPDF）。
2. **PyMuPDF 内存解析**：`fitz.open(stream=pdf_bytes, filetype="pdf")`，若报错或加密需密码，抛出 `RP_PDF_CORRUPTED_OR_ENCRYPTED`。
3. **扫描件检测规则**（满足任一即触发 `RP_PDF_SCANNED_UNSUPPORTED`）：
   - `page_count == 0`
   - `total_chars < 500`
   - `page_count >= 3` 且 `avg_chars_per_page < 150`
4. **页码与章节切分**：逐页提取文本并保留 `1-indexed` `page_number`；通过常见顶会/期刊标题正则（如 `1. Introduction`, `Related Work`, `Method`, `Experiments`, `Limitations`, `Conclusion`, `References`）切分为 `PaperSection(heading, page_start, page_end, text)`；检测到 `References` / `Bibliography` 后截断参考文献正文，将有效算力和上下文集中于方法、实验与局限性。

---

## 6. DeepSeek / LLM 可靠性与防幻觉工程设计

### 6.1 Thinking 模式分级控制（核实官方文档特性）

DeepSeek Flash（`deepseek-flash`）支持 `thinking` 开关与 1M 上下文，但官方文档明确指出：`thinking` 默认开启且开销较高，且开启 `thinking` 时 `temperature` 等采样参数会被后端忽略。因此按任务复杂度精确分级：

| Prompt 任务 | `thinking` | `max_tokens` | 说明 |
| :--- | :--- | :--- | :--- |
| `query_normalize.txt` | `False` | `4096` | 只需快速改写英文检索词 |
| `landscape.txt` | `False` | `4096` | 基于 Top-k 摘要做聚类与方向归纳 |
| `paper_analysis.txt` | `False` | `4096` | 单篇论文结构化信息抽取 |
| `direction_synthesis.txt` | `True` (`max`) | `12000` | 跨论文对比、提炼深层局限与未解问题 |
| `idea_generation.txt` | `True` (`max`) | `12000` | 沿 4 个正交维度生成高区分度 Idea |
| `prior_art.txt` | `True` (`max`) | `12000` | 客观对比重叠点与剩余差异 |
| `research_plan.txt` | `True` (`max`) | `12000` | 设计可落地的 Baseline、Ablation 与 Smoke Test |

### 6.2 `json_object` 模式与 Provider 兼容防坑

1. **DeepSeek 专属参数隔离**：仅当 `config.llm_provider == "deepseek"` 时才向 OpenAI SDK 传入 `extra_body={"thinking": {"type": "enabled" if thinking else "disabled"}}`（以及开启时传 `reasoning_effort="max"`）；切换 OpenAI / OpenRouter / Gemini 兼容端点时不传不支持的扩展字段，避免 HTTP 400。
2. **DeepSeek JSON 模式三大硬要求**：
   - API 参数设置 `response_format={"type": "json_object"}`；
   - System/User Prompt 文本中**必须显式包含 `"json"` 字样**；
   - Prompt 末尾**必须附带具体的 JSON 输出示例**。
3. **解析容错与自动重试**：
   - 官方文档注明模型若未能对齐 JSON 结构可能返回纯空格/空串或被 `max_tokens` 截断；
   - 解析器先检测 `finish_reason == "length"` 与空白内容，再剥离可能残留的 ```` ```json ```` 围栏，并用 **Pydantic v2** 严格校验字段；
   - 失败时将 Pydantic 错误摘要反馈给模型重试（最多 `LLM_MAX_RETRIES = 2` 次），仍失败则抛出带 `RP_LLM_INVALID_JSON` 的 `ServiceError`。

### 6.3 Post-LLM Grounding Validator（后置证据校验器）

所有 LLM 输出进入 UI 前，必须经过后端校验器清洗：
1. **Paper ID 白名单**：校验 `EvidenceRef.paper_id`、`representative_paper_ids`、`recommended_key_paper_ids`、`closest_works[].paper_id` 必须属于当前会话真实检索/上传集合；若存在非法幻觉 ID 则剔除并记录一条 `warning`。
2. **证据等级与页码钳位（Clamping）**：后端根据 `Paper.evidence_level` 强制覆盖 `EvidenceRef.evidence_level` 与 `EvidenceRef.paper_title`；若该论文实际仅为 `abstract_only` 或 `metadata_only`，**强制将 `page_numbers` 置空为 `[]`**，杜绝模型编造页码。
3. **Prior-Art 防过度宣称**：若模型返回疑似绝对新颖措辞，统一强制保留 `NOVELTY_DISCLAIMER = "Preliminary — further literature checking required."`。
4. **GitHub URL 验证**：`repo_verifier.py` 仅从真实论文摘要/正文中正则提取 `github.com/{owner}/{repo}` 候选链接并执行 HTTP/API 验证，**禁止**向 LLM 询问未验证仓库地址；验证失败统一降级为 `"No verified repository found"`。

---

## 7. 代码仓库结构与人机协同分工模型

### 7.1 标准目录结构

```text
researchpilot/
├── app.py                          # Streamlit 主入口（Antigravity 主导）
├── requirements.txt                # 依赖清单（含 fastembed, faiss-cpu, pymupdf, pydantic, openai 等）
├── README.md                       # 运行指南、里程碑与小组分工记录
├── .streamlit/
│   └── config.toml                 # Streamlit 主题与上传上限等基础配置（不含 secrets）
├── docs/
│   ├── PRD.md                      # 产品需求文档
│   ├── TECH_DESIGN.md              # 系统技术设计文档
│   ├── SPEC.md                     # 开发规格说明（唯一事实源）
│   └── PROJECT_GUIDE.md            # 每轮收尾由 Antigravity 通读新代码后生成的通俗说明文档
├── ui/
│   ├── __init__.py
│   ├── sidebar.py                  # Run Mode、API Health、Stepper、Reset/Export
│   ├── stage_topic.py              # Stage 1: Topic Input
│   ├── stage_landscape.py          # Stage 2: Landscape & Direction Selection
│   ├── stage_evidence.py           # Stage 3: Key Papers & Conditional PDF Upload
│   ├── stage_ideation.py           # Stage 4: Synthesis, 4 Ideas & Prior-Art Check
│   ├── stage_plan.py               # Stage 5: Actionable Research Plan & Export
│   └── components.py               # PaperCard、EvidenceBadge、ErrorBanner 等复用组件
├── models/
│   ├── __init__.py
│   └── schemas.py                  # SPEC.md §2–§3 所有 Enum 与 Pydantic 模型
├── services/
│   ├── __init__.py
│   ├── config.py                   # Secrets/Env 加载与 ApiHealthStatus
│   ├── openalex_client.py          # OpenAlex 检索与倒排摘要还原
│   ├── arxiv_client.py             # arXiv Atom 解析与 PDF 候选构造
│   ├── semantic_scholar_client.py  # 可选 Semantic Scholar 检索
│   ├── paper_search.py             # 多源融合、去重与 Canonical ID 分配
│   ├── embeddings.py               # FastEmbed (all-MiniLM-L6-v2 ONNX) 封装
│   ├── rag.py                      # FAISS IndexFlatIP + NumPy 回退向量索引
│   ├── pdf_parser.py               # PyMuPDF 文本/页码/章节提取与扫描件检测
│   ├── fulltext.py                 # 级联全文下载与内存上传 PDF 注入
│   ├── llm_client.py               # DeepSeek/OpenAI-compatible JSON 客户端与重试
│   ├── prior_art.py                # 二次检索 + RAG 重排 + 碰撞分析
│   ├── repo_verifier.py            # GitHub 链接真实性校验
│   ├── exporter.py                 # Markdown / JSON SessionBundle 导出
│   └── workflow_engine.py          # UI 调用的统一业务编排门面
├── prompts/
│   ├── query_normalize.txt
│   ├── landscape.txt
│   ├── paper_analysis.txt
│   ├── direction_synthesis.txt
│   ├── idea_generation.txt
│   ├── prior_art.txt
│   └── research_plan.txt
├── examples/
│   └── demo_topic.json             # 符合 SessionBundle 契约的离线完整 Demo 数据
└── tests/
    ├── test_schemas.py
    ├── test_search.py
    ├── test_pdf.py
    ├── test_rag.py
    ├── test_pipeline.py
    └── test_edge_cases.py          # Codex 死角复现与回归测试集（先红后绿）
```

### 7.2 个人 Demo 阶段：Antigravity × Codex 双协同工作流（含一轮闭环硬规则）

1. **Antigravity（统筹 + 前端 UI + 收尾可读性交付）**：
   - 维护 `docs/PRD.md`、`docs/TECH_DESIGN.md`、`docs/SPEC.md`；
   - 实现 `app.py`、`ui/*.py`、`.streamlit/config.toml`，严格按 `SPEC.md` §4–§5 绑定 `rp_*` 状态与组件，实现清晰的 Human-in-the-Loop 交互与状态重置；
   - 联合联调 `Live Mode` 与 `Cached Demo Mode`，验证本地体验与云端内存合规；
   - **每轮收尾硬规则（Round-End Closure Rule）**：当 Codex 完成死角修复且全部测试通过后，Antigravity **必须通读工作区新增或变更的全部代码**，产出/更新一份通俗易懂的 `docs/PROJECT_GUIDE.md`（讲清楚各模块实际职责、数据怎么流转、本轮用测试证实并修补了哪些死角、以及本地运行/演示方式），以此作为一轮开发的正式收尾。
2. **Codex（SPEC 反向审视 + 核心后端实现 + 死角实证测试）**：
   - **第一步（反向审视 + 先红后绿硬规则 / Proof-by-Test Mandate）**：对照 `SPEC.md` §11 专门挖死角（例如状态失效、OpenAlex 倒排索引异常、DeepSeek JSON 空串、PDF 403/扫描件边界、内存峰值）。**硬性规定：Codex 每指出 Gemini/Antigravity 方案或代码中的一条死角，绝不允许只做口头描述，必须按以下 4 步实证闭环：**
     1. 编写对应复现测试（如 `tests/test_edge_cases.py` 中的 `test_loophole_XX_<slug>`）；
     2. 在修复前先运行 `pytest` 并保留失败输出，**用红灯测试证明该漏洞确实存在**；
     3. 落地代码修复并同步必要 `SPEC.md` 补丁；
     4. 重新运行全量 `pytest` 直到 **100% 全绿通过**，并在汇报中按 `Loophole ID -> Test Name -> Failure Proof -> Fix -> Green Result` 逐条交付。
   - **第二步（严格实现）**：100% 按 `SPEC.md` 写出 `models/schemas.py`、`services/*.py`、`prompts/*.txt`、`examples/demo_topic.json` 以及完整离线可跑的 `tests/*.py`。

### 7.3 后续 4 人课程小组模块映射（满足课程 Git Commit History 要求）

| 组员角色 | 对应模块边界 | 说明 |
| :--- | :--- | :--- |
| **A — UI / Integration Lead** | `app.py`, `ui/*.py`, `services/exporter.py`, 部署 | 独占前端页面与部署配置，避免多人同时改 `app.py` 冲突 |
| **B — Retrieval / RAG Lead** | `openalex_client.py`, `arxiv_client.py`, `semantic_scholar_client.py`, `paper_search.py`, `embeddings.py`, `rag.py`, `repo_verifier.py` | 负责检索质量、去重精度与向量索引 |
| **C — Full-Text / Evidence Lead** | `fulltext.py`, `pdf_parser.py`, Grounding Validator | 负责全文下载率、章节切分精度与页码追溯 |
| **D — Generative AI / Planning Lead** | `llm_client.py`, `prompts/*.txt`, `prior_art.py`, `workflow_engine.py` | 负责 Prompt 调优、Idea 多样性与实验计划可执行性 |

---

## 8. 密钥配置、本地运行与云端部署说明

### 8.1 密钥加载优先级与环境变量清单

配置加载遵循：`Streamlit st.secrets` → **本地环境变量 / `.env`（`python-dotenv`）** → 安全默认值。**严禁**将 `.env` 或 `.streamlit/secrets.toml` 提交到 Git。

| 变量名 | 必填性 | 默认值 / 说明 |
| :--- | :--- | :--- |
| `LLM_API_KEY` | Live Mode 必填（兼容读取 `DEEPSEEK_API_KEY`） | DeepSeek 或 OpenAI-compatible 服务密钥；未配置时自动降级默认 `cached_demo` |
| `LLM_PROVIDER` | 可选 | `"deepseek"`（默认；非 `"deepseek"` 时不注入 DeepSeek 私有参数） |
| `LLM_BASE_URL` | 可选 | `"https://api.deepseek.com"` |
| `LLM_MODEL` | 可选 | `"deepseek-flash"` |
| `OPENALEX_API_KEY` | 可选（强烈建议） | OpenAlex 免费 Key（每天 \$1 额度）；未配置也可匿名运行 |
| `OPENALEX_EMAIL` | 可选 | 用于 Polite Pool `User-Agent` 联系邮箱 |
| `SEMANTIC_SCHOLAR_API_KEY` | 可选 | 配置后才启用 Semantic Scholar 增强源，未配置则跳过以免 429 |
| `GITHUB_TOKEN` | 可选 | 提高 GitHub API 仓库验证限额；未配置时仅用轻量 HTTP HEAD 校验 |
| `RP_DEFAULT_MODE` | 可选 | `"live"` 或 `"cached_demo"` |

### 8.2 本地运行与 Streamlit Community Cloud 部署

- **本地运行（Python 3.12）**：
  ```powershell
  py -m venv .venv
  .\.venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  py -m streamlit run app.py
  ```
- **Streamlit Community Cloud 部署（Demo 稳定后执行）**：
  - 将代码推送至 GitHub 仓库 → 登录 [share.streamlit.io](https://share.streamlit.io) 绑定仓库与 `app.py` → 在 Cloud 控制台 `App Settings → Secrets` 中填入上述 TOML 格式密钥即可自动部署并生成公开访问链接。
