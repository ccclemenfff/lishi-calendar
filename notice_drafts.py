"""Assistant proposals and user-confirmed calendar writes."""
import json

from calendar_store import save_item

MAX_DRAFTS = 12


def save_drafts(db, session, request_id, drafts):
    for draft in drafts:
        if draft.get("replaces_id") is not None:
            changed = db.execute("""UPDATE drafts SET superseded=1 WHERE id=? AND session=?
                                    AND result IS NULL AND superseded=0""", (draft["replaces_id"], session))
            if changed.rowcount != 1:
                raise ValueError("原草稿已确认或已修订，请核对最新会话后重试")
    db.executemany("""INSERT INTO drafts(session, request_id, item, source, source_url, target_id, target_version, replaces_id, completion_change)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                   [(session, request_id, json.dumps(draft["item"], ensure_ascii=False), draft["source"],
                     draft["source_url"], draft["target_id"], draft["target_version"], draft.get("replaces_id"),
                     draft.get("completion_change")) for draft in drafts])


def get_drafts(db, session, request_id=None):
    sql = "SELECT * FROM drafts WHERE session=?"
    params = (session,)
    if request_id is not None:
        sql += " AND request_id=?"
        params += (request_id,)
    result = []
    for row in db.execute(sql + " ORDER BY id", params):
        approved = json.loads(row["result"]) if row["result"] else None
        result.append({"id": row["id"], "request_id": row["request_id"], "item": json.loads(row["item"]),
                       "target_id": row["target_id"], "source_url": row["source_url"],
                       "completion_change": None if row["completion_change"] is None else bool(row["completion_change"]),
                       "superseded": bool(row["superseded"]), "replaces_id": row["replaces_id"],
                       "result": {"action": approved["action"], "item_id": approved["item"]["id"]} if approved else None})
    return result


def approve_drafts(db, session, ids):
    if (not isinstance(ids, list) or not 1 <= len(ids) <= MAX_DRAFTS or
            any(type(value) is not int or not 0 < value < 2**63 for value in ids) or len(set(ids)) != len(ids)):
        raise ValueError("请选择要添加的事项草稿")
    approved = []
    for draft_id in ids:
        row = db.execute("SELECT * FROM drafts WHERE id=? AND session=?", (draft_id, session)).fetchone()
        if row is None:
            raise ValueError("找不到这条草稿，请刷新会话")
        if row["superseded"]:
            raise ValueError("这条草稿已被修订，请选择对话里的新版草稿")
        result = json.loads(row["result"]) if row["result"] else save_item(
            db, json.loads(row["item"]), source=row["source"], item_id=row["target_id"], version=row["target_version"])
        if row["result"] is None:
            db.execute("UPDATE drafts SET result=? WHERE id=?", (json.dumps(result, ensure_ascii=False), draft_id))
        approved.append({"draft_id": draft_id, **result})
    return approved


def recent_approvals(db, session):
    rows = db.execute("SELECT result FROM drafts WHERE session=? AND result IS NOT NULL ORDER BY id DESC LIMIT 12",
                      (session,))
    items = [json.loads(row["result"])["item"] for row in rows]
    return [{"id": item["id"], "title": item["title"]} for item in items]
