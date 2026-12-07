# ResearchPilot 开发与 UI 改版交接指南（Handover Guide）--许宇帆

> **致负责 UI 改版的组员**：本仓库当前后端核心引擎、FastAPI 21 个接口、SSE 实时思考流、离线缓存 Demo 与 115 条自动化测试均已完整就绪且稳定运行。你只需要专注重构 `frontend/src/` 的界面设计与交互，不需要改后端业务代码即可直接联调、开发热更新并看到真实效果。

---

## 1. 项目概览与当前版本状态

**ResearchPilot** 是一个面向计算机科学 / AI / ML 研究者的**循证科研选题与实验规划助手**（核心链路：**Explore → Diversify → Validate**）。

与“先给明确问题、再生成单一想法”的工具不同，ResearchPilot 针对只有**宽泛研究主题**的早期探索场景：先通过多源学术检索画出方向地图，再针对单个选定方向按需获取 2–4 篇核心论文全文、结合可信引用做深度综述、沿 4 个正交创新维度发散 Idea 并查重（Prior-Art Check），最终落到可执行 Baseline、Ablation 与最小可复现 **Smoke Test**。

- **技术栈**：Python 3.12 + FastAPI + Pydantic v2 + PyMuPDF + FastEmbed/FAISS + OpenAI/DeepSeek SDK + React 19 / Vite 6 / TypeScript / Tailwind CSS v4。
- **架构状态**：旧版 Streamlit 原型（原 `app.py` / `ui/` / `.streamlit/`）已在当前版本正式移除，项目统一为前后端分离 + 同端口生产托管架构。

---

## 2. 当前版本已完成功能全清单

### 2.1 Stage 1–2：主题扩展、多源文献检索与动态大树（Living Research Tree）
- **关键词规范化与多源检索**（[paper_search.py](../services/paper_search.py)、[openalex_client.py](../services/openalex_client.py)、[arxiv_client.py](../services/arxiv_client.py)、[semantic_scholar_client.py](../services/semantic_scholar_client.py)）：
  - 根据用户输入主题生成英文检索查询词；主源使用 **OpenAlex**，免费补充 **arXiv（无需 API Key）**；如会话提供了 Semantic Scholar Key 则自动激活第 3 检索源。
  - 支持跨源识别符去重（arXiv ID / DOI / S2 ID / 标题相似与年份容差）及单源容错警告保留。
- **轻量语义重排**（[embeddings.py](../services/embeddings.py)、[rag.py](../services/rag.py)）：
  - 基于 ONNX 轻量模型 `fastembed`（`all-MiniLM-L6-v2`）+ `faiss-cpu`（不可用时自动降级 NumPy 余弦相似度 / 词汇重叠），筛选高相关摘要送入 LLM 归纳方向全景 `ResearchLandscape`。
- **写实动态 N 分支科研大树**（[treeGeometry.ts](../frontend/src/components/tree/treeGeometry.ts)、[RealisticLivingTree.tsx](../frontend/src/components/tree/RealisticLivingTree.tsx)）：
  - 移除早期的固定 3/4/5 模板限制，升级为程序化扇形分布与成对铭牌避让求解器，支持任意 $N$ 个子方向自然展开生长动画、树叶摇曳、悬停高亮预览详情与点击下钻（Offline Cached Demo 精选了 4 个方向，Live Mode 随实际归纳数量动态生长）。

### 2.2 Stage 3：关键论文全文级联获取与 25 MB 内存安全 PDF 上传
- **按需级联下载 PDF**（[fulltext.py](../services/fulltext.py)）：仅针对用户选定方向下的 2–4 篇关键论文抓取全文（`arXiv PDF → OpenAlex OA PDF → S2 OA PDF → OpenAlex Content API`），避免全量抓取触发限流；并内置 SSRF 防护与重定向剥离 `api_key`。
- **双栏学术 PDF 解析**（[pdf_parser.py](../services/pdf_parser.py)）：使用 PyMuPDF 识别页码、常见章节标题（Introduction / Method / Experiments / Limitations / Appendix 等）、剥离参考文献噪声并检测扫描件/加密损坏文件。
- **流式上传与单基线撤回**（[transport.py](../api/transport.py)、[server.py](../api/server.py)）：
  - 支持最高 `25 MB` 边读边校验流式 multipart 上传；解析失败时保留原证据并返回论文级错误，不阻塞主流程。
  - 上传仅保存在当前后端会话内存（`SessionBundle` 导出自动脱敏，不含原文件名与 PDF 正文）；支持幂等撤回至首次上传前基线，并支持在 Stage 3 动态调整 2–4 篇关键论文组合。

