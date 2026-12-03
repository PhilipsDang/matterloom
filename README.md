# MatterLoom | 律脉

**Trace the facts. Build lasting legal knowledge.**

MatterLoom is a local workspace for organizing Chinese legal matter documents. It supports matter creation, multiple-file uploads, original-file storage, page-by-page PDF viewing, structured information review, matter-scoped cross-document retrieval with traceable quotations, reviewed timelines and to-dos, confirmed-date calendar export, and editable fact summaries with Word export. The interface and sample materials are in Chinese.

## Project status

Version: **0.5.0**. This is a single-user development prototype.

- Implemented: document ingestion and viewing; structured extraction and review; cross-document Chinese keyword retrieval; optional GLM answers with validated source quotations; question history and JSON export; timeline/to-do review, calendar export, and interactive fact-summary drafting.
- Included: **16 fictional sample documents** across two matters: 11 PDFs, including two image-only scans, and five DOCX files.
- **107 automated tests passed.** The December 2 fictional demonstration exercised multipart upload, cited Q&A, source review, task confirmation, calendar export and Word drafting through the running service. An in-app browser check applied a revision to the prepared summary and downloaded its Word file. Calendar-client import and lawyer feedback remain pending.
- Timeline fixture checks: **42 pending suggestions** across the two matters, initially **zero exportable**. A clearly labelled automated procedure confirmed and exported two records per matter, then edited one and verified that only the other remained exportable. These simulated actions are not lawyer feedback. [Fixture results](evaluation/stage4/sample-check.json).
- Local extraction: **129 pending candidates** from 14 readable sample documents; every stored quotation was found in its referenced source. Eleven predefined literal amount/date probes were found. These are operational checks, not precision, recall, or semantic correctness scores.
- Q&A development benchmark: **28 questions**, **39/42 readable source locations** retrieved (**36/42** in the initial run); **39/44** when two unavailable scan locations are included. **236 quotations** were checked verbatim. These are source-location checks, not answer-accuracy or semantic-support scores. [Results and observed failures](evaluation/results/local/report.md).
- GLM: extraction and Q&A adapters, response validation, and error paths were tested with simulated responses. No live GLM request or model-quality evaluation was performed; local mode provides source passages without synthesized conclusions.
- Sample ingestion: 14 documents completed text extraction; two scans retained their original pages and reported that OCR needed attention. These counts are parsing outcomes, not extraction-accuracy scores.
- OCR: the optional Apple Vision helper compiled, but actual recognition failed in the implementation environment. Chinese OCR is not yet verified.
- Start the local preview in your own terminal with `sh run.sh`, or use the macOS launcher. The restricted implementation session could not start the v0.4 server. A local Git repository exists in the original workspace; the downloadable archive does not include Git metadata.

Entity resolution and automatic conflict reconciliation remain planned. The timeline supports explicit user-selected calendar-day arithmetic, not automatic legal deadline determination. Q&A retrieves original document text within one matter. It does not treat edited review records as source truth or search across separate matters. Conflicting statements remain evidence to inspect.

## Quick start from the download

Use **Python 3.12**. The commands below target macOS or a Unix-like shell. Install dependencies with network access, then run the application locally:

```sh
cd MatterLoom
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
sh run.sh
```

