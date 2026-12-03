# MatterLoom | 律脉

MatterLoom is a local Chinese-language workspace for lawyers. Open a matter, bring its documents together, and trace each proposed fact back to a PDF page or Word table cell. Reviewed facts can become an editable summary. Confirmed, dated arrangements can become calendar entries.

[Watch the 50-second Chinese walkthrough](docs/portfolio/walkthrough.mp4) · [Read the evaluation and failure cases](docs/portfolio/results.md) · [Explore the fictional case files](samples/README.md)

## Run the demo

Use Python 3.12. From the project directory, run the following in a macOS or Linux terminal. Installing the dependencies needs an internet connection. The sample workflow then runs locally without an API key.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
sh run.sh
```

Open [the local workspace](http://127.0.0.1:8501) while the terminal is running. Select **查看模拟案卷** to import one of the two eight-document collections. Alternatively, choose **新建事项** to upload selected files. Your changes persist in the local `data/` directory. Stop the server with Ctrl+C. If the port is occupied, use `sh run.sh --port 8502` and open port 8502.

## Follow a payment from the receipt to the draft

1. Create a matter and upload **A01**, **A05** and **A06** from [the purchase bundle](samples/purchase). The contract, reconciliation statement and two-page payment record share one matter.
2. In **文件问答**, ask **两笔付款回单分别记载了哪些金额？** Open the two A06 citations. Page 1 records CNY 40,000 and page 2 records CNY 20,000. Check the dates against the statement before drawing a conclusion about the balance.
3. In **事实审核**, select **提取事项信息**. Inspect and confirm the contract price, the second payment amount and the second payment date. Edit the wording to say what the source actually records.
4. In **时间线与待办**, generate suggestions. Review the October 22 payment as an event that occurred and confirm it. Add an undated task to verify the reconciliation. Preview the calendar export. Only the eligible dated event should appear for download.
5. In **事实摘要**, generate a summary from the three confirmed facts. Try **把金额记录放在最前面** and **新增待补充：双方确认的对账记录**. Edit the text, save and export Word. Open the document to inspect its source appendix.

The [employment bundle](samples/employment) offers a second exercise. Compare the salary standard, gross pay and bank receipt. Distinguish a proposed departure date from a confirmed handover. Both collections contain fictional parties and transactions. Their reference answers live outside the document importer.

## Architecture

![Local document ingestion, retrieval, review and export paths](docs/portfolio/architecture.svg)

The browser uses a local Python service. PDF parsing uses pypdf, preview rendering uses pypdfium2, and Word parsing and export use python-docx. The local question mode retrieves original passages across the current matter. An optional GLM integration can synthesize answers when configured and explicitly enabled. Drafting uses a template with three supported revision commands and direct text editing. The [user guide](USER_GUIDE.md) covers OCR setup, model configuration, review history and export behavior.

## What the evaluation found

On two fictional matters, 14 of 16 documents yielded readable text with OCR disabled. Across 28 development questions, the retriever found 39 of 42 readable target locations. All 236 checked quotations matched stored text. A question about an unrelated equipment contract still retrieved passages from the employment matter. Quote integrity and answer relevance are separate checks. Lawyer task times, real-world extraction accuracy and live-model answer quality remain unmeasured.

Reproduce the checks after installation:

```sh
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python scripts/check_samples.py
.venv/bin/python scripts/check_extraction.py
.venv/bin/python scripts/check_qa.py
.venv/bin/python scripts/check_timeline.py
```

The [evaluation report](docs/portfolio/results.md) gives denominators, individual failures and the scope of each check. The [question set](evaluation/qa_questions.json) includes expected sources and unsupported inferences. The [lawyer feedback worksheet](docs/feedback-session.md) is ready for a future session.

## License

The project and bundled fictional materials are available under the [MIT license](LICENSE).