### 2.3 Stage 4：深度综述、4 维正交 Idea 生成与 Prior-Art 撞车核查
- **分级上下文读取**（[workflow_engine.py](../services/workflow_engine.py)）：自动切换 `direct_fulltext`、`mixed_fulltext_and_abstract`、`section_rag_fallback`（超预算时保留每篇 Abstract / Intro / Limitations / Conclusion 锚点 + RAG 选章节）与 `abstract_only`。
- **深度思考推理**（[llm_client.py](../services/llm_client.py)）：
  - 当后端 `.env` 使用 `LLM_PROVIDER=deepseek` 时，在综述、Idea 生成、Prior-Art 与实验规划环节自动开启 `thinking={"type": "enabled"}` 与 **`reasoning_effort="max"`**（180s 超时保护）；前置快速抽取环节保持关闭思考以控制耗时；对非 DeepSeek 的 OpenAI 兼容接口自动隔离扩展参数，避免 HTTP 400。
  - 内置 `json_object` 强制、Markdown 围栏剥离、Pydantic v2 校验与最多 2 次错误摘要重试。
- **防幻觉溯源校验器（Grounding Validator）**：所有引用必须命中本轮可见论文 ID、章节名与页码范围；过滤并清除夸大新颖性的绝对化表述（绝不输出 `"Novel: YES"`），过滤未经核验的 GitHub URL。
- **4 维正交 Idea + 撞车自检 + 前端排序**：强制覆盖 *Method Innovation / Robustness / Efficiency / Cross-Domain*，逐条附带 Prior-Art 撞车对比（[prior_art.py](../services/prior_art.py)），前端支持按默认 / Novelty / Feasibility / Evidence Strength / Risk 排序。

### 2.4 Stage 5：实验规划、代码仓库真实性核验与脱敏导出
- 生成结构化 `ResearchPlan`：Recommended Baselines、Datasets、Metrics、Comparison Experiment、Ablations、可勾选 **Smoke Test**（数据集最小切片、预计耗时、步骤与成功/失败信号）及难度评估。
- **代码仓库真实验证**（[repo_verifier.py](../services/repo_verifier.py)）：仅针对正文与摘要中真实提及的公开链接，通过 GitHub API 或 `HTTP 200` 实际探活，不凭空编造 Star 数或链接。
- **报告与归档导出**（[exporter.py](../services/exporter.py)）：支持一键下载当前会话的脱敏 `.json`（`SessionBundle`）与当前 Idea 的 `.md` 实验方案。

### 2.5 Live 实时流式输出、双模式与密钥安全边界
- **SSE 实时进度与 DeepSeek 思考流**（[progress.py](../services/progress.py)、[LiveProgressOverlay.tsx](../frontend/src/components/LiveProgressOverlay.tsx)）：Live Mode 期间前端不再静止卡死，实时展示耗时计时、后端阶段时间线、JSON 字符数以及实时滚动的 AI `reasoning_content` 思维链。
- **密钥职责分离**：
  - **LLM API Key 严格保留服务端**（`.env`），前端及 `/retrieval-keys` 端点对任何 `llm_*` 字段直接返回 `422` 拒绝且不回显。
  - **文献检索 Source Keys 支持用户在网页按会话选填**（[RetrievalKeysModal.tsx](../frontend/src/components/RetrievalKeysModal.tsx)）：支持 `OpenAlex API Key`（解锁全文下载 API）、`Polite Email`（同步用于 OpenAlex 与 arXiv礼貌请求头）、`Semantic Scholar Key`、`GitHub Token`，全部仅驻留当前会话内存且 `Cache-Control: no-store`；**arXiv 无需 Key 即可直接检索与下载 PDF**。
  - **L-22 隐私授权控制**：在 Live 模式分析用户手动上传的 PDF 前，后端返回 `409`（`details.requires_upload_consent=true`），必须由用户在前端显式勾选授权后才随单次请求生效。