Open [http://127.0.0.1:8501](http://127.0.0.1:8501). Use the sample collection button, labeled **查看模拟案卷**, to import either fictional matter.

Press **Control-C** in the server terminal to stop the application. If port 8501 is already in use:

```sh
sh run.sh --port 8502
```

To initialize version control in an extracted copy, optionally run `git init -b main`. This is not required to start the application.

### Using the existing development workspace

The original workspace already contains a `.venv` that uses the bundled Codex Python packages. From that project directory, run `sh run.sh` without reinstalling dependencies. This environment is machine-specific and is not included in the download.

After dependencies are installed, macOS users can also double-click `启动律脉.command` to start the server. This launcher does not initialize Git.

When upgrading an existing installation, stop the running service, install the updated dependencies, and restart it. Startup adds any missing review, Q&A, timeline and calendar-export tables to the existing database without replacing matters, documents, or original files. Keep the existing `data/` directory. Do not run different application versions against the same data directory simultaneously.

## What the prototype does

1. Create a matter or import a sample matter.
2. Select multiple PDF/DOCX files or drag them into the upload area. Each file is limited to 20 MB; each PDF is limited to 100 pages.
3. Check each document's parsing status: complete, needs review, failed, or pending.
4. Select a PDF and compare the original page image with the extracted text. Page references use the PDF file's page order, which may differ from printed page numbers.
5. Select a DOCX file to view text by body paragraph or table-cell location. Download the original to inspect its layout; the application does not invent fixed page numbers for Word documents.
6. Review the reason for partial or failed parsing and retry when appropriate.
7. Open **事实审核**, choose **本地规则**, and click **提取事项信息**. Every new candidate starts as pending.
8. Click a quotation to open its PDF page or DOCX paragraph/table cell. The matching text is highlighted; use the original-page tab to compare it with the PDF image.
9. Use **修改 / 审核** to edit the category, title, value, optional normalized value, uncertainty, and review note; select pending, confirmed, uncertain, or removed. Removal preserves history and can be reversed through the removed-items filter.
10. Use **手动补充** to add a missed fact from the currently selected document. Supply an exact continuous quotation; the new entry starts as pending. Use **修改记录** to inspect earlier versions.

Original files and SQLite records are stored in `data/` by default. Closing the page or restarting the application does not delete them. To use another data directory:

```sh
sh run.sh --data-dir /path/to/local/workspace
```

Identical file contents are deduplicated within a matter, even if the filenames differ. Changed contents are stored as a separate document; automatic version replacement is not implemented. Separate matters can each retain a copy of the same original.

## Structured information and review

The seven categories are **person, organization, amount, date, event, claim, and open question**. Each record stores a short label, a value or statement, an optional normalized value, an uncertainty explanation, source quotations, review status, and review history. PDF citations use file-page order; DOCX citations use body/table coordinates.

The local extractor is a conservative rule baseline. It identifies common role-labelled names, organizations, Arabic-numeral amounts in yuan, explicit dates, and sentence-level event/claim/missing-information cues. It preserves negation and proposal wording in quoted statements. It does not reliably resolve pronouns, party roles, Chinese written-out monetary amounts, cross-page sentences, table semantics, or conflicts. Long PDF line wrapping is handled heuristically and still needs review. Relative or yearless dates remain unnormalized; no deadline arithmetic is performed.

Candidate and edit payloads are validated with Pydantic. Date normalized values must be valid `YYYY-MM-DD` dates; monetary values use a currency code and number, such as `CNY 100000`. Unknown values stay null. Quotations must occur verbatim within an allowed source unit. This proves that a quotation exists, **not that it supports the associated interpretation**; the reviewer must check that relationship.

Exact repeated candidates are skipped without overwriting human edits or restoring removed records. Different wording or sources may produce separate candidates. Original extraction values and citation snapshots remain available after edits. Concurrent edits from an outdated editor return a conflict instead of overwriting a newer revision.

If reparsing changes a cited source unit, its location, or extraction method, affected confirmed records become uncertain and retain the old quotation. Unavailable citations cannot be confirmed. Re-extract and review a new record, then remove the superseded entry. Unchanged reparsing preserves confirmation. Only confirmed records with currently valid sources have `eligible: true`; the timeline/calendar module checks that property for linked facts, and draft generation and export check the source facts as well.

### Optional GLM extraction and Q&A

Local mode needs no API key and sends no documents to a model service. To enable GLM, set these environment variables before starting the app:

```sh
export GLM_API_KEY='your-api-key'
export MATTERLOOM_GLM_MODEL='your-exact-supported-text-model-id'
sh run.sh
```

The model ID above is a placeholder: replace it with the exact supported text model identifier for your account. Do not paste a key into chat, source files, or Git. The app reads process environment variables; it does not automatically load a `.env` file. Keys are never returned to the browser or included in history.

In **事实审核**, select **GLM 模型** and check the consent box before clicking **提取事项信息**. This sends each document's parsed text to the fixed official endpoint `https://open.bigmodel.cn/api/paas/v4/chat/completions` and may incur API charges. Original PDF/DOCX binaries, other matters, evaluation labels, and reviewer history are not sent. Selecting GLM alone or uploading a file does not trigger external processing. Consent resets on matter or mode changes.

The adapter uses JSON-object output, validates each candidate and exact quotation, and records requested/returned model IDs and the extraction schema/prompt version. It sends text in batches of up to roughly 6,000 characters, allows at most 20 batches per file, and sets a 90-second timeout per request. It does not silently truncate inputs or retry paid calls. If a later batch fails, that document's new candidates are not committed; earlier API requests may still have been billed. Earlier saved reviews remain intact. Invalid individual candidates are omitted and counted in the extraction log; incomplete source parsing is also reported.

The adapter follows the [official GLM chat-completion API](https://docs.bigmodel.cn/api-reference/%E6%A8%A1%E5%9E%8B-api/%E5%AF%B9%E8%AF%9D%E8%A1%A5%E5%85%A8) and [Pydantic model validation](https://docs.pydantic.dev/latest/concepts/models/). Live compatibility depends on the configured model and still needs testing with fictional material.

## Cross-document retrieval and Q&A

1. Import or upload documents into one matter, then open **文件问答**.
2. Enter a standalone question with the relevant person, event or date. Each request is independent; earlier chat history is not sent as context.
3. Start with **本地原文检索**. This works offline and returns exact passages, including ordinary DOCX table context. It does **not** calculate a balance, reconcile disputes or synthesize an answer.
4. For a synthesized answer, configure GLM as above, select **GLM 综合问答**, and grant the per-question consent. Only the current question, selected text, its file names/locations and aggregate coverage counts are sent. Consent resets after submission and on matter/mode changes. No original binaries, other matters, reference answers, earlier questions or human review history are sent.
5. Click a citation to open and highlight the source page or DOCX paragraph/cell. Use the original PDF image to verify OCR text. DOCX does not receive invented page numbers.
6. Label a result as useful, answer error, retrieval error, or should abstain; add a note and save. **导出本次记录** downloads the question, answer, selected evidence, model metadata and current feedback as JSON.

The screen distinguishes local evidence, model answers awaiting review, partial answers, insufficient evidence and validation/service errors. Invalid model quotes or source IDs reject the whole generated answer. A real quotation can still be irrelevant or support a different interpretation: exact matching does not prove semantic support. No-match and missing-text conditions do not establish that an event never occurred.

The coverage notice lists unreadable files and partial parsing. If a model claims full support while some documents are unreadable or incomplete, the answer is marked partial. A changed corpus invalidates the answer snapshot, including a reparse or a new upload. Old answers remain available with their original citations and a stale warning; ask again against current materials. Changes during a model call prevent the old answer being adopted. The UI shows the latest 30 questions per matter, while older records remain in SQLite.

Retrieval uses normalized Chinese character bigrams/trigrams, numeric terms, modest query expansion and BM25 ranking. Normalization never changes stored quotes. It scores the entire readable matter, chooses up to eight passages across multiple files (up to three per file and one per table row), then includes ordinary DOCX row/header neighbors. The final context is capped at 16 passages / 9,000 characters. Each passage is at most 700 characters with 100-character overlap. Limits are explicit: 20,000 source units, two million characters and 10,000 passages per matter. Unsupported scale raises an error instead of silently omitting documents. No embedding model or vector database is required yet.

This small lexical baseline still misses paraphrases and some relevant context; generic terms can retrieve irrelevant passages. It does not guarantee that all conflicting evidence is present. The included development questions informed one ranking revision, so their results must not be presented as held-out performance. [Design, remaining failures and verification](docs/stage3-qa.md).

## Demo: from upload to reviewed fact summary

1. Create a purchase matter and upload A01 (contract), A05 (interim statement) and A06 (two payment receipts) from the fictional purchase bundle.
2. Open **文件问答**, ask which dates and amounts appear in the receipts, then click the second payment citation. Compare the 20,000 yuan payment with A06 page 2.
3. In **事实审核**, run local extraction. Check the contract total, the second payment amount and its date against the original pages. Edit the values into clear statements with attribution, then confirm those three records. The draft uses the reviewed wording.
4. In **时间线与待办**, generate suggestions, review the role of the second payment date and confirm the arrangement. Add a follow-up to check whether the statement includes the additional payment. Leave its date open until the follow-up is scheduled.
5. In **事实摘要**, choose the confirmed facts and generate the summary. Missing sections display **待补充**. Click a numbered source to inspect the original document.
6. Enter **把金额记录放在最前面**, then **新增待补充：双方确认的对账记录**. Edit the title directly, save, and export Word. The editable document includes a numbered appendix with the quoted text and locations.

Each matter has a current summary. Generation, typed instructions and direct edits create saved versions. The interface shows the latest 30 changes. Regeneration replaces the editor content. Export a copy before regenerating if you need an independently editable older version. Saving from an outdated version raises a conflict. Recheck any cited fact that changes or loses confirmation before exporting. Numbered references track the source snapshot. Lawyers should verify any prose they add by hand.

Drafting works offline. Its three supported instruction forms move a named section to the beginning, delete a numbered entry, or append a missing-information item. Other edits can be made directly in the text. The prototype leaves unresolved payment balances and disputed deductions for review.

## Timeline, to-dos and calendar export

Open **时间线与待办** after extracting information in **事实审核**. Click **从信息生成建议** to create pending timeline events from date facts and undated to-dos from open questions. Suggestions do not confirm themselves, even when a source fact has already been reviewed. Repeating generation preserves existing edits and exclusions.

For each sourced item:

1. Click its quotation and check the original. Use **审核来源信息** to confirm the linked fact.
2. Click **修改** to name the event or task, select its date meaning, and record the date basis. Distinguish an event that happened, a proposal, a document date, an agreed deadline and a follow-up arrangement.
3. Click **确认安排** and enter a review note. This confirms the arrangement separately from its supporting fact. An undated task can be accepted as work to do, but it cannot enter the calendar.
4. Open **预览日程导出**. Review included items and exclusion reasons, select the items to export, then download the `.ics` file.

Only confirmed items with complete dates, an explicit date meaning/basis, and still-eligible source facts can be exported. Editing an arrangement resets it to pending. Changing or unconfirming its supporting fact revokes the arrangement's confirmation. Stale preview requests are rejected on the server. Completed, excluded, uncertain, undated or source-invalid records cannot bypass these checks by calling the export route directly.

Use **手动补充** for a personal follow-up or a missed event. Manual records without a linked fact are visibly labelled and require their own date basis and confirmation. Source-backed records retain exact quotations and review history. Different sources may still yield duplicate or conflicting suggestions; a lawyer must reconcile or exclude them.

Yearless dates and relative deadlines remain unresolved. **按自然日计算** takes a manually verified base date and a signed day offset (base date = offset zero). It handles calendar arithmetic, including leap days, but does not apply business days, holidays, service rules or statutory deadline rules. Missing inputs produce no calendar date. The reviewer must decide the appropriate basis and offset before confirming.

The export uses all-day events, so it does not guess times or shift dates with a device time zone. To-dos become all-day follow-up events, not synchronized calendar tasks. Files include the matter name, item title, date basis, notes and source file locations; they do not send invitations or write to an external calendar. The implementation follows [RFC 5545](https://www.rfc-editor.org/rfc/rfc5545), with UTF-8 line folding, escaping, stable UIDs and exclusive next-day end dates. Client import behavior is not yet verified.

**Exports are static snapshots.** Later changes or completion in MatterLoom do not update or delete previously imported calendar entries. Repeated imports may produce duplicates depending on the client. Use a separate test calendar if you choose to test an import.

[Stage-four design and verification](docs/stage4-timeline.md) describes the schema, API, confirmation rules and remaining checks. `scripts/check_timeline.py` uses temporary fictional data and writes its report plus two demonstration calendar files under `work/stage4/sample-check/`. Its confirmation steps are simulated test actions, not real lawyer decisions.

### First lawyer feedback session

The first real feedback session has **not happened yet**. The [participant task guide](docs/feedback-session.md), [facilitator notes](evaluation/stage4/facilitator-notes.md) and [blank feedback sheet](evaluation/stage4/feedback-template.csv) are ready. Use the fictional matters for a 30–40 minute session with your father, recording time, assistance, errors and actual edits. All feedback rows start as `not_started`; no feedback or efficiency results have been invented.

## Optional OCR on macOS

An Apple Vision adapter is provided for local recognition without an external model API. It requires the macOS Swift compiler:

```sh
sh scripts/setup_ocr.sh
```

Compilation only prepares the helper; it does not establish that recognition works. Enable the scan-recognition option, labeled **识别扫描件**, and test sample A03 or B08. If recognition fails, the document is marked as needing review and its original page remains available.

Without a working OCR engine, disable scan recognition and begin with text-based PDFs and DOCX files. Native OCR for other platforms is not included. A tested Docling or other OCR backend can later be integrated through `matterloom/parsing.py`.

## Implementation

| Component | Current implementation |
| --- | --- |
| Interface | HTML, CSS, and JavaScript with no external frontend assets |
| Local service | Python standard-library HTTP server |
| PDF text extraction | pypdf |
| PDF page rendering | pypdfium2 |
| DOCX text extraction | python-docx |
| Optional scan recognition | Apple Vision via a Swift helper |
| Persistence | SQLite metadata and local original files |
| Fact extraction | Local rules; optional, explicitly enabled GLM JSON output |
| Validation and review | Pydantic; source hashes; SQLite revision history |
| Retrieval and Q&A | Chinese BM25; bounded source context; optional GLM; saved answer snapshots and feedback |
| Timeline and calendar | Reviewed events/tasks; source invalidation; all-day iCalendar snapshots |
| Sample generation | ReportLab and python-docx |

The initial plan proposed Streamlit and Docling. Those dependencies could not be installed in the implementation environment, so this prototype uses the available components above. It has not established that this stack outperforms the original proposal. See [implementation decisions](docs/decisions.md) for the rationale and boundaries; that document is currently in Chinese.

The default workflow processes documents locally. External model processing occurs only when GLM is configured, selected, and explicitly enabled for the current matter through the consent checkbox. Package installation also requires network access.

## Tests and sample checks

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/check_samples.py
.venv/bin/python scripts/check_extraction.py
.venv/bin/python scripts/check_qa.py
.venv/bin/python scripts/check_timeline.py
```

Tests use temporary directories rather than personal workspace data. HTTP-handler tests exercise actual request and multipart-upload parsing without opening a listening port; they complement earlier browser checks but do not establish that the new v0.4 browser flow works end to end.

The [verification record](docs/verification.md), currently in Chinese, documents the implementation checks and remaining manual checks. The OCR adapter contract test uses a simulated recognition response and is not a measurement of real OCR quality.

[Stage-two design and acceptance notes](docs/stage2-review.md) explain the information schema, review transitions, known failure cases, and remaining browser/model checks. `scripts/check_extraction.py` uses temporary data and local mode only, and writes its report under `work/stage2/`.

[evaluation/reference.json](evaluation/reference.json) contains supporting reference facts. [evaluation/qa_questions.json](evaluation/qa_questions.json) supplies 28 questions, expected answers, source targets and forbidden inferences for the Q&A development benchmark. `scripts/check_qa.py` writes detailed results and observed failures to `work/stage3/qa-evaluation/` by default. Published initial and revised local runs are included under `evaluation/results/`. It is deliberately kept separate from uploaded matter documents and is not included in the application's sample import.

To run a **paid live-model evaluation** later, first configure GLM and review the fictional fixtures, then explicitly enable external calls:

```sh
.venv/bin/python scripts/check_qa.py --mode glm --allow-external --output work/stage3/glm-evaluation
```

This can make up to 28 GLM requests. Use a separate output folder to retain the local baseline. The script records outputs and citation integrity; semantic answer correctness and refusal quality still require manual review against each question's expected answer. [Recorded implementation-review example](evaluation/manual_findings.json) is an engineering observation, not feedback from a lawyer.

## Repository layout

```text
matterloom/             Persistence, parsing, review, retrieval, Q&A, timeline, calendar, server
web/                    Browser interface
samples/                Two fictional matter bundles and their manifest
evaluation/             Q&A tests, timeline fixture results and blank lawyer-feedback records
scripts/                Sample generation, validation, and OCR build tools
tests/                  Data, review, retrieval, Q&A, timeline/calendar and HTTP tests
docs/                   Implementation decisions and verification record
requirements.txt        Dependency version ranges
requirements-lock.txt   Direct dependency versions used during verification
run.sh                  Local application launcher
启动律脉.command         macOS double-click launcher
data/                   Personal matters and originals, ignored by Git
work/                   Generated QA files and OCR executable, ignored by Git
outputs/                Distribution archives, ignored by Git
```

The version file pins the direct dependencies used during verification; it is not a complete transitive dependency lock.

## Download contents

The archive includes all project source files, both English README files, the complete set of 16 sample documents, reference answers, tests, scripts, dependency files, and project documentation. `PACKAGE_CONTENTS.txt` inside the archive lists the packaged files and their SHA-256 checksums.

Machine-specific virtual environments, Git metadata, personal matter data, secrets, caches, compiled OCR binaries, and temporary test databases and working intermediates are excluded. The published fictional evaluation snapshots are included. Recreate the environment and compile the optional OCR helper using the commands above.

## Known limitations

- No lawyer usability study has been completed; efficiency and legal accuracy have not been established.
- The local baseline produces review candidates, not verified legal facts. Quotation matching is not semantic entailment; live GLM accuracy has not been evaluated.
- Scans without readable OCR text do not generate candidates. This does not mean that those documents contain no relevant information.
- PDF tables are currently extracted as text. Complex columns and table structure may not retain their original reading order.
- Mixed text-and-image PDF pages require review of image regions. Failed OCR does not remove the original file.
- DOCX extraction covers body paragraphs and ordinary tables. The parser flags supported detections of revisions, images, headers or footers, text boxes, footnotes, and nested tables for manual review. It does not provide Word's original paginated layout.
- The service binds only to `127.0.0.1`. It has no login, team permissions, or production deployment safeguards and should not be exposed to the public internet.
- The interface and sample documents are intentionally in Chinese. Both README files are in English; project notes include Chinese design notes and English evaluation reports.
