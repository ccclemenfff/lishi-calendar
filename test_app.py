import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from agent import ModelError, complete
from app import create_app


def call(name, **arguments):
    return {"tool_calls": [{"type": "function", "id": uuid4().hex,
                            "function": {"name": name, "arguments": json.dumps(arguments)}}]}


class CalendarFlowTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.database = Path(temp.name) / "calendar.sqlite3"
        self.session = f"/api/sessions/{uuid4()}"
        self.path = f"{self.session}/messages"
        self.client = create_app(self.database, self.complete).test_client()
        self.steps = iter(())
        self.requests = []

    def complete(self, messages):
        self.requests.append(messages)
        step = next(self.steps)
        if isinstance(step, Exception):
            raise step
        return step

    def send(self, message, *steps, expected=200, request_id=None):
        self.steps = iter(steps)
        response = self.client.post(self.path, json={"message": message,
                                    "request_id": str(request_id or uuid4())})
        self.assertEqual(response.status_code, expected, response.get_json())
        return response.get_json()

    def approve(self, *draft_ids, expected=200):
        response = self.client.post(self.session + "/drafts/approve", json={"draft_ids": list(draft_ids)})
        self.assertEqual(response.status_code, expected, response.get_json())
        return response.get_json()

    def test_notice_clarification_create_move_and_restart(self):
        notice = "研究分享会，下午 2 点到 3 点，地点是光华楼 301。"
        title = "研究分享会"
        self.send(notice, {"content": "分享会是哪一天？"})
        self.assertEqual(self.client.get("/api/items").json, [])

        item = {"title": title, "kind": "event", "start": "2030-04-10T14:00",
                "end": "2030-04-10T15:00", "location": "光华楼 301"}
        request_id = uuid4()
        first = self.send("4 月 10 日（2030 年）", call("search_items", query=title),
                          call("create_item", item=item, source_text=notice),
                          {"content": "整理了分享会草稿，请勾选确认。"},
                          request_id=request_id)
        self.assertIn("name: notice-intake", self.requests[1][0]["content"])
        self.assertIn("调用 search_items", self.requests[1][0]["content"])
        self.assertEqual(self.requests[1][1]["content"], notice)
        self.assertEqual(self.requests[1][2]["content"], "分享会是哪一天？")
        self.assertEqual(json.loads(self.requests[-2][-1]["content"]), {"total": 0, "items": []})
        self.assertEqual(json.loads(self.requests[-1][-1]["content"])["action"], "draft")
        self.assertEqual([step["name"] for step in first["trace"]], ["search_items", "create_item"])
        self.assertEqual(self.client.get("/api/items").json, [])
        self.assertEqual(self.send("4 月 10 日（2030 年）", request_id=request_id), first)
        created, = self.approve(first["drafts"][0]["id"])
        self.assertEqual(created["item"]["id"], 1)

        moved = self.send("刚才那场推迟一天，地点改为光华楼 502。", call("search_items", id=1),
                          call("update_item", id=1, patch={"start": "2030-04-11T14:00",
                               "end": "2030-04-11T15:00", "location": "光华楼 502"}),
                          {"content": "请确认新的时间和地点。"})
        previous_tools = [json.loads(msg["content"]) for msg in self.requests[-3] if msg["role"] == "tool"]
        self.assertEqual(previous_tools[-1]["action"], "draft")
        self.assertIn('"id": 1', self.requests[-3][0]["content"])
        self.assertEqual(self.client.get("/api/items").json[0]["location"], "光华楼 301")
        updated, = self.approve(moved["drafts"][0]["id"])
        self.assertEqual(updated["item"]["id"], 1)

        self.client = create_app(self.database, self.complete).test_client()
        history = self.client.get(self.session).json
        self.assertEqual(len(history), 6)
        self.assertEqual(history[-1]["drafts"][0]["result"], {"action": "updated", "item_id": 1})
        self.send("刚才那场最后是什么时间？", call("search_items", id=1),
                  {"content": "2030-04-11 14:00–15:00，光华楼 502。"})
        saved = self.client.get("/api/items").json
        self.assertEqual(len(saved), 1)
        self.assertEqual({**item, "id": 1, "location": "光华楼 502", "start": "2030-04-11T14:00",
                          "end": "2030-04-11T15:00"}, {k: saved[0][k] for k in (*item, "id")})
        self.assertEqual(saved[0]["source"], notice)

    def test_confirm_completion_only_for_the_paid_item(self):
        from agent import TOOLS
        tools = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}
        for name in ("update_item", "revise_draft"):
            self.assertEqual(tools[name]["properties"]["patch"]["properties"]["completed"]["type"], "boolean")
        proposals = self.send("缴费或申请放弃", call("search_items"),
            call("create_item", item={"title": "医保缴费", "kind": "task", "notes": "保留回执"}),
            call("create_item", item={"title": "放弃参保申请", "kind": "task"}), {"content": "请确认。"})["drafts"]
        saved = self.approve(proposals[0]["id"])[0]["item"]
        change = self.send("我已完成缴费", call("search_items", id=saved["id"]),
            call("update_item", id=saved["id"], patch={"completed": True}), {"content": "请确认。"})["drafts"][0]
        self.assertIs(change["completion_change"], True)
        self.assertEqual(self.client.get("/api/items").json, [saved])
        done = self.approve(change["id"])[0]["item"]
        self.assertEqual(done, {**saved, "completed": True, "version": saved["version"] + 1})
        self.assertEqual(self.approve(change["id"])[0]["item"], done)
        self.assertIsNone(self.client.get(self.session).json[1]["drafts"][1]["result"])
        self.assertEqual(self.client.get("/api/items").json, [done])
        reopen = self.send("恢复待办", call("search_items", id=done["id"]),
            call("update_item", id=done["id"], patch={"completed": False}), {"content": "请确认。"})["drafts"][0]
        self.client.patch(f"/api/items/{done['id']}", json={"version": done["version"], "item": {"notes": "已归档"}})
        self.approve(reopen["id"], expected=400)
        self.assertTrue(self.client.get("/api/items").json[0]["completed"])

    def test_history_migration_names_order_and_deletion(self):
        from contextlib import closing
        old = self.send("旧会话的第一句话。下一句", {"content": "收到"})
        self.assertEqual(old["drafts"], [])
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("DROP TABLE sessions")
        self.client = create_app(self.database, self.complete).test_client()
        first = self.client.get("/api/sessions").json[0]
        self.assertEqual(first["title"], "旧会话的第一句话")
        first_path = self.session
        self.session = f"/api/sessions/{uuid4()}"
        self.path = self.session + "/messages"
        draft = self.send("通知", call("search_items"),
                          call("create_item", item={"kind": "task", "title": "交材料"}), {"content": "请确认"})["drafts"][0]
        self.approve(draft["id"])
        self.assertEqual([s["title"] for s in self.client.get("/api/sessions").json], ["交材料", first["title"]])
        self.assertEqual(self.client.patch(self.session, json={"title": "  "}).status_code, 400)
        self.client.patch(first_path, json={"title": "个人备忘"})
        self.assertEqual(self.client.delete(self.session).status_code, 204)
        self.client = create_app(self.database, self.complete).test_client()
        self.assertEqual(self.client.get("/api/sessions").json, [{**first, "title": "个人备忘"}])
        self.assertEqual(self.client.get(self.session).status_code, 410)
        self.send("旧窗口发送", expected=410)
        self.assertEqual(len(self.client.get("/api/items").json), 1)

    def test_delete_history_while_model_is_replying(self):
        self.send("开始", {"content": "收到"})
        def delete_then_reply(_):
            self.assertEqual(self.client.delete(self.session).status_code, 204)
            return {"content": "迟到的回复"}
        client = create_app(self.database, delete_then_reply).test_client()
        result = client.post(self.path, json={"message": "继续", "request_id": str(uuid4())})
        self.assertEqual(result.status_code, 410)
        self.assertEqual(client.get("/api/sessions").json, [])

    def test_write_rolls_back_when_model_fails_then_retries_and_deduplicates(self):
        message = "记录待办：交报告。"
        task = {"title": "交报告", "kind": "task"}
        create = [call("search_items", query="交报告"), call("create_item", item=task)]
        request_id = uuid4()
        self.send(message, *create, ModelError("测试连接失败"), expected=503, request_id=request_id)
        self.assertEqual(self.client.get("/api/items").json, [])
        self.assertEqual(self.client.get(self.session).json, [])
        result = self.send(message, *create, {"content": "请勾选交报告草稿。"}, request_id=request_id)
        self.approve(result["drafts"][0]["id"])
        repeated = self.send(message, *create, {"content": "已存在 · #1 交报告"})
        self.assertEqual(repeated["trace"][-1]["action"], "existing")
        self.assertEqual(len(self.client.get("/api/items").json), 1)

    def test_manual_edit_detects_conflicts_and_stale_versions(self):
        event = {"title": "读书会", "kind": "event", "start": "2030-04-10T14:00", "end": "2030-04-10T15:00"}
        saved = self.client.post("/api/items", json={"item": event}).json["item"]
        other = self.client.post("/api/items", json={"item": {**event, "title": "讨论"}}).json
        self.assertEqual(other["conflicts"][0]["id"], saved["id"])
        path = f"/api/items/{saved['id']}"
        patch = {"version": saved["version"], "item": {"location": "光华楼"}}
        self.assertEqual(self.client.patch(path, json=patch).json["action"], "updated")
        self.assertEqual(self.client.patch(path, json=patch).status_code, 400)
        self.assertEqual(len(self.client.get("/api/items").json), 2)

    def test_delete_migrated_item_without_reusing_its_id(self):
        legacy_path = self.database.with_name("legacy.sqlite3")
        with sqlite3.connect(legacy_path) as db:
            db.executescript("""
                CREATE TABLE items (
                    id INTEGER PRIMARY KEY, title TEXT, kind TEXT, due TEXT, start TEXT,
                    end TEXT, planned_start TEXT, planned_end TEXT, location TEXT,
                    link TEXT, notes TEXT, source TEXT, version INTEGER
                );
                INSERT INTO items VALUES (1, '旧事项', 'task', '', '', '', '', '', '', '', '', '', 2);
            """)
        db.close()
        self.client = create_app(legacy_path, self.complete).test_client()
        migrated = self.client.get("/api/items").json[0]
        self.assertEqual((migrated["title"], migrated["completed"], migrated["tag_ids"]), ("旧事项", False, []))
        path = "/api/items/1"
        self.assertEqual(self.client.delete(path, json={"version": 1}).status_code, 400)
        self.assertEqual(self.client.delete(path, json={"version": 2}).status_code, 204)
        self.assertEqual(self.client.get("/api/items").json, [])
        self.assertNotIn("旧事项".encode(), self.client.get("/api/calendar.ics").data)
        self.send("查 #1", call("search_items", id=1), {"content": "找不到该事项。"})
        self.assertEqual(json.loads(self.requests[-1][-1]["content"]), {"total": 0, "items": []})
        self.client = create_app(legacy_path, self.complete).test_client()
        recreated = self.client.post("/api/items", json={"item": {"title": "旧事项", "kind": "task"}}).json
        self.assertEqual(recreated["action"], "created")
        self.assertGreater(recreated["item"]["id"], 1)

    def test_completion_and_tag_edits_persist_across_restart(self):
        defaults = self.client.get("/api/tags").json
        self.assertGreater(len({tag["color"] for tag in defaults}), 1)
        tag = self.client.post("/api/tags", json={"name": "实验排期", "color": "#6c598e"}).json
        task = {"title": "交实验报告", "kind": "task", "due": "2030-04-12", "tag_ids": [tag["id"]]}
        self.assertEqual(self.client.post("/api/items", json={"item": {**task, "tag_ids": [10000]}}).status_code, 400)
        self.assertEqual(self.client.post("/api/tags", json={"name": " 实验排期 ", "color": "#000000"}).status_code, 400)
        item = self.client.post("/api/items", json={"item": task}).json["item"]
        path = f"/api/items/{item['id']}"
        done = self.client.patch(path, json={"version": item["version"], "item": {"completed": True}}).json["item"]
        self.assertEqual(done["tag_ids"], [tag["id"]])
        tag_path = f"/api/tags/{tag['id']}"
        renamed = self.client.patch(tag_path, json={"name": "实验提交", "color": "#486082"}).json
        self.client = create_app(self.database, self.complete).test_client()
        self.assertIn(renamed, self.client.get("/api/tags").json)
        self.assertEqual(self.client.get("/api/items").json, [done])
        exported = self.client.get("/api/calendar.ics").data.decode()
        self.assertIn("CATEGORIES:实验提交\r\n", exported)
        self.assertIn("STATUS:COMPLETED\r\n", exported)
        reopened = self.client.patch(path, json={"version": done["version"], "item": {"completed": False}}).json["item"]
        self.assertFalse(reopened["completed"])
        self.assertEqual(reopened["tag_ids"], [tag["id"]])

    def test_assistant_uses_current_custom_tags_and_keeps_them_on_reschedule(self):
        tag = self.client.post("/api/tags", json={"name": "社团活动", "color": "#3d6a62"}).json
        tag_id = tag["id"]
        task = {"title": "交社团申请", "kind": "task", "tag_ids": [tag_id], "due": "2030-04-10"}
        result = self.send("4月10日前交社团申请", call("search_items", query="社团申请"),
                           call("create_item", item=task), {"content": "请确认"})
        draft = result["drafts"][0]
        self.assertIn('"name": "社团活动"', self.requests[-1][0]["content"])
        self.assertEqual(draft["item"]["tag_ids"], [tag_id])
        item = self.approve(draft["id"])[0]["item"]
        self.client.patch(f"/api/tags/{tag_id}", json={"name": "学生社团"})
        change = self.send("改到4月12日", call("search_items", id=item["id"]),
                           call("update_item", id=item["id"], patch={"due": "2030-04-12"}), {"content": "请确认改期"})
        self.assertIn('"name": "学生社团"', self.requests[-1][0]["content"])
        self.assertEqual(change["drafts"][0]["item"]["tag_ids"], [tag_id])

    def test_calendar_export_keeps_distinct_times_and_encodes_chinese_text(self):
        task = {"title": "整理资料" * 20, "kind": "task", "due": "2030-04-12",
                "planned_start": "2030-04-11T14:00", "planned_end": "2030-04-11T15:00",
                "notes": "第一行，保留;换行\n第二行", "link": "https://example.com/资料"}
        event = {"title": "研究周", "kind": "event", "start": "2030-04-10", "end": "2030-04-12"}
        for item in (task, event):
            self.assertEqual(self.client.post("/api/items", json={"item": item}).status_code, 200)
        export = self.client.get("/api/calendar.ics")
        self.assertEqual(export.mimetype, "text/calendar")
        self.assertIn("attachment", export.headers["Content-Disposition"])
        self.assertTrue(all(len(line) <= 75 for line in export.data.split(b"\r\n")))
        text = export.data.replace(b"\r\n ", b"").decode()
        for line in ("BEGIN:VTODO", "DUE;VALUE=DATE:20300412", "DTSTART;VALUE=DATE:20300410",
                     "DTEND;VALUE=DATE:20300413", "DTSTART;TZID=Asia/Shanghai:20300411T140000",
                     "DTEND;TZID=Asia/Shanghai:20300411T150000", "SUMMARY:" + task["title"],
                     "URL:https://example.com/%E8%B5%84%E6%96%99", "DESCRIPTION:第一行，保留\\;换行\\n第二行"):
            self.assertIn(line + "\r\n", text)
        self.client = create_app(self.database, self.complete).test_client()
        uids = lambda data: [line for line in data.split(b"\r\n") if line.startswith(b"UID:")]
        self.assertEqual(len(set(uids(export.data))), 3)
        self.assertEqual(uids(export.data), uids(self.client.get("/api/calendar.ics").data))

    def test_deepseek_receives_tools_and_prior_tool_results(self):
        task = {"title": "交报告", "kind": "task"}
        replies = iter((call("search_items", query="交报告"), call("create_item", item=task),
                        {"content": "新增 · #1 交报告"}))
        requests = []

        def respond(request, timeout):
            self.assertEqual(request.full_url, "https://api.deepseek.com/chat/completions")
            self.assertEqual(request.get_header("Authorization"), "Bearer fixture-only")
            payload = json.loads(request.data)
            self.assertEqual(payload["model"], "deepseek-flash")
            self.assertEqual(payload["thinking"], {"type": "disabled"})
            self.assertEqual({t["function"]["name"] for t in payload["tools"]},
                             {"search_items", "create_item", "update_item", "revise_draft"})
            self.assertIn("name: notice-intake", payload["messages"][0]["content"])
            requests.append(payload["messages"])
            return io.BytesIO(json.dumps({"choices": [{"message": next(replies)}]}).encode())

        with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "fixture-only"}, clear=True), \
                patch("agent.urlopen", side_effect=respond):
            self.client = create_app(self.database, complete).test_client()
            self.assertEqual(self.client.get("/api/status").json,
                             {"configured": True, "model": "deepseek-flash"})
            received = self.send("帮我记一下待办：交报告")
        self.assertEqual([trace["name"] for trace in received["trace"]], ["search_items", "create_item"])
        self.assertIn("待确认草稿 1 项", received["reply"])
        self.assertEqual(len(requests), 3)
        self.assertEqual(json.loads(requests[1][-1]["content"]), {"total": 0, "items": []})
        self.assertEqual(json.loads(requests[2][-1]["content"])["item"]["title"], "交报告")

    def test_link_reads_via_deepseek_and_saves_only_selected_drafts(self):
        url = "https://example.edu/seminar"
        evidence = "2030 年 4 月 10 日 14:00 在光华楼开会，4 月 8 日截止报名。"
        meeting = {"title": "研究分享会", "kind": "event", "start": "2030-04-10T14:00", "location": "光华楼"}
        registration = {"title": "提交报名", "kind": "task", "due": "2030-04-08"}
        replies = iter((call("search_items", query="分享会"), call("create_item", item=meeting, source_url=url, evidence=evidence),
                        call("search_items", query="提交报名"), call("create_item", item=registration, source_url=url),
                        {"content": "整理出了活动和报名待办。"}))
        fetches = []

        def respond(request, timeout):
            self.assertEqual(request.get_header("Authorization"), "Bearer fixture-only")
            payload = json.loads(request.data)
            if request.full_url.endswith("/v1/tools/fetch"):
                fetches.append(payload)
                return io.BytesIO(json.dumps({"title": "活动通知", "content": evidence}).encode())
            self.assertIn(evidence, payload["messages"][1]["content"])
            return io.BytesIO(json.dumps({"choices": [{"message": next(replies)}]}).encode())

        with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "fixture-only"}, clear=True), \
                patch("agent.urlopen", side_effect=respond):
            self.client = create_app(self.database).test_client()
            response = self.send(url)
        self.assertEqual(fetches, [{"url": url}])
        self.assertEqual(response["trace"][0]["name"], "read_url")
        activity, task = response["drafts"]
        self.assertEqual(activity["source_url"], url)
        self.assertEqual(task["item"]["due"], "2030-04-08")
        self.assertEqual(self.client.get("/api/items").json, [])
        denied = self.client.post(f"/api/sessions/{uuid4()}/drafts/approve", json={"draft_ids": [task["id"]]})
        self.assertEqual(denied.status_code, 400)
        self.approve(activity["id"], 0, expected=400)
        self.assertEqual(self.client.get("/api/items").json, [])
        saved = self.approve(task["id"])
        self.assertEqual(self.approve(task["id"]), saved)
        self.assertEqual([item["title"] for item in self.client.get("/api/items").json], ["提交报名"])
        history = self.client.get(self.session).json
        self.assertEqual(history[0]["content"], url)
        self.assertIsNone(history[1]["drafts"][0]["result"])
        self.assertEqual(history[1]["drafts"][1]["result"]["action"], "created")

    def test_archived_notice_review_before_asking_to_prepare_drafts(self):
        url = "https://example.edu/grants"
        page = {"title": "旅行资助通知", "content": "申请截止 2026-02-25，接受或拒绝截止 2026-03-20。"}
        self.client = create_app(self.database, self.complete, lambda _: page).test_client()
        unnecessary_question = "要按网页中的两个截止日期建立草稿吗？"
        turn = self.send(f"从这份历史通知整理两条待办，保留原日期。{url}",
                         call("search_items", query="资助"), {"content": unnecessary_question},
                         call("create_item", item={"kind": "task", "title": "申请资助", "due": "2026-02-25"}),
                         call("create_item", item={"kind": "task", "title": "回复资助结果", "due": "2026-03-20"}),
                         {"content": "请勾选。"})
        self.assertCountEqual([(d["item"]["due"], d["source_url"]) for d in turn["drafts"]],
                              [("2026-02-25", url), ("2026-03-20", url)])
        self.assertNotIn(unnecessary_question, turn["reply"])
        self.assertEqual(self.client.get("/api/items").json, [])
        chosen = turn["drafts"][1]
        self.approve(chosen["id"])
        saved, = self.client.get("/api/items").json
        self.assertEqual(saved["title"], chosen["item"]["title"])

    def test_web_question_and_genuine_clarification(self):
        url = "https://example.edu/event"
        page = {"title": "讲座通知", "content": "讲座日期另行通知。"}
        self.client = create_app(self.database, self.complete, lambda _: page).test_client()
        summary = self.send(f"只告诉我日期是否公布。{url}", {"content": "日期待公布。"})
        self.assertEqual(summary["reply"], "日期待公布。")
        question = "准备讲座草稿还缺日期，讲座是哪一天？"
        clarified = self.send(f"整理讲座活动。{url}", {"content": question}, {"content": question})
        self.assertEqual(clarified["reply"], question)
        self.assertEqual(clarified["drafts"], [])

    def test_pasted_recruitment_notice_keeps_text_as_evidence_and_application_link(self):
        url = "https://zp.fudan.edu.cn"
        deadline = "报名截至2026年11月30日17：00。"
        self.client = create_app(self.database, self.complete, lambda _: {
            "title": "复旦大学招聘系统", "content": "请输入账号密码登录"
        }).test_client()
        turn = self.send(f"复旦一线教师招聘。{deadline} 投递入口：{url}",
                         call("search_items", query="教师招聘"),
                         call("create_item", item={"title": "投递复旦一线教师招聘", "kind": "task",
                                                  "due": "2026-11-30T17:00", "link": url},
                              source_text=deadline),
                         {"content": "请勾选。"})
        draft, = turn["drafts"]
        self.assertEqual(draft["source_url"], "")
        self.assertEqual(draft["item"]["link"], url)
        self.assertEqual(self.client.get("/api/items").json, [])
        self.approve(draft["id"])
        saved, = self.client.get("/api/items").json
        self.assertEqual(saved["source"], deadline)
        self.assertEqual(saved["due"], "2026-11-30T17:00")

    def test_partial_link_failure_visible_in_reply_with_valid_draft(self):
        notice = "https://chemistry.fudan.edu.cn/46012/list.htm"
        unavailable = "https://example.com/private-reservation"
        excerpt = "2026年11月5日16:00，复旦大学邯郸校区遗传学楼407"

        def read(url):
            if url == unavailable:
                raise ModelError("网页未返回正文，可能需要登录或页面未公开。")
            return {"title": "化学系讲座", "content": excerpt}

        self.client = create_app(self.database, self.complete, read).test_client()
        turn = self.send(f"整理这两个链接里的活动。\n{notice}\n{unavailable}",
                         call("search_items", query="化学标记"),
                         call("create_item", item={"title": "生物聚集体的化学标记与组学分析", "kind": "event",
                                                  "start": "2026-11-05T16:00", "location": "遗传学楼407"},
                              source_url=notice, evidence=excerpt),
                         {"content": "可勾选讲座。另一页未读到，请粘贴正文。"})
        draft, = turn["drafts"]
        self.assertEqual(draft["source_url"], notice)
        self.assertIn("未读到", turn["reply"])
        self.assertIn(unavailable, turn["reply"])
        self.assertIn("粘贴", turn["reply"])
        self.assertEqual(self.client.get("/api/items").json, [])

    def test_revise_pending_draft_preserves_source_and_retires_old_card(self):
        url = "https://example.edu/fudan"
        evidence = "读书会时间为 2030-04-10，地点光华楼 301。"
        self.client = create_app(self.database, self.complete, lambda _: {"title": "通知", "content": evidence}).test_client()
        event = {"title": "读书会", "kind": "event", "start": "2030-04-10", "location": "光华楼 301"}
        first = self.send(url, call("search_items", query="读书会"),
                          call("create_item", item=event, source_url=url, evidence=evidence), {"content": "请勾选。"})
        original = first["drafts"][0]["id"]
        second = self.send("刚才那条地点改到 502，再给我确认。", call("search_items", query="读书会"),
                           call("revise_draft", draft_id=original, patch={"location": "光华楼 502"}),
                           {"content": "请确认修订。"})
        revised, = second["drafts"]
        self.assertEqual(revised["replaces_id"], original)
        self.assertEqual(revised["source_url"], url)
        self.assertEqual(self.client.get("/api/items").json, [])
        self.approve(original, expected=400)
        self.assertTrue(self.client.get(self.session).json[1]["drafts"][0]["superseded"])
        result, = self.approve(revised["id"])
        self.assertEqual(result["item"]["location"], "光华楼 502")
        self.assertIn(evidence, result["item"]["source"])

    def test_model_can_finish_while_another_request_edits_calendar(self):
        def reply(messages):
            saved = self.client.post("/api/items", json={"item": {"kind": "task", "title": "另一窗口的待办"}})
            self.assertEqual(saved.status_code, 200)
            return {"content": "收到。"}
        self.client = create_app(self.database, reply).test_client()
        self.send("今天先讨论安排。")
        self.assertEqual(len(self.client.get(self.session).json), 2)
        self.assertEqual(len(self.client.get("/api/items").json), 1)

    def test_overlapping_turns_are_idempotent_and_preserve_history_order(self):
        from calendar_store import connect
        from contextlib import closing
        from agent import run_turn
        def interleave(messages):
            with closing(connect(self.database)) as other, other:
                run_turn(other, self.session.rsplit("/", 1)[1], inner_id, inner_text,
                         lambda _: {"content": "先完成的回复。"})
            return {"content": "较晚完成的回复。"}
        self.client = create_app(self.database, interleave).test_client()
        inner_id, inner_text = str(uuid4()), "同一个发送请求"
        result = self.send(inner_text, request_id=inner_id)
        self.assertEqual(result["reply"], "先完成的回复。")
        self.assertEqual(len(self.client.get(self.session).json), 2)
        inner_id, inner_text = str(uuid4()), "另一个标签页发来的消息"
        self.send("同时提交的新问题", expected=409)
        self.assertEqual(len(self.client.get(self.session).json), 4)

    def test_tool_error_is_returned_to_model_and_new_session_is_isolated(self):
        task = {"title": "提交作业", "kind": "task"}
        response = self.send("请记录提交作业", call("create_item", item=task),
                             call("search_items", query="提交作业"), call("create_item", item=task),
                             {"content": "请确认。"})
        self.assertIn("search_items", json.loads(self.requests[1][-1]["content"])["error"])
        self.assertEqual(len(response["drafts"]), 1)
        self.session = "/api/sessions/" + str(uuid4())
        self.path = self.session + "/messages"
        self.send("这个会话谈了什么？", {"content": "这是新会话。"})
        self.assertEqual([m["role"] for m in self.requests[-1]], ["system", "user"])
        self.assertNotIn('"draft_id"', self.requests[-1][0]["content"])

    def test_skill_reports_real_conflict_and_preserves_clarification(self):
        when = {"kind": "event", "start": "2030-04-10T14:00", "end": "2030-04-10T15:00"}
        self.client.post("/api/items", json={"item": {"title": "已约的组会", **when}})
        result = self.send("周三同一时间加讨论会，另一场待定。", call("search_items", query="讨论会"),
                           call("create_item", item={"title": "讨论会", **when}),
                           {"content": "已添加到日历。另一场安排在哪一天？"})
        self.assertIn("时段重叠：已约的组会", result["reply"])
        self.assertIn("另一场安排在哪一天？", result["reply"])
        self.assertNotIn("已添加到日历", result["reply"])
        self.assertEqual(len(self.client.get("/api/items").json), 1)

    def test_loop_budget_aborts_without_partial_turn_or_calendar_write(self):
        task = {"kind": "task", "title": "待确认测试"}
        response = self.send("整理待办", call("search_items", query="测试"), call("create_item", item=task),
                             *(call("search_items", query="测试") for _ in range(8)), expected=503)
        self.assertIn("上限", response["error"])
        self.assertEqual(self.client.get(self.session).json, [])
        self.assertEqual(self.client.get("/api/items").json, [])

    def test_markdown_link_keeps_balanced_parentheses_in_notice_address(self):
        from agent import message_urls
        url = "https://example.edu/events/Robotics_(Shanghai)"
        self.assertEqual(message_urls(f"看一下[活动]({url})，地址是 {url}。"), [url])

    def test_unreadable_link_requests_notice_text_without_creating_drafts(self):
        def unavailable(url):
            raise ModelError("网页未返回正文。")
        self.client = create_app(self.database, self.complete, unavailable).test_client()
        result = self.send("https://example.edu/private")
        self.assertIn("贴过来", result["reply"])
        self.assertEqual(result["drafts"], [])
        self.assertEqual(self.requests, [])


if __name__ == "__main__":
    unittest.main()
