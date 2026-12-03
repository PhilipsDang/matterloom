# MatterLoom v0.5 | Portfolio evaluation

The question behind the walkthrough is whether a reader can follow a payment from several documents into an editable, cited summary. The fixture has a useful trap. The reconciliation statement is dated October 21. A second receipt records CNY 20,000 on October 22. Reading the earlier balance in isolation misses a later payment.

## Scope and results

Checks ran on December 2, 2026 (Pacific time), using Python 3.12, local extraction and local retrieval. The two fictional matters contain 11 Chinese PDFs and five DOCX files. The 28 questions informed development. The reported retrieval scores describe this collection.

| Check | Observed | How to interpret it |
| --- | --- | --- |
| Ingestion without an OCR helper | 14 readable documents, two partial scans, zero failed imports | A03 and B08 retain their original page images. Their text is unavailable in this run. |
| Extraction and review | 76 purchase candidates and 53 employment candidates. All 129 started pending with locatable quotations. A second extraction added zero duplicates. | Eleven predefined literal amount/date probes were found. The seven fact categories have no exhaustive corpus-wide labels. [Per-file results](../../evaluation/results/portfolio/extraction.json) |
| Three-page fact audit | All six amounts and all three complete dates matched on the correct page. Zero missed and zero extra normalized amount/date candidates. | A06 pages 1–2 and B04 page 1 only. A value is scored by file, page and normalized value. Correct attribution of a payroll amount to its role is a separate question. [Labels and matches](../../evaluation/results/portfolio/page-facts.json) |
| Retrieval | 37/42 readable targets in the first eight ranked passages. 39/42 after adding table neighbors. 39/44 including scan targets. | 19/24 questions with at least one reference location retrieved every expected location. Four questions with no reference location are excluded from this last denominator. [Per-question output](../../evaluation/results/portfolio/qa.json) |
| Citation integrity | All 236 checked quotations matched the stored source text. Every retrieved source belonged to the selected matter. | Matching the characters verifies the quote. Whether the quote supports a particular answer requires reading both. |
| Timeline and calendar | 20 purchase suggestions and 22 employment suggestions. Zero initially eligible for export. Two simulated confirmations per matter produced two exportable items. Editing one reduced that count to one. | Separate confirmation protects calendar export. These actions were performed by the test procedure. [Item-level breakdown](../../evaluation/stage4/sample-check.json) |
| Regression suite | 107 tests passed | Includes parsing, review, retrieval, source changes, calendar gates and drafting. |
| End-to-end exports | Three files uploaded through the local service, three reviewed facts, one dated event exported, one undated task excluded, four saved draft versions | The exported Word file was reopened and checked for the edited title, reordered amounts, missing-information item and citation appendix. [Word example](sample-summary.docx) · [Calendar example](sample-calendar.ics) |

## Three questions worth inspecting

- **What does the second receipt establish?** A06 page 2 says “付款金额：人民币20,000元” and “付款日期：2026年10月22日”. These quotations support the amount and date in the example draft. Neither settles whether both parties agreed on a final balance.
- **Does the interim statement include the later payment?** For benchmark question A05, retrieval missed the statement cell containing CNY 60,000. Nearby amounts and a later receipt are insufficient to establish what that particular cell records. For A04 the designated contract page was missing, and for A08 the purchase order's model cell was missing.
- **When should the system express uncertainty?** Employment questions B13 and B14 ask about an unrelated equipment contract and an unsupported social-insurance contribution. Generic shared terms retrieved irrelevant passages. In A07 and B08 the requested evidence is on unreadable scans. A reviewer should leave all four answers unresolved on the evidence returned. Local mode presents excerpts. A live model's willingness to abstain has not been scored. [Question labels](../../evaluation/qa_questions.json) · [Detailed failure log](../../evaluation/results/local/report.md)

## Reproduce and inspect

Follow the [installation steps](../../README.md). Run the five commands in its evaluation section and run the additional three-page audit below. For the no-OCR baseline, use a fresh copy without building the optional OCR helper. Reports from the sample checks are written under `work/`. Reference labels stay outside the imported case files.

```sh
.venv/bin/python scripts/check_portfolio_facts.py
```

For the interaction check, follow the five-step payment exercise in the README. Open the exported DOCX and compare its three numbered references against A01 and A06. In the sample ICS, inspect the single all-day event dated 20261022. The [50-second video](walkthrough.mp4) uses captioned captures of the actual local interface with fictional data and simulated reviews.

## Human evaluation status

No practicing lawyer has completed the feedback tasks. There are no observed completion times, independent quality ratings, or estimates of time saved. Whole-corpus extraction precision and recall, live GLM answer correctness, systematic semantic citation support and Chinese scan accuracy remain open measurements. The [session guide](../feedback-session.md) and [blank worksheet](../../evaluation/stage4/feedback-template.csv) preserve the tasks for a real participant.
