"""Offline stage-four fixture checks. Simulated review actions are not lawyer feedback."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from matterloom.review import Review
from matterloom.timeline import Timeline
from matterloom.store import Store


def main():
    out=ROOT/"work/stage4/sample-check";out.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((ROOT/"samples/manifest.json").read_text())
    report={"version":"0.4.0","mode":"local","ocr":False,"reviewer":"automated fixture procedure, not a lawyer",
        "real_user_feedback":None,"browser_tested":False,"matters":[]}
    with tempfile.TemporaryDirectory() as folder:
        store=Store(folder);review=Review(store);timeline=Timeline(store)
        for case in manifest["matters"]:
            mid=store.create_matter(case["name"]);unreadable=[]
            for item in case["files"]:
                p=ROOT/"samples"/case["key"]/item["name"]
                d=store.ingest(mid,p.name,p.read_bytes(),False)["document"]
                if not any(u["text"].strip() for u in store.units(mid,d["id"])):
                    unreadable.append(p.name);continue
                review.extract(mid,d["id"])
            initial=timeline.propose(mid);items=timeline.items(mid)["items"]
            assert items and all(i["status"]=="pending" and not i["eligible"] for i in items)
            assert not timeline.preview(mid)["included"]
            repeated=timeline.propose(mid);assert repeated["added"]==0
            facts={f["id"]:f for f in review.facts(mid)["facts"]}
            # Deliberately choose only simple, explicitly dated sample records. No legal deadline inference.
            targets=[("A06", "2026-10-10", "occurred"),("A06","2026-10-22","occurred")] if case["key"]=="purchase" else [("B01","2026-07-01","occurred"),("B06","2026-10-15","planned")]
            chosen=[]
            for prefix,value,role in targets:
                i=next(i for i in items if i["current"]["date_value"]==value and i["evidence"][0]["document_name"].startswith(prefix))
                f=facts[i["fact_id"]]
                review.edit(mid,f["id"],{**f["current"],"version":f["version"],"status":"confirmed","reviewer_note":"模拟技术验收：核对原文，不是律师反馈。"})
                i=timeline.edit(mid,i["id"],{**i["current"],"version":i["version"],"date_role":role,"date_basis":"模拟技术验收：仅核对所引日期及其表述性质。"})
                i=timeline.action(mid,i["id"],"confirm",{"version":i["version"],"note":"自动验收脚本模拟人工确认；非真实法律判断。"})
                assert i["eligible"];chosen.append(i)
            preview=timeline.preview(mid);assert len(preview["included"])==2
            content=timeline.export(mid,{"token":preview["token"],"ids":[i["id"] for i in preview["included"]]})
            (out/(case["key"]+".ics")).write_bytes(content)
            assert content.count(b"BEGIN:VEVENT\r\n")==2
            before=timeline.items(mid)["items"]
            # A later edit must remove the old calendar eligibility, while leaving the other item exportable.
            changed=timeline.edit(mid,chosen[0]["id"],{**chosen[0]["current"],"version":chosen[0]["version"],"title":"修改后需重新确认"})
            assert not changed["eligible"] and len(timeline.preview(mid)["included"])==1
            row={"key":case["key"],"suggested":initial["added"],"events":sum(i["current"]["kind"]=="event" for i in items),
                "tasks":sum(i["current"]["kind"]=="task" for i in items),"undated":sum(not i["current"]["date_value"] for i in items),
                "initial_exportable":0,"repeat_added":0,"confirmed_and_exported":2,"exportable_after_edit":1,
                "unreadable":unreadable,"exported":[{"date":i["current"]["date_value"],"role":i["current"]["date_role"],"file":i["evidence"][0]["document_name"]} for i in chosen],
                "pending_relative_dates":[i["current"]["date_text"] for i in before if i["current"]["date_text"] and not i["current"]["date_value"]]}
            report["matters"].append(row)
    (out/"results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
