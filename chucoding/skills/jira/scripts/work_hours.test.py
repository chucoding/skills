#!/usr/bin/env python3
"""work_hours.py 의 근무시간 환산과 날짜 판정을 고정하는 테스트. 네트워크를 쓰지 않는다

  /usr/bin/python3 ~/.claude/skills/chucoding/skills/jira/scripts/work_hours.test.py -q
"""
import datetime as dt
import importlib.util
import os
import sys
import unittest
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("work_hours", os.path.join(HERE, "work_hours.py"))
wh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wh)


def kst(y, m, d, h=0, mi=0):
    """KST 시각"""
    return dt.datetime(y, m, d, h, mi, tzinfo=wh.KST)


class Windows(unittest.TestCase):
    def test_last_friday(self):
        self.assertTrue(wh.last_friday(dt.date(2026, 11, 27)))
        self.assertFalse(wh.last_friday(dt.date(2026, 11, 20)))
        self.assertFalse(wh.last_friday(dt.date(2026, 11, 26)))

    def test_weekday_weekend_holiday(self):
        self.assertEqual(len(wh.windows(dt.date(2026, 12, 9), set())), 2)
        self.assertEqual(wh.windows(dt.date(2026, 12, 12), set()), [])
        self.assertEqual(wh.windows(dt.date(2026, 12, 9), {dt.date(2026, 12, 9)}), [])
        self.assertEqual(wh.windows(dt.date(2026, 11, 27), set()), [((9, 0), (13, 0))])


class BizSeconds(unittest.TestCase):
    def test_full_day_excludes_lunch(self):
        got = wh.biz_seconds_by_day(kst(2026, 12, 9, 0), kst(2026, 12, 10, 0), set())
        self.assertEqual(got, {dt.date(2026, 12, 9): 8 * 3600})

    def test_overnight_counts_only_work_hours(self):
        got = wh.biz_seconds_by_day(kst(2026, 12, 9, 17), kst(2026, 12, 10, 10), set())
        self.assertEqual(got, {dt.date(2026, 12, 9): 3600, dt.date(2026, 12, 10): 3600})

    def test_weekend_and_last_friday(self):
        got = wh.biz_seconds_by_day(kst(2026, 11, 27, 8), kst(2026, 11, 30, 10), set())
        self.assertEqual(got, {dt.date(2026, 11, 27): 4 * 3600, dt.date(2026, 11, 30): 3600})


class ActiveIntervals(unittest.TestCase):
    def test_review_wait_not_counted_and_reopen_counted(self):
        changes = [(kst(2026, 12, 1, 10), "Backlog", "개발중"),
                   (kst(2026, 12, 1, 15), "개발중", "리뷰중"),
                   (kst(2026, 12, 2, 10), "리뷰중", "개발중"),
                   (kst(2026, 12, 2, 11), "개발중", "개발완료")]
        got = wh.active_intervals(changes, kst(2026, 11, 30, 9), "개발완료", kst(2026, 12, 9))
        self.assertEqual(got, [(kst(2026, 12, 1, 10), kst(2026, 12, 1, 15)),
                               (kst(2026, 12, 2, 10), kst(2026, 12, 2, 11))])

    def test_qa_bug_in_progress_and_still_open(self):
        changes = [(kst(2026, 12, 1, 10), "open", "In Progress")]
        now = kst(2026, 12, 1, 12)
        self.assertEqual(wh.active_intervals(changes, kst(2026, 11, 30), "진행 중", now),
                         [(kst(2026, 12, 1, 10), now)])

    def test_created_in_progress_without_changes(self):
        now = kst(2026, 12, 1, 12)
        self.assertEqual(wh.active_intervals([], kst(2026, 12, 1, 9), "개발중", now),
                         [(kst(2026, 12, 1, 9), now)])

    def test_done_without_progress_is_empty(self):
        changes = [(kst(2026, 11, 13, 11), "Backlog", "개발완료")]
        self.assertEqual(wh.active_intervals(changes, kst(2026, 11, 12), "개발완료", kst(2026, 12, 9)), [])


