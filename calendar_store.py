"""Calendar records and conversation turns share one local SQLite database."""
import json
import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

FIELDS = ("title", "kind", "due", "start", "end", "planned_start", "planned_end",
          "location", "link", "notes")
TIMES = ("due", "start", "end", "planned_start", "planned_end")
ACTIVE_ITEMS = "SELECT " + ",".join(("id", *FIELDS, "source", "version")) + " FROM items WHERE deleted=0"
SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
 id INTEGER PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL,
 due TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
 planned_start TEXT NOT NULL, planned_end TEXT NOT NULL, location TEXT NOT NULL,
 link TEXT NOT NULL, notes TEXT NOT NULL, source TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
 deleted INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS turns (
 seq INTEGER PRIMARY KEY, session TEXT NOT NULL, request_id TEXT NOT NULL,
 messages TEXT NOT NULL, trace TEXT NOT NULL, UNIQUE(session, request_id)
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
        draft_columns = {row["name"] for row in db.execute("PRAGMA table_info(drafts)")}
        if "replaces_id" not in draft_columns:
            db.execute("ALTER TABLE drafts ADD COLUMN replaces_id INTEGER")
        if "superseded" not in draft_columns:
            db.execute("ALTER TABLE drafts ADD COLUMN superseded INTEGER NOT NULL DEFAULT 0")
        db.execute("INSERT OR IGNORE INTO calendar_settings VALUES (1, ?)", (uuid4().hex,))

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

def all_items(db):
    return [dict(row) for row in db.execute(ACTIVE_ITEMS + " ORDER BY id DESC")]

def current_item(db, item_id, version):
    item = db.execute(ACTIVE_ITEMS + " AND id=?", (item_id,)).fetchone()
    if item is None:
        raise ValueError("事项不存在")
    if type(version) is not int or version != item["version"]:
        raise ValueError("事项已变更，请刷新后重试")
    return item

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
    if not isinstance(patch, dict) or not patch or patch.keys() - set(FIELDS):
        raise ValueError("事项字段为空或包含未知字段")
    old = current_item(db, item_id, version) if item_id is not None else None
    item = {k: old[k] if old else "" for k in FIELDS}
    item.update(patch)
    validate(item)
    return item

def matching_item(db, item, excluded_id=None):
    return db.execute(ACTIVE_ITEMS + """ AND title=? COLLATE NOCASE AND kind=? AND due=?
        AND start=? AND planned_start=? AND id != ?""",
        (item["title"],item["kind"],item["due"],item["start"],item["planned_start"],excluded_id or 0)).fetchone()

def save_item(db, patch, *, source="", item_id=None, version=None):
    item = prepare_item(db, patch, item_id, version)
    duplicate = matching_item(db, item, item_id)
    if duplicate and item_id is not None:
        raise ValueError(f"已存在同名同时间的事项 #{duplicate['id']}")
    if duplicate:
        item_id, action = duplicate["id"], "existing"
    elif item_id is not None:
        db.execute("UPDATE items SET " + ",".join(k+"=?" for k in FIELDS) +
                   ",version=version+1 WHERE id=?", (*[item[k] for k in FIELDS],item_id))
        action = "updated"
    else:
        columns = (*FIELDS,"source")
        item_id = db.execute("INSERT INTO items ("+",".join(columns)+") VALUES ("+
                             ",".join("?" for _ in columns)+")", (*[item[k] for k in FIELDS],source)).lastrowid
        action = "created"
    saved = dict(db.execute(ACTIVE_ITEMS + " AND id=?", (item_id,)).fetchone())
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