- **完整离线演示（Cached Demo Mode）与双主题**：基于 [examples/demo_topic.json](../examples/demo_topic.json) 可零 Key 跑通完整 5 阶段（含 Stage 3“3 篇现成全文 + 1 篇触发拖拽上传回退 + `Adaptive Retrieval` 与非离线方向提示”），并提供浅色 `Botanical Paper` 与深色 `Midnight Canopy` 切换。

---

## 3. 仓库结构与“UI 改版交接边界”

如果你想从视觉风格、页面排版到组件交互整体重新设计 UI，请按以下**目录分层**修改，最大化复用现有功能：

| 目录 / 文件 | UI 改版时的职责划分 | 是否建议修改 |
| :--- | :--- | :--- |
| **`frontend/src/components/*`** | 所有阶段页面、弹窗、进度条、大树 SVG、Header 等纯粹展示与交互层 | **主战场，可放心推翻重写 / 换皮** |
| **`frontend/src/App.tsx`** & **`index.css`** | 全局状态流转、阶段路由、全局主题 CSS 变量（`[data-theme="paper"/"midnight"]`） | **按新 UI 设计自由调整** |
| **`frontend/src/api/client.ts`** | 已封装好的全部 REST 请求 + 带断帧拼接的 `ReadableStream` SSE 解析器 | **强烈建议直接复用**，只调调用方即可 |
| **`frontend/src/types/api.ts`** | 与后端 `models/schemas.py`、`api/server.py` 严格对齐的 TypeScript 类型 | **保留对齐**（不要私自删改后端字段名） |
| **`api/`** | FastAPI REST + 4 路 SSE + 线程安全会话池 `SessionStore` + 流式上传 | **稳定后端，无需改动** |
| **`services/`**、`models/`、`prompts/`、`examples/` | 业务编排、LLM/RAG/PDF 管线、Schema 契约、Prompt 模板、离线黄金数据 | **稳定后端，无需改动** |
| **`docs/SPEC.md`**, **`docs/PRD.md`**, **`docs/TECH_DESIGN.md`** | 详细 API 契约（含 §13 完整接口规范）、需求与工程决策参考 | **查阅参考** |

---

## 4. 前后端 API 与 SSE 契约速查

所有会话路由均强制 `Cache-Control: no-store`，所有错误均统一包装为 `{"error": ServiceError}` 信封（`{code, message, retryable, details}`）。详情以 [SPEC.md §13](SPEC.md) 为准。

### 4.1 后端 21 个端点一览

