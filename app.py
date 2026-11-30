from argparse import ArgumentParser
from contextlib import closing
from functools import partial
from getpass import getpass
import os
from pathlib import Path
import sqlite3
from uuid import UUID

from flask import Flask, Response, abort, jsonify, request
from agent import ModelError, TurnConflict, complete, fetch_page, model_config, run_turn
from calendar_store import all_items, all_tags, connect, delete_item, history, initialize, save_item, save_tag
from icalendar_export import build_calendar
from notice_drafts import approve_drafts, get_drafts
from model_settings import register_model_settings
from session_history import DeletedSession, check_session, delete_session, list_sessions, rename_session

ROOT = Path(__file__).resolve().parent

def valid_id(value):
    try:
        return str(UUID(str(value)))
    except ValueError:
        raise ValueError("会话或请求编号无效") from None

def create_app(database=None, model_call=complete, page_reader=fetch_page):
    app = Flask(__name__, static_folder="web", static_url_path="/assets")
    app.config.update(MAX_CONTENT_LENGTH=65536, TRUSTED_HOSTS=["localhost","127.0.0.1","[::1]"])
    path = database or os.environ.get("LISHI_DB") or ROOT / "data/calendar.sqlite3"
    initialize(path)
    browser_model = register_model_settings(app)

    @app.get("/")
    def home():
        return app.send_static_file("index.html")

    @app.get("/art")
    def art():
        return app.send_static_file("months/paintings/11-stele.png")

    @app.get("/api/status")
    def status():
        selected = browser_model()
        _, model, key = selected.connection if selected else model_config()
        return jsonify(configured=bool(key), model=model)

    @app.get("/api/items")
    def items():
        with closing(connect(path)) as db:
            return jsonify(all_items(db))

    @app.get("/api/tags")
    def tags():
        with closing(connect(path)) as db:
            return jsonify(all_tags(db))

    @app.post("/api/tags")
    @app.patch("/api/tags/<int:tag_id>")
    def edit_tag(tag_id=None):
        with closing(connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return jsonify(save_tag(db, request.get_json(), tag_id))

    @app.get("/api/calendar.ics")
    def export_calendar():
        with closing(connect(path)) as db:
            calendar_uid = db.execute("SELECT export_uid FROM calendar_settings WHERE id=1").fetchone()[0]
            content = build_calendar(all_items(db), calendar_uid, {tag["id"]: tag["name"] for tag in all_tags(db)})
        return Response(content, content_type="text/calendar; charset=utf-8", headers={
            "Content-Disposition": 'attachment; filename="lishi-calendar.ics"',
            "Cache-Control": "no-store",
        })

    @app.post("/api/items")
    @app.patch("/api/items/<int:item_id>")
    def edit_item(item_id=None):
        data = request.get_json()
        if not isinstance(data,dict):
            abort(400)
        with closing(connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return jsonify(save_item(db, data.get("item"), item_id=item_id, version=data.get("version")))

    @app.delete("/api/items/<int:item_id>")
    def remove_item(item_id):
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        with closing(connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            delete_item(db, item_id, data.get("version"))
        return "", 204

    @app.get("/api/sessions")
    def sessions():
        with closing(connect(path)) as db:
            return jsonify(list_sessions(db))

    @app.patch("/api/sessions/<session>")
    @app.delete("/api/sessions/<session>")
    def manage_session(session):
        session = valid_id(session)
        with closing(connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if request.method == "DELETE":
                delete_session(db, session)
                return "", 204
            data = request.get_json()
            if not isinstance(data, dict):
                abort(400)
            return jsonify(rename_session(db, session, data.get("title")))

    @app.get("/api/sessions/<session>")
    def get_history(session):
        with closing(connect(path)) as db:
            session = valid_id(session)
            db.execute("BEGIN")
            check_session(db, session)
            rows = history(db, session)[1]
            groups = {}
            for draft in get_drafts(db, session):
                groups.setdefault(draft["request_id"], []).append(draft)
            for row in rows:
                if row.get("request_id") in groups:
                    row["drafts"] = groups[row["request_id"]]
            return jsonify(rows)

    @app.post("/api/sessions/<session>/drafts/approve")
    def confirm_drafts(session):
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        with closing(connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return jsonify(approve_drafts(db, valid_id(session), data.get("draft_ids")))

    @app.post("/api/sessions/<session>/messages")
    def chat(session):
        data = request.get_json()
        if not isinstance(data,dict):
            abort(400)
        message = data.get("message")
        if not isinstance(message,str) or not message.strip() or len(message)>12000:
            raise ValueError("请输入 1 至 12000 字的消息")
        session, request_id = valid_id(session), valid_id(data.get("request_id"))
        selected = browser_model()
        call, read = model_call, page_reader
        if selected:
            # Keep a single connection for this turn and its parallel page reads.
            if model_call is complete:
                call = partial(complete, config=selected.connection, workspace=selected.workspace)
            if page_reader is fetch_page:
                read = partial(fetch_page, config=selected.connection)
        with closing(connect(path)) as db, db:
            return jsonify(run_turn(db, session, request_id, message.strip(), call, read))

    @app.errorhandler(DeletedSession)
    def deleted_session(err):
        return jsonify(error=str(err)), 410

    @app.errorhandler(ValueError)
    def bad_input(err):
        return jsonify(error=str(err)),400

    @app.errorhandler(ModelError)
    def model_failure(err):
        return jsonify(error=str(err)),503

    @app.errorhandler(TurnConflict)
    def turn_conflict(err):
        return jsonify(error=str(err)),409

    @app.errorhandler(sqlite3.OperationalError)
    def database_failure(err):
        if "locked" in str(err).lower():
            return jsonify(error="日历正在更新，请稍后刷新并重试。"),409
        app.logger.exception("SQLite operation failed")
        return jsonify(error="数据库读写失败，请检查数据目录。"),500

    return app

if __name__ == "__main__":
    parser = ArgumentParser(description="启动立石日历")
    parser.add_argument("--deepseek", action="store_true", help="在终端输入 DeepSeek API Key")
    if parser.parse_args().deepseek and not os.environ.get("DEEPSEEK_API_KEY", "").strip():
        key = getpass("DeepSeek API Key（输入时不显示）：").strip()
        if not key:
            parser.error("请输入 DeepSeek API Key")
        os.environ["DEEPSEEK_API_KEY"] = key
    create_app().run(host="127.0.0.1", port=int(os.environ.get("LISHI_PORT", "8765")), threaded=True)
