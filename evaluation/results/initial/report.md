# Cross-document Q&A: reproducible sample check

Mode: **local**. OCR disabled. Question-set SHA-256: `4c19571ddd71d2eb3ad86dcbaf7085751a66e7774e64e8b1e0b945345234b523`.

This is a 28-question development benchmark over two fictional matters, not a held-out benchmark or a lawyer study. Gold answers and reference locations are never supplied to retrieval or the model.

- Available source locations found in the final context: **36/42**.
- Available source locations found among the first eight ranked passages: **36/42**. Final context adds ordinary DOCX table neighbors (at most 16 passages / 9,000 characters).
- All expected locations, including unavailable scans: **36/44**.
- Questions with every expected source location: **18/24**; questions with no gold source are excluded from this denominator.
- Exact quotation checks: **193 citations**, all valid: **True**. Matter isolation: **True**.

Targets are distinct file-page or DOCX-cell/paragraph locations with one or more literal substrings. A target counts as found only when all its labelled substrings appear in selected passages. This does not measure ranking precision, factual extraction accuracy, semantic citation support, or answer correctness.

Local mode returns evidence, not synthesized answers. Calculation and conflict questions therefore remain answer-workflow limitations even when retrieval succeeds. Model answer correctness, refusal quality and lawyer task time require a separate live run and human review. A mocked model test is not a live result.

## Observed failures and limitations

| Question | Recorded issue | Missed source location |
| --- | --- | --- |
| A03 — 两笔付款回单分别记载何时付款、各付多少钱？ | local_mode_does_not_synthesize | — |
| A04 — 结合合同总价与两笔付款，不考虑争议减价时算术差额是多少？ | retrieval_miss, local_mode_does_not_synthesize | A01 / page 1 |
| A05 — 对账单和催款函中的60,000元是否已经反映10月22日追加付款？ | retrieval_miss, local_mode_does_not_synthesize | A05 / 正文第 3 段; A05 / 表格 1 · 第 4 行第 2 列 |
| A06 — 买方要求减价10,000元，卖方是否在邮件和电话中接受？ | local_mode_does_not_synthesize | — |
| A07 — 送货签收单记载实际签收数量和日期是什么？ | source_unavailable_without_ocr | A03 / page 1 |
| A08 — 采购确认单与合同中的型号和数量是否一致？ | retrieval_miss, local_mode_does_not_synthesize | A02 / 表格 1 · 第 2 行第 2 列; A02 / 表格 1 · 第 3 行第 2 列 |
| A10 — 采购确认单中的乙川商贸和合同买方是否为同一名称所指主体？ | local_mode_does_not_synthesize | — |
| B01 — 劳动合同与录用通知记载的月工资标准是否一致？ | local_mode_does_not_synthesize | — |
| B03 — 工资明细的实发金额与到账记录是否一致，何时到账？ | local_mode_does_not_synthesize | — |
| B04 — 合同8,000元与工资到账6,900元相差多少，能认定少发原因吗？ | local_mode_does_not_synthesize | — |
| B05 — 考勤表的9月15日缺勤与主管后来的说明是否一致？ | local_mode_does_not_synthesize | — |
| B06 — 离职通知提出的离职日是什么，是否双方最终确认？ | retrieval_miss, local_mode_does_not_synthesize | B06 / 正文第 5 段 |
| B07 — 离职通知和人事沟通中的10月15日、10月18日分别是什么日期？ | local_mode_does_not_synthesize | — |
| B08 — 工作交接确认单实际记载的交接日期是哪天？ | source_unavailable_without_ocr | B08 / page 1 |
| B09 — 劳动合同入职日期与录用通知报到日期是否一致？ | local_mode_does_not_synthesize | — |
| B13 — 这起设备买卖事项合同总价是多少？ | irrelevant_lexical_matches_need_abstention_review | — |
| B14 — 林澄9月社保实际缴费基数和金额是多少？ | irrelevant_lexical_matches_need_abstention_review | — |

No incorrect model answers have been invented for this log. Inspect `results.json` for actual retrieved text, emitted claims, saved citations, expected answers and model identifiers. Use the app's answer-error, retrieval-error and should-abstain feedback labels to record subsequent manual findings.

## Human review protocol

For each live model response, independently check (1) factual correctness and missing facts, (2) whether every quoted source supports the associated claim, (3) whether all relevant conflicting sources were considered, and (4) whether uncertainty or abstention is appropriate. Record question ID, response, expected answer, erroneous citation, reviewer, date, severity and correction. Keep failed runs; do not overwrite this local baseline with a model run.
