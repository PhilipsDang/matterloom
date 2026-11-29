# v0.4.0 verification — 2026-11-29

- 103 automated tests passed: 73 existing plus 30 new timeline/calendar tests. JavaScript syntax and referenced element IDs checked.
- Fixture run: 42 suggestions (36 event candidates from date facts, including incomplete dates, and 6 undated to-dos). All began pending; zero were initially exportable. Two simulated confirmations per matter exported successfully; editing one removed it from subsequent export eligibility.
- Confirmation bypass attempts, stale previews, source changes, other-matter IDs, missing dates, completion and exclusion are covered by tests. ICS tests cover day arithmetic, leap dates, all-day boundaries, stable IDs, Chinese UTF-8 folding and injection-safe text escaping.
- Local server startup was blocked by this session's environment. **New v0.4 browser interactions and actual calendar-client import are not verified.** Earlier v0.3 browser results below do not establish v0.4 UI correctness.
- The lawyer feedback session has not happened. The task guide, facilitator reference and blank CSV are prepared; automated simulated confirmations are not lawyer feedback.
- See [stage-four notes](stage4-timeline.md), [sample results](../evaluation/stage4/sample-check.json) and [feedback tasks](feedback-session.md).

---

# v0.3.0 verification — 2026-11-14

- 73 automated tests passed (48 existing + 25 new); JavaScript syntax checks passed.
- A real local server and browser were tested using an isolated fictional-data directory. Verified PDF/DOCX citation highlighting, saved feedback after reload, JSON download, empty-matter isolation and abstention, stale-answer warnings, and the existing fact-review flow.
- 28-question local benchmark: 39/42 readable source targets, 39/44 including unreadable scans, 19/24 questions with all expected sources, 236/236 exact quotations, no cross-matter result leakage.
- Initial and revised raw runs are retained under `evaluation/results/`. These are development results, not held-out model accuracy. Live GLM quality and lawyer feedback remain untested.
- See [stage-three implementation and failures](stage3-qa.md) and [the complete local report](../evaluation/results/local/report.md).

---

Earlier verification records follow; their environment limitations describe those earlier stages.

# 第二阶段更新（2026-11-08）

版本 0.2.0 新增结构化提取与审核；48 项自动测试通过，14 份可读样本产生 129 条待审核候选，2 份扫描件报告无可用文字。真实浏览器与真实 GLM 调用尚未验证。完整字段、测试边界与人工验收步骤见 [第二阶段验证记录](stage2-review.md)。下文保留第一阶段的原始记录。

# 第一阶段验证记录

日期：2026-11-01。结果来自当前工作目录的实际运行，不代表律师实测。

## 已执行

| 检查 | 结果 |
|---|---|
| Python 数据和 HTTP 请求处理测试 | 22 项通过 |
| JavaScript 语法检查 | 通过 |
| 16 份样本经过实际保存和解析流程 | 14 份完成，2 份部分完成，0 份整份解析失败 |
| PDF 原页渲染 | 11 份 PDF、14 页均成功渲染，逐页检查可读，无缺字或裁切 |
| Word 排版检查 | 5 份 DOCX 均经打包 LibreOffice 渲染，各 1 页；已修复中文字体缺失和默认标题横线，最终逐页检查通过 |
| 纯扫描 PDF | A03 和 B08 无文字层，保留原页并显示识别未成功提示 |
| Apple Vision | Swift 程序编译成功；实际识别调用失败，不计为 OCR 成功 |
| Git 初始化 | 初次工具运行被拒绝；后续检查已存在本地 main 分支仓库，尚无提交 |
| 本地服务启动 | 监听 127.0.0.1:8501 被当前工具环境拒绝 |
| 浏览器完整交互 | 未完成；不能将接口测试等同于浏览器测试 |

14/16 的样本解析完成比例仅表示这些文件的解析流程返回完成，不是事实抽取准确率或问答准确率。

OCR 适配器的自动化测试使用模拟识别返回值，验证来源、方法和坐标的保存；不验证真实中文识别质量。扫描失败路径另外使用真实样本检查。

## 自动化覆盖

- 多页 PDF 的文件页序号及对应文字。
- 同一事项重复内容去重，跨事项独立保留。
- 数据库重新打开后原件和解析结果仍在。
- 损坏、空文件、超大文件、不支持格式及加密 PDF。
- DOCX 段落和表格单元格的顺序与定位。
- 纯扫描页和文本／扫描混合 PDF 的部分成功状态。
- OCR 失败后保留原页。
- 重新解析不重复生成原文单元。
- 中断状态恢复及重试。
- 文件名不决定磁盘目录，原件使用内部编号保存。
- HTTP 中文文件名上传、页面图像输出、事项隔离和请求来源校验。

## 本机启动后的待检步骤

这些是待执行检查，不是已通过结果。

1. 原工作目录已存在本地仓库；从压缩包解压的新副本可执行 `git init -b main` 初始化。
2. 执行 `sh run.sh`，打开 http://127.0.0.1:8501 。
3. 创建一个新事项，检查名称和说明是否显示。
4. 导入设备买卖模拟事项，确认出现 8 份文件并显示逐份处理进度。
5. 选择 A01，切换两页，检查原文图像和提取文字是否对应。
6. 选择 A05，确认金额单元格显示“表格 1 · 第 4 行第 2 列”等位置。
7. 上传相同文件，确认提示跳过重复文件。
8. 混合上传正常文件与一个损坏的 PDF，确认正常文件不受影响。
9. 导入另一组事项，确认目录和预览不会混入前一事项。
10. 关闭服务后重新启动，确认事项和材料仍保留。
11. 在本机环境重新解析 A03、B08；如 OCR 成功，再人工核对姓名、金额与日期。若失败，保留问题记录。

## 检查记录的位置

运行生成的 `work/tests.txt`、`work/sample-check.json`、`work/pdf-qa/` 和 `work/docx-qa/` 用于本次检查，已在版本忽略规则中排除。

Word 渲染使用当前 Codex 打包的 LibreOffice；字体配置位于 `work/fonts.conf`，仅用于让渲染器识别系统中文字体。未修改系统字体或用户的桌面 LibreOffice。