| 类别 | 方法与路径 | 说明 |
| :--- | :--- | :--- |
| 系统健康 | `GET /api/health` | 返回 `default_mode` 与 `api_health`（不含明文 Key） |
| 会话生命周期 | `POST /api/sessions` | 创建新会话（可选 `{run_mode}`）返回 `SessionSnapshot` |
| | `GET /api/sessions/{session_id}` | 读取当前 `SessionSnapshot`（未知或过期返回 `404`） |
| | `POST /api/sessions/{session_id}/mode` | 切换 `cached_demo` / `live` 并级联清空工作流 |
| | `POST /api/sessions/{session_id}/reset` | 传 `null` 全重置，或传 `1..5` 从指定阶段向后级联重置 |
| 检索源凭据 | `POST /api/sessions/{session_id}/retrieval-keys` | 设置当前会话 `openalex_api_key`/`openalex_email`/`semantic_scholar_api_key`/`github_token`（`null` 保留、`""` 清除；禁传 `llm_*`，传则 `422`） |
| | `DELETE /api/sessions/{session_id}/retrieval-keys` | 一键清除当前会话全部检索源凭据覆盖 |
| 阶段流转（REST） | `POST /api/sessions/{session_id}/explore` | Stage 1→2 主题探索与方向生成，返回 `SessionSnapshot` |
| | `POST /api/sessions/{session_id}/directions/select` | Stage 2→3 选择方向获取 Key Papers，返回 `DirectionSelectResponse`（Cached 未制备方向返回 `prepared_offline=false` + `notice`） |
| | `PUT /api/sessions/{session_id}/key-papers` | 更新当前方向的 2–4 篇关键论文列表 |
| | `POST /api/sessions/{session_id}/uploads` | `multipart/form-data`（`paper_id` + `file`），上限 25 MB；解析失败仍常回 `200` 并附 `result.error` |
| | `POST /api/sessions/{session_id}/uploads/revert` | 幂等撤回某篇手动上传的 PDF 至初始获取状态 |
| | `POST /api/sessions/{session_id}/restore-cached-evidence` | 在 Cached Demo 中一键恢复离线黄金证据组合 |
| | `POST /api/sessions/{session_id}/ideate` | Stage 3→4 分析 + 4 Idea + Prior-Art |
| | `POST /api/sessions/{session_id}/plan` | Stage 4→5 生成研究计划与 Repo 核验 |
| 阶段流转（SSE 流式） | `POST /api/sessions/{session_id}/explore/stream` | 与 `/explore` 同请求体，终态返回 `SessionSnapshot` |
| | `POST /api/sessions/{session_id}/directions/select/stream` | 同 `/directions/select`，终态返回 `DirectionSelectResponse` |
| | `POST /api/sessions/{session_id}/ideate/stream` | 同 `/ideate`，终态返回 `SessionSnapshot` |
| | `POST /api/sessions/{session_id}/plan/stream` | 同 `/plan`，终态返回 `SessionSnapshot` |
| 导出 | `GET /api/sessions/{session_id}/export/json` | 下载脱敏完整会话 `SessionBundle` |
| | `GET /api/sessions/{session_id}/export/markdown?idea_id=...` | 下载指定 Idea 的研究计划 Markdown 报告 |

### 4.2 SSE 事件帧协议（`frontend/src/api/client.ts` 已实现解析）
四个 `/stream` 端点输出标准 `text/event-stream`：
- `event: phase` → `{"step": "...", "message": "...", "detail": "..." | null}`（当前阶段进度说明与正在处理的论文/Idea 名）
- `event: thinking` → `{"delta": "..."}`（DeepSeek 实时思维链增量）
- `event: writing` → `{"chars": 1240}`（结构化 JSON 累计生成字数）
- `event: heartbeat` → `{"elapsed_sec": 5.0}`（防代理断连心跳）
- `event: done` → 成功终态的完整 `SessionSnapshot` 或 `DirectionSelectResponse` JSON
- `event: error` → `{"status": 409, "error": <ServiceError JSON>}`（例如缺授权 `requires_upload_consent: true` 或网络超时）

### 4.3 新版 UI 必须保留的 4 条关键交互规则
1. **以 `SessionSnapshot` 为单一真相源**：每次接口/SSE `done` 返回新快照后直接用其更新界面数据（阶段、方向、论文证据、Idea、Plan、`api_health`）。
2. **`409` L-22 上传文本授权二次确认**：当 `/ideate` 或 `/plan`（含 `/stream`）返回 `status=409` 且 `error.details.requires_upload_consent === true` 时，UI 需弹窗或勾选确认授权，然后**仅在重发当次请求时带上 `allow_uploaded_text_to_llm: true`**（该标记不持久化，下次新建计划或新请求仍需按需重新询问）。
3. **会话 `404` 自动恢复**：由于会话仅存内存，重启后端或闲置超 1 小时会返回 `404`，`client` / `App` 收到后应清理本地存储的旧 `session_id` 并调用 `POST /api/sessions` 自动重建。
4. **PDF 解析失败不阻塞**：`/uploads` 解析损坏或扫描 PDF 常返回 `HTTP 200`，前端应检查响应 `result.status !== "acquired"` 并直接在对应论文卡片内展示 `result.error.message`。

---

## 5. 组员本地启动与 UI 热更新开发指南

> 注意：`.env` 与 `frontend/dist/` 均已被 `.gitignore` 忽略，拉取仓库后需要按下面步骤初始化本地环境与前端依赖。

