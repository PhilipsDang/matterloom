"""Reviewed matter events/tasks and confirmation-gated iCalendar snapshots."""
from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from pydantic import Field, model_validator

from . import extraction as ex, review
from .store import now

ROLE_NAMES = {"occurred":"已发生", "planned":"计划 / 提议", "deadline":"文件约定期限",
              "document_date":"文件日期", "followup":"跟进安排", "unresolved":"性质待核实"}
DATE_NAMES = {"explicit":"原文明确日期", "relative":"相对期限待核算", "calculated":"自然日计算",
              "manual":"人工指定", "unknown":"日期待补充"}


def iso_date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("日期需为 YYYY-MM-DD。")
    result = date.fromisoformat(value)
    if not 1000 <= result.year <= 9998:
        raise ValueError("日期年份需在 1000–9998 之间。")
    return result


class ItemData(ex.StrictModel):
    kind: Literal["event", "task"]
    title: str = Field(min_length=1, max_length=140)
    description: str = Field(default="", max_length=2000)
    owner: str = Field(default="", max_length=100)
    date_value: str | None = None
    date_text: str = Field(default="", max_length=300)
    date_kind: Literal["explicit", "relative", "calculated", "manual", "unknown"] = "unknown"
    date_role: Literal["occurred", "planned", "deadline", "document_date", "followup", "unresolved"] = "unresolved"
    date_basis: str = Field(default="", max_length=1600)
    base_date: str | None = None
    offset_days: int | None = Field(default=None, ge=-3660, le=3660)

    @model_validator(mode="after")
    def dates(self):
        if self.date_value is not None: iso_date(self.date_value)
        if self.base_date is not None: iso_date(self.base_date)
        if self.date_kind in {"unknown", "relative"} and self.date_value is not None:
            raise ValueError("未确定日期或相对期限不能直接填写导出日期，请核对后选择人工指定或自然日计算。")
        if self.date_kind == "calculated":
            if self.base_date is not None and self.offset_days is not None:
                try:
                    computed = (iso_date(self.base_date) + timedelta(days=self.offset_days)).isoformat()
                except OverflowError:
                    raise ValueError("计算结果超出支持的日期范围。") from None
                iso_date(computed)
                if self.date_value is not None and self.date_value != computed:
                    raise ValueError("日期与起算日及自然日偏移不一致。")
                self.date_value = computed
            elif self.date_value is not None:
                raise ValueError("缺少起算日期或天数，不能填写计算结果。")
        elif self.base_date is not None or self.offset_days is not None:
            raise ValueError("只有自然日计算模式使用起算日和偏移天数。")
        return self


class NewItem(ItemData):
    source_fact_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")


class EditItem(ItemData):
    version: int = Field(ge=1)


class Action(ex.StrictModel):
    version: int = Field(ge=1)
    note: str = Field(default="", max_length=1600)


class StateAction(Action):
    status: Literal["uncertain", "excluded", "completed", "pending"]


class ExportRequest(ex.StrictModel):
    token: str = Field(pattern=r"^[a-f0-9]{64}$")
    ids: list[str] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def unique_ids(self):
        if len(set(self.ids)) != len(self.ids) or any(not re.fullmatch(r"[a-f0-9]{32}", i) for i in self.ids):
            raise ValueError("请勿提交重复或无效的日程标识。")
        return self


