"""Local, versioned fact summaries backed by reviewed matter evidence."""
import io
import json
import re

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

from . import review
from .store import now

SECTIONS = (
    ("涉及主体", ("person", "organization")),
    ("日期与事件", ("date", "event")),
    ("金额记录", ("amount",)),
    ("各方主张", ("claim",)),
    ("待补充事项", ("question",)),
)
MARKER = re.compile(r"〔(\d+)〕")
HELP = "可输入“把金额记录放在最前面”、“删除第2条”或“新增待补充：付款凭证”。"


def init_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS draft_versions(
        matter_id TEXT NOT NULL REFERENCES matters(id), version INTEGER NOT NULL,
        body TEXT NOT NULL, sources TEXT NOT NULL, instruction TEXT NOT NULL,
        created_at TEXT NOT NULL, PRIMARY KEY(matter_id, version))""")


def source_snapshot(fact):
    return {key: fact[key] for key in ("id", "current", "evidence", "version")}


def template(name, sources):
    sections = [name + "｜事实摘要（初稿）"]
    for title, kinds in SECTIONS:
        entries = []
        for index, fact in enumerate(sources, 1):
            current = fact["current"]
            if current["kind"] in kinds:
                prefix = "待补充：" if current["kind"] == "question" else ""
                value = " ".join(current["value"].splitlines())
                entries.append(f"〔{index}〕{prefix}{value}")
        sections.append(title + "\n" + ("\n".join(entries) or "待补充"))
    return "\n\n".join(sections)


def revise(body, command):
    match = re.fullmatch(r"把(.+?)放在最前面[。！]?", command)
    if match and match[1] in dict(SECTIONS):
        blocks = body.split("\n\n")
        for index, block in enumerate(blocks[1:], 1):
            if block.partition("\n")[0] == match[1]:
                blocks.insert(1, blocks.pop(index))
                return "\n\n".join(blocks)
        raise ValueError("正文中找不到该小节，请直接编辑。")
    match = re.fullmatch(r"删除第([1-9]\d{0,3})条[。！]?", command)
    if match:
        blocks = body.split("\n\n")
        marker = f"〔{match[1]}〕"
        for index, block in enumerate(blocks):
            lines = block.splitlines()
            if any(line.startswith(marker) for line in lines):
                kept = [line for line in lines if not line.startswith(marker)]
                if len(kept) == 1 and kept[0] in dict(SECTIONS):
                    kept.append("待补充")
                blocks[index] = "\n".join(kept)
                return "\n\n".join(blocks)
        raise ValueError("没有找到以该编号开头的条目，请核对编号。")
    match = re.fullmatch(r"新增待补充[：:]\s*(.+)", command)
    if match:
        blocks = body.split("\n\n")
        line = "待补充：" + match[1]
        for index, block in enumerate(blocks):
            if block.partition("\n")[0] == "待补充事项":
                blocks[index] = block.removesuffix("\n待补充") + "\n" + line
                break
        else:
            blocks.append("待补充事项\n" + line)
        return "\n\n".join(blocks)
    raise ValueError("暂不支持这条修改指令。" + HELP)


def cited_numbers(body, sources):
    numbers = sorted({int(marker) for marker in MARKER.findall(body)})
    if any(n < 1 or n > len(sources) for n in numbers):
        raise ValueError("正文含有不存在的引用编号。")
    return numbers


def render_word(body, sources):
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "宋体"
    normal.font.size = Pt(11)
    normal.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "宋体")
    for index, line in enumerate(body.splitlines()):
        if index == 0 or line in dict(SECTIONS):
            doc.add_heading(line, level=1 if index == 0 else 2)
        elif line.strip():
            doc.add_paragraph(line)
    numbers = cited_numbers(body, sources)
    if numbers:
        doc.add_heading("引用原文", level=2)
    for n in numbers:
        for e in sources[n-1]["evidence"]:
            doc.add_paragraph(f"〔{n}〕{e['document_name']} · {e['locator']}\n{e['quote']}")
    stream = io.BytesIO()
    doc.save(stream)
    return stream.getvalue()


class Drafts:
    def __init__(self, store):
        self.store = store

    def handle(self, matter_id, action, data=None):
        matter = self.store.matter(matter_id)
        with self.store.db() as db:
            db.execute("BEGIN" if action in {"read", "export"} else "BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM draft_versions WHERE matter_id=? ORDER BY version DESC LIMIT 1", (matter_id,)).fetchone()
            version = row["version"] if row else 0
            body = row["body"] if row else ""
            sources = json.loads(row["sources"]) if row else []
            units = review.source_rows(db, matter_id)
            facts = {r["id"]: review.decode(r, units) for r in db.execute("SELECT * FROM facts WHERE matter_id=?", (matter_id,))}
            stale = [n for n in cited_numbers(body, sources)
                     if (f := facts.get(sources[n-1]["id"])) is None or not f["eligible"] or f["version"] != sources[n-1]["version"]]
            if action == "read":
                history = [dict(r) for r in db.execute("SELECT version,instruction,created_at FROM draft_versions WHERE matter_id=? ORDER BY version DESC LIMIT 30", (matter_id,))]
                return dict(version=version, body=body, sources=sources, stale=stale, history=history)
            if type(data.get("version")) is not int or data["version"] != version:
                raise review.ConflictError("草稿版本已变化，请重新载入后操作。")
            if action == "generate":
                ids = data.get("fact_ids")
                if not isinstance(ids, list) or not 1 <= len(ids) <= 200 or not all(isinstance(i,str) for i in ids) or len(set(ids)) != len(ids):
                    raise ValueError("请选择 1–200 条不同的已确认事实。")
                if any(i not in facts or not facts[i]["eligible"] for i in ids):
                    raise ValueError("所选事实必须属于当前事项、已确认且引用有效。")
                sources = [source_snapshot(facts[i]) for i in ids]
                body = template(matter["name"], sources)
                instruction = "依所选已确认事实生成"
            elif not row:
                raise ValueError("请先生成事实摘要。")
            elif action == "export":
                if stale:
                    raise review.ConflictError("引用事实已变化，请核对并重新生成，或移除相应内容后导出。")
                return render_word(body, sources)
            elif action == "edit":
                body = data.get("body")
                instruction = "直接编辑正文"
            elif action == "revise":
                instruction = data.get("instruction")
                if not isinstance(instruction, str) or not 1 <= len(instruction.strip()) <= 500:
                    raise ValueError("请输入 1–500 字的修改指令。")
                body = revise(body, instruction.strip())
            else:
                raise LookupError("操作不存在。")
            if not isinstance(body, str) or not body.strip() or len(body) > 400000 or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", body):
                raise ValueError("正文为空、过长或含有无法写入 Word 的字符。")
            cited_numbers(body, sources)
            db.execute("INSERT INTO draft_versions VALUES (?,?,?,?,?,?)",
                       (matter_id, version+1, body, review.encode(sources), instruction, now()))
            return {"version": version+1}
