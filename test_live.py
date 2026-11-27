"""使用真实 DeepSeek 服务的小规模验收，仅显式启用时运行。"""
import getpass
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from uuid import uuid4

from app import create_app


GRANTS_URL = "https://us.pycon.org/2026/attend/faq/"
ADMISSION_URL = "https://yzst.chsi.com.cn/kyzx/other/202609/20260927/2293973606.html"
LECTURE_URL = "https://chemistry.fudan.edu.cn/46012/list.htm"
LECTURE_TITLE = "生物聚集体的化学标记与组学分析"
LECTURE_EXCERPT = "时间：2026年11月5日16:00\n地点：复旦大学邯郸校区遗传学楼407"
HIRING_URL = "https://hr.fudan.edu.cn/34/1e/c15365a799774/page.htm"
MUSEUM_URL = "https://reservation.shanghaimuseum.net/"


class LiveDeepSeekTest(unittest.TestCase):
    def setUp(self):
        if os.environ.get("LISHI_LIVE_TEST") != "1":
            self.skipTest("真实模型验收需显式启用")

    def send(self, client, session, message):
        response = client.post(session + "/messages", json={"request_id": str(uuid4()), "message": message})
        self.assertEqual(response.status_code, 200, response.json)
        return response.json

    def assert_saved_only_after_approval(self, client, session, draft):
        self.assertEqual(client.get("/api/items").json, [])
        confirmed = client.post(session + "/drafts/approve", json={"draft_ids": [draft["id"]]})
        self.assertEqual(confirmed.status_code, 200, confirmed.json)
        saved, = client.get("/api/items").json
        self.assertEqual(saved["id"], confirmed.json[0]["item"]["id"])
        self.assertEqual({key: saved[key] for key in draft["item"]}, draft["item"])
        return saved

    def test_notice_confirmation_and_followup(self):
        self.assertTrue(os.environ.get("DEEPSEEK_API_KEY", "").strip(), "请在当前终端配置 DEEPSEEK_API_KEY")
        with tempfile.TemporaryDirectory() as work:
            client = create_app(Path(work) / "live.sqlite3").test_client()
            session = f"/api/sessions/{uuid4()}"

            def send(text):
                response = client.post(session + "/messages", json={"request_id": str(uuid4()), "message": text})
                self.assertEqual(response.status_code, 200, response.json)
                return response.json

            first = send("2030年4月10日14:00至15:00在光华楼301开读书会，4月8日截止报名。请分别整理为活动和报名待办。")
            self.assertEqual(client.get("/api/items").json, [])
            self.assertIn("search_items", [step["name"] for step in first["trace"]])
            self.assertEqual(len(first["drafts"]), 2)
            event, = [d for d in first["drafts"] if d["item"]["kind"] == "event"]
            task, = [d for d in first["drafts"] if d["item"]["kind"] == "task"]
            self.assertEqual(task["item"]["due"][:10], "2030-04-08")
            approved = client.post(session + "/drafts/approve", json={"draft_ids": [event["id"]]})
            self.assertEqual(approved.status_code, 200, approved.json)
            item_id = approved.json[0]["item"]["id"]
            followup = send("把刚才确认的那场活动推迟一天，地点换到光华楼502。")
            change, = followup["drafts"]
            self.assertEqual(change["target_id"], item_id)
            self.assertEqual(change["item"]["start"], "2030-04-11T14:00")
            self.assertEqual(change["item"]["end"], "2030-04-11T15:00")
            self.assertIn("502", change["item"]["location"])
            revised = client.post(session + "/drafts/approve", json={"draft_ids": [change["id"]]})
            self.assertEqual(revised.status_code, 200, revised.json)
            saved, = client.get("/api/items").json
            self.assertEqual((saved["id"], saved["start"]), (item_id, change["item"]["start"]))

    def test_public_page(self):
        url = GRANTS_URL
        with tempfile.TemporaryDirectory() as work:
            client = create_app(Path(work) / "link.sqlite3").test_client()
            session = f"/api/sessions/{uuid4()}"
            response = client.post(session + "/messages", json={
                "request_id": str(uuid4()),
                "message": f"请读取 {url} ，从历史通知里整理两条待办：申请旅行资助截止、接受或拒绝资助截止。保留原日期。",
            })
            self.assertEqual(response.status_code, 200, response.json)
            turn = response.json
            self.assertEqual(turn["trace"][0]["name"], "read_url")
            self.assertTrue(turn["trace"][0]["detail"].startswith("已读取"), turn["trace"])
            drafts = turn["drafts"]
            self.assertEqual(len(drafts), 2, turn)
            self.assertTrue(all(d["source_url"] == url and d["item"]["kind"] == "task" for d in drafts), drafts)
            self.assertCountEqual([d["item"]["due"][:10] for d in drafts], ["2026-02-25", "2026-03-20"])
            self.assertEqual(client.get("/api/items").json, [])
            chosen = drafts[0]
            confirmed = client.post(session + "/drafts/approve", json={"draft_ids": [chosen["id"]]})
            self.assertEqual(confirmed.status_code, 200, confirmed.json)
            saved, = client.get("/api/items").json
            self.assertEqual(saved["due"], chosen["item"]["due"])
            self.assertIn(url, saved["source"])

    def test_admissions_read_then_ask_only_for_date(self):
        with tempfile.TemporaryDirectory() as work:
            client = create_app(Path(work) / "admission.sqlite3").test_client()
            session = f"/api/sessions/{uuid4()}"
            turn = self.send(client, session, f"只告诉我正式网报最后一天几点结束，不用建草稿。\n{ADMISSION_URL}")
            self.assertTrue(turn["trace"][0]["detail"].startswith("已读取"), turn)
            self.assertRegex(turn["reply"], r"(10\s*月\s*24\s*日|2026-10-24)")
            self.assertRegex(turn["reply"], r"(22[:：]00|22\s*[点时])")
            self.assertEqual(turn["drafts"], [])
            deadline = self.send(client, session, "把刚才的正式报名截止整理成一条待办，保留原来的日期。")
            self.assertEqual(len(deadline["drafts"]), 1, deadline)
            draft, = deadline["drafts"]
            self.assertEqual(draft["source_url"], ADMISSION_URL)
            self.assertEqual((draft["item"]["kind"], draft["item"]["due"]), ("task", "2026-10-24T22:00"))
            self.assert_saved_only_after_approval(client, session, draft)

    def test_pasted_lecture_event_keeps_unknown_end_empty(self):
        with tempfile.TemporaryDirectory() as work:
            client = create_app(Path(work) / "lecture.sqlite3").test_client()
            session = f"/api/sessions/{uuid4()}"
            turn = self.send(client, session, f"{LECTURE_TITLE}\n{LECTURE_EXCERPT}")
            self.assertEqual(len(turn["drafts"]), 1, turn)
            draft, = turn["drafts"]
            item = draft["item"]
            self.assertEqual((item["kind"], item["start"], item["end"]), ("event", "2026-11-05T16:00", ""))
            self.assertIn("遗传学楼407", item["location"].replace(" ", ""))
            self.assert_saved_only_after_approval(client, session, draft)

    def test_public_recruitment_keeps_application_link_separate(self):
        with tempfile.TemporaryDirectory() as work:
            client = create_app(Path(work) / "hiring.sqlite3").test_client()
            session = f"/api/sessions/{uuid4()}"
            turn = self.send(client, session, f"帮我把这里一线教师招聘的投递截止整理成待办。\n{HIRING_URL}")
            self.assertTrue(turn["trace"][0]["detail"].startswith("已读取"), turn)
            self.assertEqual(len(turn["drafts"]), 1, turn)
            draft, = turn["drafts"]
            self.assertEqual(draft["source_url"], HIRING_URL)
            self.assertEqual((draft["item"]["kind"], draft["item"]["due"]), ("task", "2026-11-30T17:00"))
            self.assertRegex(draft["item"]["link"], r"^https?://zp\.fudan\.edu\.cn/?$")
            self.assert_saved_only_after_approval(client, session, draft)

    def test_museum_rules_lead_to_clarification_then_booking_reminder(self):
        with tempfile.TemporaryDirectory() as work:
            client = create_app(Path(work) / "reservation.sqlite3").test_client()
            session = f"/api/sessions/{uuid4()}"
            turn = self.send(client, session, f"想去东馆数字馆，帮我安排一次参观。\n{MUSEUM_URL}")
            self.assertTrue(turn["trace"][0]["detail"].startswith("已读取"), turn)
            self.assertRegex(turn["reply"], r"[？?]")
            self.assertTrue(all(d["item"]["kind"] == "task" and not d["item"]["due"] and not d["item"]["planned_start"]
                                for d in turn["drafts"]), turn)
            self.assertEqual(client.get("/api/items").json, [])
            followup = self.send(client, session, "请整理一条 2026 年 12 月 3 日中午 12 点去小程序预约的待办提醒，先不安排参观。")
            self.assertEqual(len(followup["drafts"]), 1, followup)
            draft, = followup["drafts"]
            item = draft["item"]
            self.assertEqual((item["kind"], item["planned_start"], item["due"]), ("task", "2026-12-03T12:00", ""))
            self.assert_saved_only_after_approval(client, session, draft)


if __name__ == "__main__":
    if not os.environ.get("DEEPSEEK_API_KEY", "").strip() and not sys.stdin.isatty():
        sys.exit("当前进程没有 DEEPSEEK_API_KEY。请在本机交互终端运行。")
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip() or getpass.getpass("DeepSeek API Key（隐藏输入）：").strip()
    if not key:
        sys.exit("没有输入 Key，已取消联测。")
    os.environ.update(DEEPSEEK_API_KEY=key, LISHI_LIVE_TEST="1")
    print("正在临时日历中测试真实模型和网页读取…", flush=True)
    log = io.StringIO()
    loader = unittest.defaultTestLoader
    suite = (loader.loadTestsFromNames(sys.argv[1:], module=sys.modules[__name__])
             if len(sys.argv) > 1 else loader.loadTestsFromTestCase(LiveDeepSeekTest))
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    summary = log.getvalue().replace(key, "[已隐藏]")
    report = Path(__file__).resolve().parent / "data" / "联测结果.txt"
    report.parent.mkdir(exist_ok=True)
    report.write_text(summary, encoding="utf-8")
    print(summary, "结果文件", report)
    sys.exit(0 if result.wasSuccessful() else 1)