def init_schema(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS timeline_items (
            id TEXT PRIMARY KEY, matter_id TEXT NOT NULL REFERENCES matters(id),
            origin_key TEXT NOT NULL, fact_id TEXT, fact_hash TEXT,
            original TEXT NOT NULL, current TEXT NOT NULL, evidence TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','confirmed','uncertain','excluded','completed')),
            review_note TEXT NOT NULL DEFAULT '', confirmed_at TEXT,
            version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            UNIQUE(matter_id,origin_key));
        CREATE INDEX IF NOT EXISTS timeline_matter ON timeline_items(matter_id);
        CREATE TABLE IF NOT EXISTS timeline_history (
            id INTEGER PRIMARY KEY, item_id TEXT NOT NULL REFERENCES timeline_items(id),
            action TEXT NOT NULL, before_json TEXT, after_json TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS calendar_exports (
            id TEXT PRIMARY KEY, matter_id TEXT NOT NULL REFERENCES matters(id),
            created_at TEXT NOT NULL, snapshot TEXT NOT NULL, calendar_hash TEXT NOT NULL);
    """)


def fact_hash(fact):
    return ex.digest({"current":fact["current"], "evidence":fact["evidence"]})


def context(db, matter_id):
    sources = review.source_rows(db, matter_id)
    facts = {r["id"]:review.decode(r,sources) for r in db.execute("SELECT * FROM facts WHERE matter_id=?",(matter_id,))}
    return sources, facts


def decode(row, sources, facts):
    item = dict(row)
    for key in ("original", "current", "evidence"): item[key] = json.loads(item[key])
    fact = facts.get(item["fact_id"]) if item["fact_id"] else None
    item["source_valid"] = not item["fact_id"] or bool(fact and fact_hash(fact) == item["fact_hash"] and review.source_valid(item["evidence"], sources))
    item["fact_eligible"] = not item["fact_id"] or bool(fact and fact["eligible"])
    item["fact_status"] = fact["status"] if fact else None
    reasons = []
    if item["status"] != "confirmed": reasons.append("事项尚未确认、已完成或已排除")
    if not item["confirmed_at"]: reasons.append("尚无有效的安排确认记录")
    if not item["source_valid"]: reasons.append("来源信息或原文已变化，请更新来源后重新审核")
    if not item["fact_eligible"]: reasons.append("来源信息尚未在事实审核中确认，或引用不可用")
    if not item["current"]["date_value"]: reasons.append("没有确定的日历日期")
    if item["current"]["date_role"] == "unresolved": reasons.append("日期性质尚未核实")
    if not item["current"]["date_basis"]: reasons.append("缺少日期依据说明")
    item["export_reasons"] = reasons
    item["eligible"] = not reasons
    return item


def audit(db, action, before, after):
    db.execute("INSERT INTO timeline_history(item_id,action,before_json,after_json,created_at) VALUES (?,?,?,?,?)",
        (after["id"],action,review.encode(before) if before else None,review.encode(after),now()))


def invalidate(db, matter_id):
    sources, facts = context(db, matter_id)
    for row in db.execute("SELECT * FROM timeline_items WHERE matter_id=? AND status='confirmed'",(matter_id,)).fetchall():
        before = decode(row,sources,facts)
        if not before["source_valid"] or not before["fact_eligible"]:
            db.execute("UPDATE timeline_items SET status='uncertain',confirmed_at=NULL,version=version+1,updated_at=? WHERE id=?",(now(),row["id"]))
            after = decode(db.execute("SELECT * FROM timeline_items WHERE id=?",(row["id"],)).fetchone(),sources,facts)
            audit(db,"source_changed",before,after)


def proposal(fact):
    current = fact["current"]
    if current["kind"] == "date":
        literal = current["value"]
        value = current["normalized_value"]
        # A complete original literal can supply a candidate date, never its legal/event meaning.
        kind = "explicit" if value else "relative" if re.search(r"后|之日起|工作日", literal) else "unknown"
        data = {"kind":"event", "title":fact["evidence"][0]["quote"].replace("\n", " ")[:100] + " · " + literal[:35],
            "description":current["uncertainty"], "date_value":value, "date_text":literal[:300],
            "date_kind":kind, "date_role":"unresolved", "date_basis":"待核对日期对应的事件、归属与性质。"}
    elif current["kind"] == "question":
        data = {"kind":"task", "title":current["value"][:140], "description":current["value"],
            "date_kind":"unknown", "date_role":"followup", "date_basis":"尚未安排跟进日期；不能把文书日期直接当作待办截止日。"}
    else:
        raise ValueError("此来源不再属于日期或待确认问题，请手动补充或排除旧建议。")
    return ex.validate(ItemData,data).model_dump()


def calendar_text(value):
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value)
    return value.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


def fold(line):
    # RFC 5545 counts UTF-8 octets, not Unicode code points. Never split a character.
    parts, current, size = [], "", 0
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 75:
            parts.append(current); current, size = " ", 1
        current += char; size += width
    parts.append(current)
    return "\r\n".join(parts)


def calendar_bytes(matter, items):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//MatterLoom//Reviewed Calendar 0.4//ZH", "CALSCALE:GREGORIAN"]
    for item in items:
        d = item["current"]; start = iso_date(d["date_value"])
        tag = "待办" if d["kind"] == "task" else ROLE_NAMES[d["date_role"]]
        detail = [d["description"], "日期性质："+ROLE_NAMES[d["date_role"]], "日期来源："+DATE_NAMES[d["date_kind"]],
                  "日期依据："+d["date_basis"], "负责人："+(d["owner"] or "未指定"), "审核备注："+item["review_note"]]
        if d["date_kind"] == "calculated": detail.append(f"自然日计算：{d['base_date']} + ({d['offset_days']}) 天；起算日为偏移 0，不处理工作日或法定期限。")
        detail += ["来源："+e["document_name"]+" · "+e["locator"] for e in item["evidence"]]
        if not item["fact_id"]: detail.append("人工录入的安排；没有关联文件事实。")
        detail.append("本文件为已确认安排的静态快照，后续修改不会自动同步。")
        lines += ["BEGIN:VEVENT", f"UID:{item['id']}@matterloom.local", "DTSTAMP:"+stamp,
            f"SEQUENCE:{item['version']}", "DTSTART;VALUE=DATE:"+start.strftime("%Y%m%d"),
            "DTEND;VALUE=DATE:"+(start+timedelta(days=1)).strftime("%Y%m%d"),
            "SUMMARY:"+calendar_text(matter["name"]+" · ["+tag+"] "+d["title"]),
            "DESCRIPTION:"+calendar_text("\n".join(filter(None, detail))),
            "STATUS:CONFIRMED", "TRANSP:TRANSPARENT", "CLASS:PRIVATE", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return ("\r\n".join(fold(line) for line in lines)+"\r\n").encode("utf-8")


class Timeline:
    def __init__(self, store): self.store = store

    @staticmethod
    def row(db, matter_id, item_id):
        row = db.execute("SELECT * FROM timeline_items WHERE id=? AND matter_id=?",(item_id,matter_id)).fetchone()
        if not row: raise LookupError("当前事项中没有这条时间线或待办。")
        return row

    @staticmethod
    def check_version(item, version):
        if item["version"] != version: raise review.ConflictError("这条安排已更新，请刷新后重新操作。")

    def items(self, matter_id):
        self.store.matter(matter_id)
        with self.store.db() as db:
            db.execute("BEGIN")
            sources, facts = context(db,matter_id)
            items = [decode(r,sources,facts) for r in db.execute("SELECT * FROM timeline_items WHERE matter_id=? ORDER BY created_at,id",(matter_id,))]
            items.sort(key=lambda x:(x["current"]["date_value"] or "9999", x["created_at"],x["id"]))
            return {"items":items, "source_candidates":sum(f["current"]["kind"] in {"date","question"} and f["status"] != "excluded" for f in facts.values())}

    def insert(self, db, matter_id, data, fact=None, origin=None):
        item_id = uuid.uuid4().hex
        db.execute("""INSERT INTO timeline_items(id,matter_id,origin_key,fact_id,fact_hash,original,current,evidence,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",(item_id,matter_id,origin or "manual:"+item_id, fact["id"] if fact else None,
            fact_hash(fact) if fact else None, review.encode(data),review.encode(data),review.encode(fact["evidence"] if fact else []),now(),now()))
        sources,facts = context(db,matter_id)
        item=decode(self.row(db,matter_id,item_id),sources,facts)
        audit(db,"proposed" if origin else "manual_add",None,item)
        return item

    def propose(self, matter_id):
        self.store.matter(matter_id)
        with self.store.db() as db:
            db.execute("BEGIN IMMEDIATE")
            _,facts=context(db,matter_id); added=skipped=0
            for fact in facts.values():
                if fact["status"] == "excluded" or not fact["source_valid"] or fact["current"]["kind"] not in {"date","question"}: continue
                origin="fact:"+fact["id"]
                if db.execute("SELECT 1 FROM timeline_items WHERE matter_id=? AND origin_key=?",(matter_id,origin)).fetchone():
                    skipped += 1; continue
                self.insert(db,matter_id,proposal(fact),fact,origin); added += 1
        return {"added":added,"skipped":skipped}

    def add(self, matter_id, data):
        request=ex.validate(NewItem,data); self.store.matter(matter_id)
        with self.store.db() as db:
            db.execute("BEGIN IMMEDIATE")
            _,facts=context(db,matter_id)
            fact=facts.get(request.source_fact_id) if request.source_fact_id else None
            if request.source_fact_id and not fact: raise ValueError("所选来源必须属于当前事项。")
            return self.insert(db,matter_id,request.model_dump(exclude={"source_fact_id"}),fact)

    def edit(self, matter_id, item_id, data):
        request=ex.validate(EditItem,data)
        with self.store.db() as db:
            db.execute("BEGIN IMMEDIATE")
            sources,facts=context(db,matter_id); before=decode(self.row(db,matter_id,item_id),sources,facts)
            self.check_version(before,request.version)
            db.execute("UPDATE timeline_items SET current=?,status='pending',confirmed_at=NULL,version=version+1,updated_at=? WHERE id=?",
                (review.encode(request.model_dump(exclude={"version"})),now(),item_id))
            after=decode(self.row(db,matter_id,item_id),sources,facts); audit(db,"edit",before,after)
            return after

    def action(self, matter_id, item_id, action, data):
        request=ex.validate(StateAction if action == "state" else Action,data)
        with self.store.db() as db:
            db.execute("BEGIN IMMEDIATE")
            sources,facts=context(db,matter_id); before=decode(self.row(db,matter_id,item_id),sources,facts)
            self.check_version(before,request.version)
            status=before["status"]; confirmed_at=None
            if action == "confirm":
                d=before["current"]
                if status in {"excluded","completed"}: raise ValueError("请先恢复为待审核，再确认。")
                if not before["source_valid"] or not before["fact_eligible"]:
                    raise ValueError("请先确认来源事实；如果来源内容已变化，还需更新此条来源后重新审核。")
                if d["date_role"] == "unresolved" or not d["date_basis"] or not request.note:
                    raise ValueError("确认前须明确日期性质、填写依据和审核备注。无日期待办可确认，但不会导出。")
                status="confirmed"; confirmed_at=now()
            elif action == "state":
                status=request.status
                if status == "completed" and (before["current"]["kind"] != "task" or before["status"] != "confirmed" or not before["source_valid"] or not before["fact_eligible"]):
                    raise ValueError("只有已确认且来源仍有效的待办可以标记完成。")
                if status == "uncertain" and not request.note: raise ValueError("请填写不确定原因。")
            elif action == "refresh":
                fact=facts.get(before["fact_id"])
                if not fact or not fact["source_valid"]: raise ValueError("来源不可用。请重新解析、提取并审核新记录，或补充一条新安排。")
                current=proposal(fact) if before["origin_key"].startswith("fact:") else before["current"]
                db.execute("UPDATE timeline_items SET current=?,evidence=?,fact_hash=? WHERE id=?",(review.encode(current),review.encode(fact["evidence"]),fact_hash(fact),item_id))
                status="pending"
            else: raise LookupError("操作不存在。")
            db.execute("UPDATE timeline_items SET status=?,review_note=?,confirmed_at=?,version=version+1,updated_at=? WHERE id=?",
                (status,request.note,confirmed_at,now(),item_id))
            after=decode(self.row(db,matter_id,item_id),sources,facts);audit(db,action,before,after)
            return after

    def history(self,matter_id,item_id):
        with self.store.db() as db:
            self.row(db,matter_id,item_id)
            return [{"action":r["action"],"created_at":r["created_at"],"before":json.loads(r["before_json"] or "null"),"after":json.loads(r["after_json"])}
                for r in db.execute("SELECT * FROM timeline_history WHERE item_id=? ORDER BY id DESC",(item_id,))]

    def preview_in(self,db,matter_id):
        matter=db.execute("SELECT * FROM matters WHERE id=?",(matter_id,)).fetchone()
        if not matter: raise LookupError("事项不存在。")
        sources,facts=context(db,matter_id)
        items=[decode(r,sources,facts) for r in db.execute("SELECT * FROM timeline_items WHERE matter_id=? ORDER BY id",(matter_id,))]
        token=ex.digest({"matter_name":matter["name"],"items":items})
        return {"token":token,"included":[i for i in items if i["eligible"]],"excluded":[i for i in items if not i["eligible"]]},dict(matter)

    def preview(self,matter_id):
        with self.store.db() as db:
            db.execute("BEGIN")
            return self.preview_in(db,matter_id)[0]

    def export(self,matter_id,data):
        request=ex.validate(ExportRequest,data)
        with self.store.db() as db:
            db.execute("BEGIN IMMEDIATE")
            preview,matter=self.preview_in(db,matter_id)
            if request.token != preview["token"]: raise review.ConflictError("预览之后安排或来源发生变化，请关闭并重新打开导出预览。")
            allowed={i["id"]:i for i in preview["included"]}
            if any(i not in allowed for i in request.ids): raise ValueError("选择中包含未确认、无日期、已完成、来源失效或其他事项的记录，不能导出。")
            selected=sorted((allowed[i] for i in request.ids),key=lambda x:(x["current"]["date_value"],x["id"]))
            content=calendar_bytes(matter,selected)
            import hashlib
            db.execute("INSERT INTO calendar_exports VALUES (?,?,?,?,?)",(uuid.uuid4().hex,matter_id,now(),review.encode(selected),hashlib.sha256(content).hexdigest()))
            return content