### 5.1 启动后端 API（终端 1，根目录）
```powershell
# 1) 创建并激活 Python 3.12+ 虚拟环境，安装依赖
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2) 启动 FastAPI（默认 8000 端口）
.\.venv\Scripts\python.exe -m uvicorn api.server:app --reload --host 127.0.0.1 --port 8000
```
- 不配任何 Key 时默认以 **`Cached Demo Mode`** 启动，你可以**零 API Key 直接点击调试 Stage 1–5 完整流程**。
- 如需联调真实 Live Mode（包括实时思考流），在根目录复制 `.env.example` 为 `.env`，填入你的 `LLM_API_KEY`（如 DeepSeek Key）后重启 `uvicorn` 即可自动激活 `Live Mode`。

### 5.2 启动前端热更新调试（终端 2，`frontend/` 目录）
```powershell
cd frontend
npm install
npm run dev
```
访问 **`http://localhost:5173`**（[vite.config.ts](../frontend/vite.config.ts) 已配置 `/api` 代理转发至 `127.0.0.1:8000`；后端 CORS 默认放行了 `localhost:5173` 与 `127.0.0.1:5173`）。

### 5.3 验证构建与单端口生产模式
改版完成后在提交 PR 前请运行：
```powershell
cd frontend
npm run build   # 先做 tsc --noEmit 类型检查，再生成 frontend/dist/
```
打包完成后回到根目录重启 `uvicorn api.server:app --host 127.0.0.1 --port 8000` 并访问 **`http://127.0.0.1:8000`**，FastAPI 会自动静态托管 `frontend/dist` 实现单端口完整运行。

---

## 6. 自动化测试与当前 MVP 边界

- **后端自动化测试**（全部脱离真实外网离线运行，覆盖 Schema、检索去重、双栏 PDF 解析、RAG 回退、DeepSeek 流式 thinking+JSON 重试、FastAPI 全链路、并发锁、流式上传上限、Retrieval Keys 隔离与 SSE）：
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -v
  ```
- **当前 MVP 刻意边界**（交接后按需再扩展）：
  - 会话池 `SessionStore` 为单进程内存模型（上限 64 会话、1 小时 TTL、无用户账号体系与数据库持久化），若需多 Worker 部署或长期保存项目需后续引入数据库（如 SQLite / Postgres）。
  - 目前仅对 DeepSeek provider 注入 `thinking` 与 `reasoning_effort="max"` 参数。

---

## 7. Update Log

Please add a short entry here every time you merge a change, and keep it in the same PR as the code. Add new entries at the bottom and do not edit other people's entries.

### 2026-12-05 · DY · Demo polish (branch `fix/demo-polish`)

While walking through the Cached Demo flow at projector resolutions (1280×720 and 1366×768), I found and fixed four issues that could affect the Wednesday demo:

| Problem | Fix | Files |
| :--- | :--- | :--- |
| Every paper showed "0 citations", because the demo fixture has no citation data | Only show the citation count when it is greater than 0 | `components/EvidenceStage.tsx`, `components/AllPapersModal.tsx` |
| Long branch names in the research tree were cut off (e.g. "Retrieval and Generato…") with no way to see the full name | Added an SVG `<title>` so the full name appears on hover | `components/tree/RealisticLivingTree.tsx` |
| After moving to the next stage, the page kept the old scroll position, so the new page opened in the middle | Scroll to the top whenever `viewStage` changes | `App.tsx` |
| Clicking "Live Mode" / "Cached Demo" or the reset button cleared all progress immediately, without asking | Show a confirmation dialog before switching mode or resetting, but only after Stage 1 | `App.tsx` |

**Note for the UI redesign:** if you rewrite `App.tsx` or `HeaderBar.tsx`, please keep the last two behaviours (scroll to top on stage change, and confirm before clearing progress).

**Known issues not fixed yet:**
- On the plan page the header wraps into two rows at 1280 and 1366 px wide.
- In Cached Demo mode without an LLM key, an uploaded PDF cannot be analysed; the only option is "Restore Cached Evidence & Continue Offline".
- Live Mode has not been tested end-to-end with real API keys yet.

### 2026-12-07 · Demo polish on the redesigned UI

Stage changes scroll to the top, and changing mode or resetting prompts for confirmation after Stage 1. The All Retrieved Papers dialog shows citation counts only when they are positive. The redesigned reading list shows author and year, and the research tree shows full branch names in the direction details.
