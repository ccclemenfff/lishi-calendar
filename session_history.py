"""Titles and lifecycle of conversations in the local, single-user calendar."""
import json
import re


class DeletedSession(ValueError):
    pass


def check_session(db, session):
    if db.execute("SELECT 1 FROM sessions WHERE id=? AND deleted=1", (session,)).fetchone():
        raise DeletedSession("这段会话已删除，请开启新对话。")


def auto_title(message, item_title=""):
    text = re.sub(r"^\s*(?:@所有人\s*)+", "", item_title or message)
    text = re.sub(r"https?://\S+", "链接", text)
    first = re.split(r"[。！？!?\n]", text.strip(), maxsplit=1)[0]
    title = " ".join(first.split()) or "通知整理"
    return title if len(title) <= 28 else title[:27] + "…"


def recover_sessions(db):
    # Read only the first turn of conversations created before titles existed.
    rows = db.execute("""SELECT t.session,t.messages,
        (SELECT item FROM drafts WHERE session=t.session AND request_id=t.request_id
         ORDER BY id LIMIT 1) AS proposal
        FROM turns t JOIN (SELECT session, MIN(seq) AS first FROM turns GROUP BY session) a ON t.seq=a.first
        WHERE NOT EXISTS (SELECT 1 FROM sessions s WHERE s.id=t.session)""")
    for row in rows:
        title = auto_title(json.loads(row["messages"])[0]["content"],
                           json.loads(row["proposal"])["title"] if row["proposal"] else "")
        db.execute("INSERT INTO sessions(id,title) VALUES (?,?)", (row["session"], title))


def list_sessions(db):
    return [dict(row) for row in db.execute("""SELECT s.id,s.title FROM sessions s
        JOIN turns t ON t.session=s.id WHERE s.deleted=0 GROUP BY s.id ORDER BY MAX(t.seq) DESC""")]


def rename_session(db, session, title):
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 80 or any(ord(c) < 32 for c in title.strip()):
        raise ValueError("会话名称须为 1 至 80 个可见字符")
    changed = db.execute("UPDATE sessions SET title=? WHERE id=? AND deleted=0", (title.strip(), session))
    if not changed.rowcount:
        raise ValueError("找不到这段会话")
    return {"id": session, "title": title.strip()}


def delete_session(db, session):
    changed = db.execute("UPDATE sessions SET deleted=1,title='' WHERE id=?", (session,))
    if not changed.rowcount:
        raise ValueError("找不到这段会话")
    db.execute("DELETE FROM drafts WHERE session=?", (session,))
    db.execute("DELETE FROM turns WHERE session=?", (session,))
