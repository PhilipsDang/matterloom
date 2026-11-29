import json
import unittest
from datetime import date

import test_core as core
from matterloom import extraction as ex
from matterloom.review import Review, ConflictError
from matterloom.store import Store
from matterloom.timeline import Timeline, ItemData, calendar_bytes, fold


class TimelineTests(unittest.TestCase):
    setUp=core.WorkspaceTests.setUp

    @property
    def timeline(self): return Timeline(self.store)

    def manual(self,**changes):
        data={"kind":"task","title":"核对付款凭证","date_kind":"manual","date_value":"2026-12-03",
              "date_role":"followup","date_basis":"测试安排，人工选择跟进日期。"}
        data.update(changes)
        return self.timeline.add(self.matter,data)

    def confirm(self,item):
        return self.timeline.action(self.matter,item["id"],"confirm",{"version":item["version"],"note":"模拟技术验收，已核对此安排。"})

    def edit(self,item,**changes):
        return self.timeline.edit(self.matter,item["id"],{**item["current"],"version":item["version"],**changes})

    def state(self,item,status):
        return self.timeline.action(self.matter,item["id"],"state",{"version":item["version"],"status":status,"note":"测试状态转换"})

    def export(self,ids=None,preview=None):
        p=preview or self.timeline.preview(self.matter)
        return self.timeline.export(self.matter,{"token":p["token"],"ids":ids or [i["id"] for i in p["included"]]})

    def source_fact(self,value="2026年10月1日",normalized="2026-10-01",kind="date"):
        doc=self.store.ingest(self.matter,core.PDF.name,core.PDF.read_bytes(),False)["document"]
        u=self.store.units(self.matter,doc["id"])[0]
        return Review(self.store).add(self.matter,{"kind":kind,"label":"测试日期","value":value,"normalized_value":normalized,
            "evidence":[{"unit_id":u["id"],"quote":"签署日期：2026年10月1日"}]})["fact"]

    def review_fact(self,fact,**changes):
        return Review(self.store).edit(self.matter,fact["id"],{**fact["current"],"version":fact["version"],"status":"confirmed","reviewer_note":"测试核对",**changes})

    def linked_confirmed(self):
        fact=self.review_fact(self.source_fact())
        self.timeline.propose(self.matter)
        item=self.timeline.items(self.matter)["items"][0]
        item=self.edit(item,date_role="document_date",date_basis="原文签署日期，仅为模拟技术验收。")
        return self.confirm(item),fact

    def test_suggestions_never_confirm_even_if_fact_confirmed(self):
        self.review_fact(self.source_fact())
        self.timeline.propose(self.matter)
        i=self.timeline.items(self.matter)["items"][0]
        self.assertEqual(i["status"],"pending");self.assertFalse(i["eligible"])
        self.assertEqual(i["current"]["date_role"],"unresolved")
        self.assertFalse(self.timeline.preview(self.matter)["included"])

    def test_repeat_proposal_keeps_edits_and_exclusions(self):
        self.source_fact();self.timeline.propose(self.matter)
        i=self.edit(self.timeline.items(self.matter)["items"][0],title="人工修改")
        self.state(i,"excluded")
        result=self.timeline.propose(self.matter)
        self.assertEqual(result,{"added":0,"skipped":1})
        i=self.timeline.items(self.matter)["items"][0]
        self.assertEqual(i["current"]["title"],"人工修改");self.assertEqual(i["status"],"excluded")

    def test_yearless_and_relative_dates_remain_undated(self):
        for literal in ("10月18日","收到通知后15日"):
            self.source_fact(literal,None)
        self.timeline.propose(self.matter)
        items=self.timeline.items(self.matter)["items"]
        self.assertEqual(len(items),2)
        self.assertTrue(all(i["current"]["date_value"] is None for i in items))
        self.assertEqual({i["current"]["date_kind"] for i in items},{"relative","unknown"})

    def test_open_question_proposes_task_without_document_date_as_deadline(self):
        self.source_fact("需核实：是否收到通知？",None,"question");self.timeline.propose(self.matter)
        i=self.timeline.items(self.matter)["items"][0]
        self.assertEqual(i["current"]["kind"],"task");self.assertIsNone(i["current"]["date_value"])

    def test_manual_create_cannot_set_status_or_confirmation(self):
        for extra in ({"status":"confirmed"},{"confirmed_at":"2026-11-29"},{"eligible":True}):
            with self.assertRaises(ValueError): self.manual(**extra)

    def test_confirm_requires_review_note_role_and_basis(self):
        i=self.manual()
        with self.assertRaises(ValueError): self.timeline.action(self.matter,i["id"],"confirm",{"version":1})
        for changes in ({"date_role":"unresolved"},{"date_basis":""}):
            with self.assertRaises(ValueError): self.confirm(self.manual(**changes))

    def test_linked_confirmation_requires_eligible_source_fact(self):
        f=self.source_fact();i=self.manual(source_fact_id=f["id"])
        with self.assertRaises(ValueError): self.confirm(i)
        self.review_fact(f)
        self.assertTrue(self.confirm(i)["eligible"])

    def test_confirmed_undated_task_is_not_exportable(self):
        i=self.confirm(self.manual(date_kind="unknown",date_value=None))
        self.assertEqual(i["status"],"confirmed");self.assertFalse(i["eligible"])
        self.assertFalse(self.timeline.preview(self.matter)["included"])

    def test_edit_confirmed_item_revokes_confirmation_and_keeps_history(self):
        i=self.confirm(self.manual());self.assertTrue(i["eligible"])
        i=self.edit(i,date_value="2026-12-04")
        self.assertEqual(i["status"],"pending");self.assertIsNone(i["confirmed_at"])
        self.assertFalse(i["eligible"])
        history=self.timeline.history(self.matter,i["id"])
        self.assertEqual(history[0]["before"]["current"]["date_value"],"2026-12-03")
        self.assertEqual(i["original"]["date_value"],"2026-12-03")

    def test_completion_exclusion_and_restore_require_new_confirmation(self):
        i=self.state(self.confirm(self.manual()),"completed")
        self.assertFalse(i["eligible"])
        with self.assertRaises(ValueError):self.confirm(i)
        i=self.state(i,"pending");self.assertFalse(i["eligible"])
        i=self.state(self.confirm(i),"excluded");self.assertFalse(i["eligible"])
        with self.assertRaises(ValueError):self.confirm(i)

    def test_only_confirmed_tasks_can_be_completed(self):
        for i in (self.manual(),self.confirm(self.manual(kind="event"))):
            with self.assertRaises(ValueError):self.state(i,"completed")

    def test_source_content_change_immediately_revokes_confirmation(self):
        i,f=self.linked_confirmed()
        self.review_fact(f,value="人工修正的日期说明")
        i=self.timeline.items(self.matter)["items"][0]
        self.assertEqual(i["status"],"uncertain");self.assertFalse(i["source_valid"])
        self.assertFalse(self.timeline.preview(self.matter)["included"])
        self.assertEqual(self.timeline.history(self.matter,i["id"])[0]["action"],"source_changed")

    def test_unconfirming_source_fact_revokes_calendar_confirmation(self):
        i,f=self.linked_confirmed();self.review_fact(f,status="pending")
        i=self.timeline.items(self.matter)["items"][0]
        self.assertTrue(i["source_valid"]);self.assertFalse(i["fact_eligible"])
        self.assertEqual(i["status"],"uncertain")

    def test_source_reparse_changes_prevent_export_even_without_hook(self):
        i,f=self.linked_confirmed();preview=self.timeline.preview(self.matter)
        with self.store.db() as db:db.execute("UPDATE units SET text=text || 'changed' WHERE id=?",(i["evidence"][0]["unit_id"],))
        with self.assertRaises(ConflictError):self.export([i["id"]],preview)
        self.assertFalse(self.timeline.preview(self.matter)["included"])

    def test_identical_reparse_preserves_calendar_confirmation(self):
        i,f=self.linked_confirmed();self.store.reparse(self.matter,f["document_id"],False)
        self.assertTrue(self.timeline.items(self.matter)["items"][0]["eligible"])

    def test_parsing_document_temporarily_blocks_export(self):
        i,f=self.linked_confirmed()
        with self.store.db() as db:db.execute("UPDATE documents SET status='parsing' WHERE id=?",(f["document_id"],))
        self.assertFalse(self.timeline.preview(self.matter)["included"])

    def test_refresh_source_rebuilds_proposal_and_requires_reconfirmation(self):
        i,f=self.linked_confirmed();self.review_fact(f,normalized_value="2026-10-02",value="2026年10月2日")
        i=self.timeline.items(self.matter)["items"][0]
        i=self.timeline.action(self.matter,i["id"],"refresh",{"version":i["version"]})
        self.assertEqual(i["current"]["date_value"],"2026-10-02")
        self.assertEqual(i["status"],"pending");self.assertTrue(i["source_valid"])
        self.assertEqual(i["original"]["date_value"],"2026-10-01")

    def test_stale_versions_cannot_overwrite_edit_or_confirm(self):
        i=self.manual();self.edit(i,title="新版本")
        with self.assertRaises(ConflictError):self.edit(i,title="旧版本")
        with self.assertRaises(ConflictError):self.confirm(i)

    def test_calendar_day_arithmetic_leap_year_year_boundary_and_negative(self):
        for base,offset,expected in (("2028-02-28",1,"2028-02-29"),("2026-12-31",1,"2027-01-01"),("2026-12-03",-2,"2026-12-01"),("2026-12-03",0,"2026-12-03")):
            i=self.manual(date_kind="calculated",date_value=None,base_date=base,offset_days=offset)
            self.assertEqual(i["current"]["date_value"],expected)

    def test_missing_calculation_basis_never_invents_date(self):
        i=self.confirm(self.manual(date_kind="calculated",date_value=None,base_date=None,offset_days=7))
        self.assertIsNone(i["current"]["date_value"]);self.assertFalse(i["eligible"])

    def test_reject_bad_dates_mismatched_calculations_and_business_day_fields(self):
        for changes in ({"date_value":"2026-02-30"},{"date_value":"12/03/26"},{"date_value":"9999-12-31"},
            {"date_kind":"relative","date_value":"2026-12-03"},{"date_kind":"calculated","date_value":"2026-12-03","base_date":"2026-12-01","offset_days":7},
            {"date_kind":"calculated","date_value":None,"base_date":"2026-12-01","offset_days":True},
            {"date_kind":"calculated","date_value":None,"base_date":"9998-12-31","offset_days":3660},
            {"workdays":7}):
            with self.assertRaises(ValueError):self.manual(**changes)

    def test_calendar_export_only_includes_confirmed_dated_records(self):
        yes=self.confirm(self.manual());pending=self.manual();undated=self.confirm(self.manual(date_kind="unknown",date_value=None))
        done=self.state(self.confirm(self.manual()),"completed")
        excluded=self.state(self.confirm(self.manual()),"excluded")
        uncertain=self.state(self.confirm(self.manual()),"uncertain")
        p=self.timeline.preview(self.matter)
        self.assertEqual([i["id"] for i in p["included"]],[yes["id"]])
        for i in (pending,undated,done,excluded,uncertain):
            with self.assertRaises(ValueError):self.export([i["id"]],p)
        content=self.export().decode()
        self.assertEqual(content.count("BEGIN:VEVENT"),1)
        self.assertIn(yes["id"]+"@matterloom.local",content)

    def test_changed_preview_and_duplicate_ids_are_rejected(self):
        i=self.confirm(self.manual());p=self.timeline.preview(self.matter)
        with self.assertRaises(ValueError):self.export([i["id"],i["id"]],p)
        i=self.edit(i,date_value="2026-12-05")
        with self.assertRaises(ConflictError):self.export([i["id"]],p)

    def test_cross_matter_read_write_source_and_export_are_blocked(self):
        i=self.confirm(self.manual());other=self.store.create_matter("另一事项");f=self.source_fact()
        for fn in (lambda:self.timeline.history(other,i["id"]),lambda:self.timeline.action(other,i["id"],"confirm",{"version":i["version"],"note":"测试"})):
            with self.assertRaises(LookupError):fn()
        with self.assertRaises(ValueError):self.timeline.add(other,{**i["current"],"source_fact_id":f["id"]})
        p=self.timeline.preview(other)
        with self.assertRaises(ValueError):self.timeline.export(other,{"token":p["token"],"ids":[i["id"]]})

    def test_ics_all_day_date_end_uid_sequence_and_utf8_folding(self):
        i=self.confirm(self.manual(title="核对中文材料"*20));content=self.export().decode()
        unfolded=content.replace("\r\n ","")
        self.assertIn("DTSTART;VALUE=DATE:20261203\r\n",content)
        self.assertIn("DTEND;VALUE=DATE:20261204\r\n",content)
        self.assertNotIn("TZID",content);self.assertNotIn("VALARM",content)
        self.assertTrue(all(len(line.encode())<=75 for line in content.split("\r\n")))
        self.assertIn(i["current"]["title"],unfolded)
        self.assertTrue(content.endswith("END:VCALENDAR\r\n"))
        second=self.export().decode();self.assertIn(f"UID:{i['id']}@matterloom.local",second)
        self.assertIn(f"SEQUENCE:{i['version']}",second)

    def test_ics_text_escaping_prevents_property_injection(self):
        self.confirm(self.manual(title="跟进,会议;记录\\说明\nBEGIN:VEVENT",description="甲\r\nATTENDEE:bad@example.org\n乙"))
        content=self.export().decode().replace("\r\n ","")
        self.assertEqual(content.count("\r\nBEGIN:VEVENT\r\n"),1)
        self.assertNotIn("\r\nATTENDEE:",content)
        self.assertIn("跟进\\,会议\\;记录\\\\说明\\nBEGIN:VEVENT",content)

    def test_export_is_audited_and_saved_data_survives_restart(self):
        i=self.confirm(self.manual());self.export()
        reopened=Timeline(Store(self.temp.name))
        self.assertTrue(reopened.items(self.matter)["items"][0]["eligible"])
        with self.store.db() as db:
            r=db.execute("SELECT * FROM calendar_exports").fetchone()
            self.assertEqual(json.loads(r["snapshot"])[0]["id"],i["id"])
            self.assertEqual(len(r["calendar_hash"]),64)

    def test_upgrade_adds_tables_preserving_older_documents(self):
        self.source_fact()
        with self.store.db() as db:
            for table in ("calendar_exports","timeline_history","timeline_items"):db.execute("DROP TABLE "+table)
        reopened=Store(self.temp.name)
        self.assertEqual(len(reopened.documents(self.matter)),1)
        self.assertFalse(Timeline(reopened).items(self.matter)["items"])