class LeaveDate(unittest.TestCase):
    def test_same_year(self):
        self.assertEqual(wh.leave_date(12, 4, dt.date(2026, 12, 1)), dt.date(2026, 12, 4))

    def test_registered_after_new_year(self):
        self.assertEqual(wh.leave_date(12, 28, dt.date(2027, 1, 5)), dt.date(2026, 12, 28))

    def test_registered_before_new_year(self):
        self.assertEqual(wh.leave_date(1, 2, dt.date(2026, 12, 20)), dt.date(2027, 1, 2))

    def test_registered_months_ahead_same_year(self):
        self.assertEqual(wh.leave_date(12, 25, dt.date(2026, 6, 10)), dt.date(2026, 12, 25))
        self.assertEqual(wh.leave_date(3, 2, dt.date(2026, 9, 30)), dt.date(2026, 3, 2))

    def test_invalid_date(self):
        self.assertIsNone(wh.leave_date(2, 30, dt.date(2026, 2, 1)))

    def test_leave_pattern(self):
        m = wh.LEAVE_RE.search("12월3일 반차")
        self.assertEqual((m.group(1), m.group(2), m.group(3)), ("12", "3", "반차"))
        self.assertEqual(wh.LEAVE_RE.search("12월 4일 반반차").group(3), "반반차")


class FakeJira:
    """measure 가 부르는 call, changelog 만 흉내 내는 스텁"""

    def __init__(self, issues):
        self.issues = issues

    def call(self, path):
        key = path.split("/issue/")[1].split("?")[0]
        if key not in self.issues:
            raise urllib.error.HTTPError(path, 404, "Not Found", None, None)
        return {"fields": self.issues[key]["fields"]}

    def changelog(self, key):
        return self.issues[key]["changes"]


def issue(timespent, changes):
    """가짜 티켓 하나"""
    return {"fields": {"summary": "s", "status": {"name": "개발완료"},
                       "created": "2026-11-30T09:00:00.000+0900", "timespent": timespent}, "changes": changes}


FULL_DAY = [(kst(2026, 12, 1, 9), "Backlog", "개발중"), (kst(2026, 12, 2, 0), "개발중", "개발완료")]


class Measure(unittest.TestCase):
    def run_one(self, data, leave=None):
        jira = FakeJira({"HDIT-1": data})
        return wh.measure(jira, "HDIT-1", set(), leave or {}, kst(2026, 12, 9))

    def test_worklog_wins(self):
        r = self.run_one(issue(3600, FULL_DAY))
        self.assertEqual((r["source"], r["hours"], r["changelog_h"]), ("worklog", 1.0, 8.0))

    def test_changelog_when_no_worklog(self):
        self.assertEqual(self.run_one(issue(None, FULL_DAY))["source"], "changelog")

    def test_leave_caps_day(self):
        self.assertEqual(self.run_one(issue(None, FULL_DAY), {dt.date(2026, 12, 1): 4.0})["hours"], 4.0)
        self.assertEqual(self.run_one(issue(None, FULL_DAY), {dt.date(2026, 12, 1): 0.0})["source"], "unmeasured")

    def test_unmeasured(self):
        r = self.run_one(issue(None, [(kst(2026, 12, 1, 9), "Backlog", "개발완료")]))
        self.assertEqual((r["source"], r["hours"]), ("unmeasured", 0))

    def test_error_row_keeps_others(self):
        jira = FakeJira({"HDIT-1": issue(None, FULL_DAY)})
        rows = wh.measure_all(jira, ["HDIT-404", "HDIT-1"], set(), {}, kst(2026, 12, 9))
        self.assertEqual([r["source"] for r in rows], ["error", "changelog"])
        self.assertIn("404", rows[0]["error"])

    def test_timeout_becomes_error_row(self):
        class Slow(FakeJira):
            def call(self, path):
                raise TimeoutError("timed out")
        rows = wh.measure_all(Slow({}), ["HDIT-1"], set(), {}, kst(2026, 12, 9))
        self.assertEqual((rows[0]["source"], rows[0]["error"]), ("error", "timed out"))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *sys.argv[1:]])
