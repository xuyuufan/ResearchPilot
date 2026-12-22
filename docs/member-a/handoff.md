# A 成员交接说明

## 报告整合

- 将 `report.tex` 中 `BEGIN` 与 `END` 标出的三个区块（不要复制文档外壳或 `\setcounter`）分别放在摘要、第 1 节、第 3 节。保留组员的第 2 节，避免重复标题。导言区加载 `\usepackage{graphicx}`，把 `interaction-workflow.pdf` 与主文件放在同一目录。正文约 700 词，不依赖新增的参考文献键。
- 第 3 节增加了插图。模板第 5 节的两张截图来自旧界面，建议在图注中注明 “earlier interface”，并检查正文中的 Figure 1 和 Figure 2 是否用 `\ref` 自动引用。新版把重合度移入方法比较区，因此旧截图的红色标签不代表新版。
- D 的远程分支 `origin/feature/user-evaluation`，提交 `42a60c4`，包含 `evaluation/ratings.csv`、`analyze.py` 和 `dimension_summary.csv`。摘要只使用纳入分析的 5 组完整配对。计算每位参与者的 C1–C3、C4–C5、C7–C10 均值，再对参与者取平均，其中 C9 使用 6 减去原得分。未纳入的记录有一项缺失。若第 6 节变更纳入规则或数据，请同步摘要。
- 试用数据早于本次前端改动。不要声称已验证改版提高了自主性。若 B 完成个人创意注册，请在验证计划生成和导出后更新图及第 3.3 节。
- 分工文件使用 Group 6，报告模板和 D 的问卷使用 Group 52。本文没有改动封面，也没有填入未经确认的姓名或组号。

## 演示流程

基于 `origin/main` 的 `49cb2dc`。保留首页 **Review my own idea**，在 Cached Demo 中可查看 Case B 记录，Live Mode 中可以独立评估问题。它不要求先浏览文献树。

1. 走引导流程时，在 Cached Demo 选择 Adaptive Retrieval。在 Stage 3 查看关键论文，点击 **Open example analysis**。Live Mode 的按钮为 **Analyze papers and continue**。分析失败时可重试。已完成分析且证据未发生变化时，可以从论文页返回 Stage 4 复用结果。
2. Stage 4 先显示综合分析和两个平级入口。后端分析时已生成四个建议，前端在用户选择前隐藏卡片。选择 **Draft my idea** 可输入任意问题，保存、修改、恢复首版、撤销或下载。切换到 **Explore AI suggestions** 可比较方法、拒绝及恢复建议，切回草稿后保留原文。
3. Live Mode 配置模型后，点击 **Request AI feedback** 才发送草稿。反馈可忽略，修改问题后过期反馈不会继续显示。缓存演示支持本地起草，不会把 Case B 套到用户的创意上。
4. 从 AI 卡片点击 **Consider a plan**，可取消或明确确认。缓存模式打开示例，实时模式生成计划。使用上传证据时，分析与计划分别征得同意。Stage 5 可返回创意页。

## 与 B、C 的接口边界

首页和 Stage 4 共用 `POST /api/sessions/{session_id}/idea-review`。示例请求如下。

```json
{
  "original": "Can we reduce retrieval calls while keeping F1 stable?",
  "keywords": "adaptive retrieval",
  "constraints": ["One GPU", "Keep the generator fixed"]
}
```

- 问题原文最多 3000 字符，检索关键词最多 160 字符。可选限制按行去除首尾空白和空行，最多 10 条，每条最多 300 字符。标题保留在本地。评估单独检索摘要，不读取树中已选论文或上传 PDF。
- 返回 `review` 和 `titles`。前端核对原文及限制，展示问题、修改建议、对比原句和警告。缺少比较依据时提示创新性仍不确定。该请求不更新会话创意列表。
- B 仍需把个人创意注册到会话并分配唯一 `idea_id`，接入计划和导出。前端只在 Live Mode 下为当前分支中 `source=user_defined` 且 `original_idea` 的标题、问题、限制与当前版本完全一致的记录提供计划确认。正式注册时应与 B 核对字段并补充联调测试。当前不会拿 AI 卡片的 ID 替代用户草稿。
- 草稿按会话、主题和分支分开保存在页面内存。刷新、重置或切换模式前，请下载 `.txt`。当前会话导出不包括草稿。

## 验证

在仓库根目录运行 `.\.venv\Scripts\python.exe -m pytest -q`。在 `frontend` 目录运行 `npm ci`、`npm run build` 和 `npm test`。Windows 测试默认使用 Edge，也可设置 `PW_CHANNEL=chrome`。其他平台默认使用 Playwright Chromium，可先执行 `npx playwright install chromium`。

本次通过 124 项后端测试和 12 项浏览器测试。浏览器套件模拟 API。另用生产构建连接本机 FastAPI 检查了首页示例、缓存流程及两个实时评估入口。外部检索和模型回复使用离线数据，未验证线上服务和生成质量。后端仅调整了两个测试文件的 UTF-8 读取与离线测试配置。

## 可交给 D 的 LaTeX 片段

供 Appendix C 和 README 分工记录采用，提交时按实际贡献署名。

```latex
\textbf{Member A (frontend and interaction design).}
Implemented the Stage~4 draft editor and suggestion controls, integrated the existing review service, and added source labels and explicit plan confirmation. Added browser interaction tests and prepared the interaction figure, abstract, introduction and system design sections.
```

AI Usage Statement 可使用下段。由组员在实际复核后补充人工检查过程。

```latex
OpenAI Codex assisted with the interface implementation, browser tests, workflow figure and drafting of the abstract and Sections~1 and~3. Automated checks included a production build, browser tests, local API integration with simulated external services and recalculation of questionnaire means. These checks do not establish the quality of live feedback or the effect of the revised interface on users.
```

若小组仍需招募，以下文字可供 A 邀请 1 至 2 位非组员使用。先与 D 确认研究是否仍开放及实际时长，额外数据需与旧版试用分开记录。没有代发邀请或收集个人信息。

> We are inviting AI or computer science students to try two tools for developing research questions and complete a short questionnaire after each task. Participation is voluntary and you can stop at any point. Please avoid personal or confidential research material. The team will explain the procedure and ask for consent before collecting responses. Would you be interested in taking part?