class TimelineHTTPTests(unittest.TestCase):
    setUp=core.HTTPContractTests.setUp
    request=core.HTTPContractTests.request

    def test_create_edit_confirm_preview_and_ics_download_routes(self):
        base=f"/api/matters/{self.matter}/timeline"
        body={"kind":"task","title":"核对","date_kind":"manual","date_value":"2026-12-01","date_role":"followup","date_basis":"人工安排"}
        status,raw=self.request("POST",base,json.dumps(body).encode());self.assertEqual(status,201)
        i=json.loads(raw)["item"]
        status,raw=self.request("POST",base+f"/{i['id']}/confirm",json.dumps({"version":1,"note":"已核对"}).encode());self.assertEqual(status,200)
        status,raw=self.request("GET",base+"/export-preview");p=json.loads(raw);self.assertEqual(len(p["included"]),1)
        status,raw=self.request("POST",base+"/export",json.dumps({"token":p["token"],"ids":[i["id"]]}).encode())
        self.assertEqual(status,200);self.assertTrue(raw.startswith(b"BEGIN:VCALENDAR\r\n"))
        self.assertEqual(self.request("GET",base+f"/{i['id']}/history")[0],200)
        self.assertEqual(self.request("GET","/timeline.js")[0],200)

    def test_get_never_generates_or_confirms_and_empty_export_rejected(self):
        base=f"/api/matters/{self.matter}/timeline"
        self.assertEqual(self.request("GET",base+"/propose")[0],404)
        status,raw=self.request("GET",base+"/export-preview");p=json.loads(raw)
        self.assertEqual(self.request("POST",base+"/export",json.dumps({"token":p["token"],"ids":[]}).encode())[0],400)
        self.assertEqual(self.request("GET",base)[0],200)


if __name__=="__main__": unittest.main()
