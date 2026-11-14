"""Reproduce retrieval checks on public fictional fixtures; no model calls by default."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from matterloom.qa import QA
from matterloom.store import Store, now


def at_location(source, target):
    return source["document_name"].startswith(target["file"] + "_") and (
        source.get("page_number") == target.get("page") if "page" in target else source["locator"] == target["locator"])


def evaluate(store, ids, questions, mode):
    qa = QA(store)
    rows = []
    for question in questions:
        answer = qa.ask(ids[question["matter"]], {"question":question["question"], "mode":mode, "allow_external":mode == "glm"})
        payload = answer["payload"]
        corpus = qa.corpus(ids[question["matter"]])
        sources = payload["retrieval"]["sources"]
        grouped = defaultdict(list)
        for target in question["expected_sources"]:
            grouped[(target["file"], target.get("page"), target.get("locator"))].append(target)
        targets = []
        for (file, page, locator), group in grouped.items():
            available = all(any(at_location(u, t) and t["quote"] in u["text"] for u in corpus["units"]) for t in group)
            if not available and question["category"] != "scan_required":
                raise AssertionError(f"Bad or outdated reference label: {question['id']} {group}")
            hit = all(any(at_location(s, t) and t["quote"] in s["text"] for s in sources) for t in group)
            anchor_hit = all(any(not s["context_only"] and at_location(s,t) and t["quote"] in s["text"] for s in sources) for t in group)
            targets.append({"file":file,"page":page,"locator":locator,"quotes":[t["quote"] for t in group],"available":available,"found":hit,"anchor_found":anchor_hit})
        citations = [c for claim in payload["claims"] for c in claim["citations"]]
        quotes_valid = all(any(s["source_id"] == c["source_id"] and c["quote"] in s["text"] for s in sources) for c in citations)
        allowed_ids = {u["document_id"] for u in corpus["units"]}
        isolated = all(s["document_id"] in allowed_ids for s in sources)
        issues = []
        if any(t["available"] and not t["found"] for t in targets): issues.append("retrieval_miss")
        if any(not t["available"] for t in targets): issues.append("source_unavailable_without_ocr")
        if question["category"] in {"out_of_scope", "insufficient"} and not targets and sources:
            issues.append("irrelevant_lexical_matches_need_abstention_review")
        if payload["status"] == "error": issues.append("answer_validation_or_service_error")
        if not quotes_valid or not isolated: issues.append("integrity_failure")
        if mode == "local" and question["category"] in {"calculation","conflict","multi_source"}:
            issues.append("local_mode_does_not_synthesize")
        rows.append({"id":question["id"],"matter":question["matter"],"question":question["question"],"category":question["category"],
            "expected_answer":question["expected_answer"],"must_not_infer":question["must_not_infer"],"targets":targets,
            "quotes_valid":quotes_valid,"citation_count":len(citations),"matter_isolated":isolated,
            "issues":issues,"semantic_review":"not_performed","answer":answer})
    return rows


def write_report(rows, output, mode, fixture_hash):
    targets = [t for r in rows for t in r["targets"]]
    available = [t for t in targets if t["available"]]
    with_targets = [r for r in rows if r["targets"]]
    fully_found = [r for r in with_targets if all(t["found"] for t in r["targets"])]
    summary = {"questions":len(rows),"source_targets":len(targets),"available_targets":len(available),
        "targets_found":sum(t["found"] for t in targets),"available_targets_found":sum(t["found"] for t in available),
        "anchor_targets_found":sum(t["anchor_found"] for t in available),"questions_with_targets":len(with_targets),
        "questions_with_all_targets":len(fully_found),"citation_count":sum(r["citation_count"] for r in rows),
        "all_quotations_verbatim":all(r["quotes_valid"] for r in rows),"all_results_matter_scoped":all(r["matter_isolated"] for r in rows),
        "semantic_accuracy":None,"lawyer_feedback":None,"live_model_tested":mode == "glm"}
    output.mkdir(parents=True,exist_ok=True)
    report={"created_at":now(),"mode":mode,"ocr":False,"questions_sha256":fixture_hash,"summary":summary,"results":rows}
    (output / "results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    lines=["# Cross-document Q&A: reproducible sample check", "", f"Mode: **{mode}**. OCR disabled. Question-set SHA-256: `{fixture_hash}`.", "",
        "This is a 28-question development benchmark over two fictional matters, not a held-out benchmark or a lawyer study. Gold answers and reference locations are never supplied to retrieval or the model.", "",
        f"- Available source locations found in the final context: **{summary['available_targets_found']}/{len(available)}**.",
        f"- Available source locations found among the first eight ranked passages: **{summary['anchor_targets_found']}/{len(available)}**. Final context adds ordinary DOCX table neighbors (at most 16 passages / 9,000 characters).",
        f"- All expected locations, including unavailable scans: **{summary['targets_found']}/{len(targets)}**.",
        f"- Questions with every expected source location: **{len(fully_found)}/{len(with_targets)}**; questions with no gold source are excluded from this denominator.",
        f"- Exact quotation checks: **{summary['citation_count']} citations**, all valid: **{summary['all_quotations_verbatim']}**. Matter isolation: **{summary['all_results_matter_scoped']}**.", "",
        "Targets are distinct file-page or DOCX-cell/paragraph locations with one or more literal substrings. A target counts as found only when all its labelled substrings appear in selected passages. This does not measure ranking precision, factual extraction accuracy, semantic citation support, or answer correctness.", "",
        "Local mode returns evidence, not synthesized answers. Calculation and conflict questions therefore remain answer-workflow limitations even when retrieval succeeds. Model answer correctness, refusal quality and lawyer task time require a separate live run and human review. A mocked model test is not a live result.", "", "## Observed failures and limitations", "", "| Question | Recorded issue | Missed source location |", "| --- | --- | --- |"]
    for r in rows:
        if r["issues"]:
            missing = [f"{t['file']} / {t['locator'] or 'page '+str(t['page'])}" for t in r["targets"] if not t["found"]]
            lines.append(f"| {r['id']} — {r['question']} | {', '.join(r['issues'])} | {'; '.join(missing) or '—'} |")
    lines += ["", "No incorrect model answers have been invented for this log. Inspect `results.json` for actual retrieved text, emitted claims, saved citations, expected answers and model identifiers. Use the app's answer-error, retrieval-error and should-abstain feedback labels to record subsequent manual findings.", "", "## Human review protocol", "",
        "For each live model response, independently check (1) factual correctness and missing facts, (2) whether every quoted source supports the associated claim, (3) whether all relevant conflicting sources were considered, and (4) whether uncertainty or abstention is appropriate. Record question ID, response, expected answer, erroneous citation, reviewer, date, severity and correction. Keep failed runs; do not overwrite this local baseline with a model run.", ""]
    (output / "report.md").write_text("\n".join(lines))
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    if not summary["all_quotations_verbatim"] or not summary["all_results_matter_scoped"]:
        raise SystemExit("Integrity failure; inspect results.json")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=["local","glm"],default="local")
    parser.add_argument("--allow-external",action="store_true",help="Permit up to 28 paid GLM requests using fictional samples only")
    parser.add_argument("--output",type=Path,default=ROOT/"work/stage3/qa-evaluation")
    args=parser.parse_args()
    if args.mode == "glm" and not args.allow_external: parser.error("Live mode requires --allow-external; calls may incur charges.")
    fixture=(ROOT/"evaluation/qa_questions.json").read_bytes()
    questions=json.loads(fixture)["questions"]
    manifest=json.loads((ROOT/"samples/manifest.json").read_text())
    with tempfile.TemporaryDirectory() as folder:
        store=Store(folder); ids={}
        for matter in manifest["matters"]:
            ids[matter["key"]]=store.create_matter(matter["name"])
            for entry in matter["files"]:
                path=ROOT/"samples"/matter["key"]/entry["name"]
                store.ingest(ids[matter["key"]],path.name,path.read_bytes(),False)
        rows=evaluate(store,ids,questions,args.mode)
        write_report(rows,args.output,args.mode,hashlib.sha256(fixture).hexdigest())


if __name__ == "__main__":
    main()
