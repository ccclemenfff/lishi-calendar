"""Calendar records and conversation turns share one local SQLite database."""
import json
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from session_history import recover_sessions

FIELDS = ("title", "kind", "due", "start", "end", "planned_start", "planned_end",
          "location", "link", "notes")
ITEM_FIELDS = (*FIELDS, "completed", "tag_ids")
TIMES = ("due", "start", "end", "planned_start", "planned_end")
ACTIVE_ITEMS = "SELECT " + ",".join(("id", *ITEM_FIELDS, "source", "version")) + " FROM items WHERE deleted=0"
DEFAULT_TAGS = ((1, "课程", "#446d99"), (2, "科研", "#49724e"), (3, "讲座", "#785890"),
                (4, "校园", "#936020"), (5, "个人", "#a45158"))
SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
 id INTEGER PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL,
 due TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
 planned_start TEXT NOT NULL, planned_end TEXT NOT NULL, location TEXT NOT NULL,
 link TEXT NOT NULL, notes TEXT NOT NULL, source TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
 deleted INTEGER NOT NULL DEFAULT 0, completed INTEGER NOT NULL DEFAULT 0, tag_ids TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS tags (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE, color TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS turns (
 seq INTEGER PRIMARY KEY, session TEXT NOT NULL, request_id TEXT NOT NULL,
 messages TEXT NOT NULL, trace TEXT NOT NULL, UNIQUE(session, request_id)
);
CREATE TABLE IF NOT EXISTS sessions (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS calendar_settings (
 id INTEGER PRIMARY KEY CHECK (id = 1), export_uid TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS drafts (
 id INTEGER PRIMARY KEY, session TEXT NOT NULL, request_id TEXT NOT NULL,
 item TEXT NOT NULL, source TEXT NOT NULL, source_url TEXT NOT NULL,
 target_id INTEGER, target_version INTEGER, result TEXT, replaces_id INTEGER, superseded INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS drafts_session ON drafts(session, request_id);
"""

def connect(path):
    db = sqlite3.connect(path, timeout=2)
    db.row_factory = sqlite3.Row
    return db

def initialize(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(path)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(items)")}
        if "deleted" not in columns:
            db.execute("ALTER TABLE items ADD COLUMN deleted INTEGER NOT NULL DEFAULT 0")
        if "completed" not in columns:
            db.execute("ALTER TABLE items ADD COLUMN completed INTEGER NOT NULL DEFAULT 0")
        if "tag_ids" not in columns:
            db.execute("ALTER TABLE items ADD COLUMN tag_ids TEXT NOT NULL DEFAULT '[]'")
        draft_columns = {row["name"] for row in db.execute("PRAGMA table_info(drafts)")}
        if "replaces_id" not in draft_columns:
            db.execute("ALTER TABLE drafts ADD COLUMN replaces_id INTEGER")
        if "superseded" not in draft_columns:
            db.execute("ALTER TABLE drafts ADD COLUMN superseded INTEGER NOT NULL DEFAULT 0")
        if "completion_change" not in draft_columns:
            db.execute("ALTER TABLE drafts ADD COLUMN completion_change INTEGER")
        recover_sessions(db)
        db.execute("INSERT OR IGNORE INTO calendar_settings VALUES (1, ?)", (uuid4().hex,))
        db.executemany("INSERT OR IGNORE INTO tags(id,name,name_key,color) VALUES (?,?,?,?)",
                       [(id, name, name.casefold(), color) for id, name, color in DEFAULT_TAGS])

def all_tags(db):
    return [dict(row) for row in db.execute("SELECT id,name,color FROM tags ORDER BY id")]

def save_tag(db, fields, tag_id=None):
    if not isinstance(fields, dict) or not fields or fields.keys() - {"name", "color"}:
        raise ValueError("请提供标签名称或颜色")
    previous = {}
    if tag_id is not None:
        if not 0 < tag_id < 2**63:
            raise ValueError("标签不存在")
        previous = db.execute("SELECT name,color FROM tags WHERE id=?", (tag_id,)).fetchone()
        if previous is None:
            raise ValueError("标签不存在")
    tag = {**dict(previous), **fields}
    name, color = tag.get("name"), tag.get("color")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 32 or any(ord(c) < 32 for c in name.strip()):
        raise ValueError("标签名称请使用 1 至 32 个可见字符")
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValueError("请选择有效的标签颜色")
    name, color = name.strip(), color.lower()
    if db.execute("SELECT 1 FROM tags WHERE name_key=? AND id!=?", (name.casefold(), tag_id or 0)).fetchone():
        raise ValueError("已有同名标签")
    if tag_id is None:
        tag_id = db.execute("INSERT INTO tags(name,name_key,color) VALUES (?,?,?)",
                            (name, name.casefold(), color)).lastrowid
    else:
        db.execute("UPDATE tags SET name=?,name_key=?,color=? WHERE id=?", (name, name.casefold(), color, tag_id))
    return {"id": tag_id, "name": name, "color": color}

def validate(item):
    for key in FIELDS:
        if not isinstance(item[key], str) or len(item[key]) > (4000 if key == "notes" else 500):
            raise ValueError(f"字段 {key} 类型或长度不正确")
        item[key] = item[key].strip()
    if not item["title"] or item["kind"] not in ("task", "event"):
        raise ValueError("请填写标题，并选择任务或活动")
    for key in TIMES:
        value = item[key]
        if value:
            try:
                if len(value) == 10 and date.fromisoformat(value).isoformat() == value:
                    continue
                if len(value) == 16 and datetime.fromisoformat(value).isoformat(timespec="minutes") == value:
                    continue
            except ValueError:
                pass
            raise ValueError(f"{key} 请用 YYYY-MM-DD 或 YYYY-MM-DDTHH:MM")
    if item["kind"] == "event" and (not item["start"] or any(item[k] for k in ("planned_start", "planned_end", "due"))):
        raise ValueError("活动需要开始日期，请把单独的准备任务另行记录")
    if item["kind"] == "task" and (item["start"] or item["end"]):
        raise ValueError("任务请使用截止或计划时段")
    for a, b in (("start", "end"), ("planned_start", "planned_end")):
        if item[b] and (not item[a] or len(item[b]) != len(item[a]) or item[b] < item[a]
                        or (len(item[b]) == 16 and item[b] == item[a])):
            raise ValueError("结束需要对应的开始，时间精度须一致，时段须有效")
    if item["link"] and (urlparse(item["link"]).scheme not in ("http", "https") or not urlparse(item["link"]).netloc):
        raise ValueError("链接需为完整的 http 或 https 网址")

def read_item(row):
    item = dict(row)
    item["completed"] = bool(item["completed"])
    item["tag_ids"] = json.loads(item["tag_ids"])
    return item

def all_items(db):
    return [read_item(row) for row in db.execute(ACTIVE_ITEMS + " ORDER BY id DESC")]

def current_item(db, item_id, version):
    item = db.execute(ACTIVE_ITEMS + " AND id=?", (item_id,)).fetchone()
    if item is None:
        raise ValueError("事项不存在")
    if type(version) is not int or version != item["version"]:
        raise ValueError("事项已变更，请刷新后重试")
    return read_item(item)

def delete_item(db, item_id, version):
    current_item(db, item_id, version)
    # Keep this ID reserved because conversation history refers to it.
    db.execute("UPDATE items SET deleted=1, version=version+1 WHERE id=?", (item_id,))

def in_range(item, since, until):
    for left, right in (("due", "due"), ("start", "end"), ("planned_start", "planned_end")):
        first = item[left][:10]
        end = item[right] or item[left]
        last = end[:10]
        # A timed interval ending at midnight occupies only the preceding day.
        ends_before_range = since and (last < since or (last == since and end.endswith("T00:00") and left != right and item[right]))
        if first and (not until or first <= until) and not ends_before_range:
            return True
    return False

def search(db, query="", since="", until="", offset=0, id=None):
    if (not all(isinstance(x, str) for x in (query, since, until))
            or type(offset) is not int or offset < 0
            or (id is not None and (type(id) is not int or id < 1))):
        raise ValueError("查询参数不正确")
    for day in (since, until):
        if day and date.fromisoformat(day).isoformat() != day:
            raise ValueError("查询日期格式为 YYYY-MM-DD")
    if since and until and since > until:
        raise ValueError("查询的起止日期颠倒")
    keyword = query.strip().casefold()
    found = [i for i in all_items(db) if (id is None or i["id"] == id)
             and keyword in " ".join(i[k] for k in ("title", "location", "notes")).casefold()
             and (not (since or until) or in_range(i, since, until))]
    return {"total": len(found), "items": [{k:v for k,v in i.items() if k != "source"} for i in found[offset:offset+30]]}

def conflicts(db, item):
    start = item["start"] or item["planned_start"]
    end = item["end"] or item["planned_end"]
    if len(start) != 16 or len(end) != 16:
        return []
    result = []
    for other in all_items(db):
        a, b = other["start"] or other["planned_start"], other["end"] or other["planned_end"]
        if len(a) == len(b) == 16 and other["id"] != item["id"] and start < b and a < end:
            result.append({"id": other["id"], "title": other["title"], "start": a, "end": b})
    return result

def prepare_item(db, patch, item_id=None, version=None):
    if not isinstance(patch, dict) or not patch or patch.keys() - set(ITEM_FIELDS):
        raise ValueError("事项字段为空或包含未知字段")
    old = current_item(db, item_id, version) if item_id is not None else None
    item = {k: old[k] for k in ITEM_FIELDS} if old else {**dict.fromkeys(FIELDS, ""), "completed": False, "tag_ids": []}
    item.update(patch)
    validate(item)
    if type(item["completed"]) is not bool:
        raise ValueError("完成状态须为是或否")
    ids = item["tag_ids"]
    if not isinstance(ids, list) or any(type(value) is not int or not 0 < value < 2**63 for value in ids):
        raise ValueError("请使用已有标签的编号")
    if ids and set(ids) - {row["id"] for row in db.execute("SELECT id FROM tags")}:
        raise ValueError("有标签不存在，请从当前标签中选择")
    item["tag_ids"] = list(dict.fromkeys(ids))
    return item

def matching_item(db, item, excluded_id=None):
    row = db.execute(ACTIVE_ITEMS + """ AND title=? COLLATE NOCASE AND kind=? AND due=?
        AND start=? AND planned_start=? AND id != ?""",
        (item["title"],item["kind"],item["due"],item["start"],item["planned_start"],excluded_id or 0)).fetchone()
    return read_item(row) if row else None

def save_item(db, patch, *, source="", item_id=None, version=None):
    item = prepare_item(db, patch, item_id, version)
    values = (*[item[k] for k in FIELDS], item["completed"], json.dumps(item["tag_ids"]))
    duplicate = matching_item(db, item, item_id)
    if duplicate and item_id is not None:
        raise ValueError(f"已存在同名同时间的事项 #{duplicate['id']}")
    if duplicate:
        item_id, action = duplicate["id"], "existing"
    elif item_id is not None:
        db.execute("UPDATE items SET " + ",".join(k+"=?" for k in ITEM_FIELDS) +
                   ",version=version+1 WHERE id=?", (*values,item_id))
        action = "updated"
    else:
        columns = (*ITEM_FIELDS,"source")
        item_id = db.execute("INSERT INTO items ("+",".join(columns)+") VALUES ("+
                             ",".join("?" for _ in columns)+")", (*values,source)).lastrowid
        action = "created"
    saved = read_item(db.execute(ACTIVE_ITEMS + " AND id=?", (item_id,)).fetchone())
    return {"action": action, "item": saved, "conflicts": conflicts(db, saved)}

def history(db, session):
    messages, visible = [], []
    for row in db.execute("SELECT request_id,messages,trace FROM turns WHERE session=? ORDER BY seq", (session,)):
        turn = json.loads(row["messages"])
        messages.extend(turn)
        visible.extend([{"role":"user","content":turn[0]["content"]},
                        {"role":"assistant","content":turn[-1]["content"],"trace":json.loads(row["trace"]),
                         "request_id":row["request_id"]}])
    return messages, visible
