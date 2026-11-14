"""Small-corpus Chinese lexical retrieval over a consistent matter snapshot."""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

from .extraction import digest, source_hash

VERSION = "zh-bm25-v2"
STOP = {"什么", "多少", "哪些", "是否", "能否", "如何", "请问", "根据", "材料", "文件", "事项", "说明", "相关", "中的", "的是"}
# Query expansion is for recall only; these terms are not interchangeable facts.
FAMILIES = [("付款", "支付", "回单", "到账"), ("工资", "薪资", "薪酬"),
            ("总价", "总额", "金额", "价款"), ("离职", "终止", "解除"),
            ("交付", "送货", "签收"), ("减价", "折价", "减少价款"),
            ("欠款", "余额", "未付", "未付款"), ("异议", "争议", "问题")]


def normalized(text):
    return re.sub(r"(?<=\d),(?=\d)", "", unicodedata.normalize("NFKC", text).lower())


def tokens(text):
    text = normalized(text)
    words = re.findall(r"[a-z]+(?:[-_]?[a-z0-9]+)*|\d+(?:\.\d+)?", text)
    for phrase in re.findall(r"[\u4e00-\u9fff]+", text):
        for size in (2, 3):
            words.extend(phrase[i:i+size] for i in range(len(phrase)-size+1) if phrase[i:i+size] not in STOP)
        if len(phrase) == 1 and phrase not in "的了吗是多少有和与在":
            words.append(phrase)
    return words


def query_weights(question):
    result = {word: 2.0 if re.fullmatch(r"\d+(?:\.\d+)?", word) else 1.0 for word in tokens(question)}
    for family in FAMILIES:
        if any(term in question for term in family):
            for term in family:
                for word in tokens(term):
                    result.setdefault(word, .4)
    return result


def snapshot(db, matter_id):
    documents = [dict(r) for r in db.execute("SELECT id,name,kind,status,sha256,parsed_at FROM documents WHERE matter_id=? ORDER BY id", (matter_id,))]
    units = [dict(r) for r in db.execute("""SELECT u.*,d.name AS document_name,d.kind AS document_kind,
        d.status AS document_status FROM units u JOIN documents d ON d.id=u.document_id
        WHERE d.matter_id=? ORDER BY d.name,d.id,u.sequence""", (matter_id,))]
    if len(units) > 20000 or sum(len(u["text"]) for u in units) > 2_000_000:
        raise ValueError("本地检索暂限每事项 2 万个原文单元、200 万字。请拆分事项后重试，未静默省略文件。")
    fingerprint = digest({"documents": documents, "units": [(u["id"], source_hash(u)) for u in units]})
    usable = [u for u in units if u["document_status"] in {"ready", "partial"} and u["text"].strip()]
    available = {u["document_id"] for u in usable}
    coverage = {"documents": len(documents), "searchable_documents": len(available), "units": len(usable),
        "unavailable": [{"document_name": d["name"], "status": d["status"]} for d in documents if d["id"] not in available],
        "partial_documents": [d["name"] for d in documents if d["status"] == "partial"]}
    return {"fingerprint": fingerprint, "units": usable, "coverage": coverage}


def passages(units):
    result = []
    by_doc = {}
    for unit in units:
        by_doc.setdefault(unit["document_id"], []).append(unit)
    for document_units in by_doc.values():
        for unit in document_units:
            related = []
            cell = re.fullmatch(r"表格 (\d+) · 第 (\d+) 行第 (\d+) 列", unit["locator"])
            if cell:
                for other in document_units:
                    candidate = re.fullmatch(r"表格 (\d+) · 第 (\d+) 行第 (\d+) 列", other["locator"])
                    if candidate and candidate[1] == cell[1] and other["id"] != unit["id"] and (
                        candidate[2] == cell[2] or (candidate[2] == "1" and candidate[3] == cell[3])):
                        related.append(other)
            for start in range(0, len(unit["text"]), 600):
                text = unit["text"][start:start+700]
                if text.strip():
                    result.append({"source_id": digest([unit["id"], source_hash(unit), start])[:32],
                        "unit_id": unit["id"], "document_id": unit["document_id"], "document_name": unit["document_name"],
                        "page_number": unit["page_number"], "locator": unit["locator"], "method": unit["method"],
                        "source_hash": source_hash(unit), "start": start, "text": text,
                        "row_key": (unit["document_id"], cell[1], cell[2]) if cell else None,
                        "title_only": unit["document_kind"] == "docx" and unit["locator"] == "正文第 1 段" and len(text.strip()) < 30 and text.strip() in unit["document_name"],
                        "context_unit_ids": [u["id"] for u in related[:4]],
                        "index_context": " ".join(u["text"] for u in related[:4])})
                if start+700 >= len(unit["text"]):
                    break
    if len(result) > 10000:
        raise ValueError("原文片段超过本地检索上限，请拆分事项后重试。")
    return result


def search(corpus, question, limit=8):
    candidates = passages(corpus["units"])
    weights = query_weights(question)
    if not candidates or not weights:
        return {"sources": [], "coverage": corpus["coverage"], "retriever": VERSION, "ranked_count": 0}
    counts = [Counter(tokens(p["text"]) + tokens(p["index_context"])) for p in candidates]
    lengths = [sum(c.values()) for c in counts]
    average = max(sum(lengths) / len(lengths), 1)
    df = Counter(word for c in counts for word in c)
    ranked = []
    for index, (passage, count, length) in enumerate(zip(candidates, counts, lengths)):
        if passage["title_only"]:
            continue
        matches = set(count) & set(weights)
        if not matches:
            continue
        score = 0.0
        for word in matches:
            freq = count[word]
            idf = math.log(1+(len(candidates)-df[word]+.5)/(df[word]+.5))
            score += weights[word] * idf * freq * 2.2 / (freq + 1.2*(.25+.75*length/average))
        if score > .5:
            ranked.append((score, index))
    ranked.sort(key=lambda entry: (-entry[0], entry[1]))
    # Favor several documents instead of filling every slot with one long file.
    anchors, per_doc = [], Counter()
    while ranked and len(anchors) < limit:
        best = max(range(len(ranked)), key=lambda i: ranked[i][0]/(1+.35*per_doc[candidates[ranked[i][1]]["document_id"]]))
        score, index = ranked.pop(best)
        passage = candidates[index]
        if per_doc[passage["document_id"]] >= 3:
            continue
        if passage["row_key"] and any(p["row_key"] == passage["row_key"] for p in anchors):
            continue
        if any(p["unit_id"] == passage["unit_id"] and abs(p["start"]-passage["start"]) < 500 for p in anchors):
            continue
        anchors.append({**passage, "score": round(score, 4), "context_only": False})
        per_doc[passage["document_id"]] += 1
    selected, seen, size = [], set(), 0
    def append(p):
        nonlocal size
        if p["source_id"] in seen or len(selected) >= 16 or size+len(p["text"]) > 9000:
            return
        seen.add(p["source_id"]); size += len(p["text"])
        selected.append({k:v for k,v in p.items() if k not in {"index_context", "context_unit_ids", "row_key", "title_only"}})
    for anchor in anchors:
        append(anchor)
    for anchor in anchors:
        for unit_id in anchor["context_unit_ids"]:
            neighbor = next((p for p in candidates if p["unit_id"] == unit_id and p["start"] == 0), None)
            if neighbor:
                append({**neighbor, "score": 0, "context_only": True})
    return {"sources": selected, "coverage": corpus["coverage"], "retriever": VERSION,
            "ranked_count": len(anchors), "context_characters": size}
