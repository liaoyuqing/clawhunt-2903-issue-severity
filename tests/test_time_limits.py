"""时限换算与工作时段推进测试。"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta

from tests.support import POLICY, lib

CALENDAR = POLICY["business_calendar"]


def moment(text: str) -> datetime:
    return lib.parse_moment(text)


class MinutesOfTest(unittest.TestCase):
    def test_unit_conversion(self):
        cases = [
            ({"value": 15, "unit": "minute"}, 15),
            ({"value": 4, "unit": "hour"}, 240),
            ({"value": 4, "unit": "business_hour"}, 240),
            ({"value": 1, "unit": "business_day"}, 480),
        ]
        for limit, expected in cases:
            self.assertEqual(lib.minutes_of(limit), expected)

    def test_invalid_unit_and_value(self):
        with self.assertRaises(lib.PolicyError) as ctx:
            lib.minutes_of({"value": 1, "unit": "week"})
        self.assertEqual(ctx.exception.code, "time.unit")
        with self.assertRaises(lib.PolicyError) as ctx:
            lib.minutes_of({"value": -1, "unit": "hour"})
        self.assertEqual(ctx.exception.code, "time.value")

    def test_label_fallback(self):
        self.assertEqual(lib.limit_label({"value": 15, "unit": "minute"}), "15分钟")
        self.assertEqual(lib.limit_label({"value": 1, "unit": "business_day"}), "1个工作日")
        self.assertEqual(lib.limit_label({"value": 4, "unit": "business_hour", "label": "4 个工作小时"}), "4 个工作小时")


class BusinessClockTest(unittest.TestCase):
    def test_friday_afternoon_crosses_weekend(self):
        start = moment("2026-12-11T16:40:00+08:00")  # 周五
        self.assertEqual(lib.add_business_minutes(start, 80, CALENDAR), moment("2026-12-11T18:00:00+08:00"))
        self.assertEqual(lib.add_business_minutes(start, 90, CALENDAR), moment("2026-12-14T09:10:00+08:00"))
        self.assertEqual(lib.add_business_minutes(start, 480, CALENDAR), moment("2026-12-14T16:40:00+08:00"))

    def test_lunch_break_is_skipped(self):
        start = moment("2026-12-14T11:50:00+08:00")
        self.assertEqual(lib.add_business_minutes(start, 20, CALENDAR), moment("2026-12-14T13:10:00+08:00"))

    def test_after_hours_moves_to_next_morning(self):
        start = moment("2026-12-14T17:50:00+08:00")
        self.assertEqual(lib.add_business_minutes(start, 20, CALENDAR), moment("2026-12-15T09:10:00+08:00"))

    def test_weekend_start_moves_to_monday(self):
        start = moment("2026-12-12T10:00:00+08:00")  # 周六
        self.assertEqual(lib.add_business_minutes(start, 60, CALENDAR), moment("2026-12-14T10:00:00+08:00"))

    def test_exact_window_end(self):
        start = moment("2026-12-14T09:00:00+08:00")
        self.assertEqual(lib.add_business_minutes(start, 180, CALENDAR), moment("2026-12-14T12:00:00+08:00"))

    def test_zero_minutes_keeps_moment(self):
        start = moment("2026-12-14T09:00:00+08:00")
        self.assertEqual(lib.add_business_minutes(start, 0, CALENDAR), start)

    def test_negative_minutes_rejected(self):
        with self.assertRaises(lib.PolicyError) as ctx:
            lib.add_business_minutes(moment("2026-12-14T09:00:00+08:00"), -5, CALENDAR)
        self.assertEqual(ctx.exception.code, "time.negative")


class DeadlineTest(unittest.TestCase):
    def test_calendar_deadline_is_linear(self):
        start = moment("2026-12-14T09:10:00+08:00")
        policy_level = lib.level_by_id(POLICY, "P0")
        self.assertEqual(lib.deadline_for(start, policy_level["response"], CALENDAR), start + timedelta(minutes=15))

    def test_business_deadline_uses_working_windows(self):
        start = moment("2026-12-11T16:40:00+08:00")
        level = lib.level_by_id(POLICY, "P1")
        self.assertEqual(lib.deadline_for(start, level["restore"], CALENDAR), moment("2026-12-14T16:40:00+08:00"))

    def test_parse_moment_defaults_to_shanghai(self):
        self.assertEqual(moment("2026-12-14T09:10:00").utcoffset(), timedelta(hours=8))


class MonotonicTest(unittest.TestCase):
    def test_response_and_restore_increase_with_severity(self):
        responses = [lib.minutes_of(level["response"]) for level in POLICY["levels"]]
        restores = [lib.minutes_of(level["restore"]) for level in POLICY["levels"]]
        self.assertEqual(responses, sorted(responses))
        self.assertEqual(restores, sorted(restores))
        self.assertEqual(len(set(responses)), 4)
        self.assertEqual(len(set(restores)), 4)
        for level in POLICY["levels"]:
            self.assertGreater(lib.minutes_of(level["restore"]), lib.minutes_of(level["response"]))

    def test_notify_deadline_never_later_than_response(self):
        for level in POLICY["levels"]:
            self.assertLessEqual(level["notify"]["within_minutes"], lib.minutes_of(level["response"]))


if __name__ == "__main__":
    unittest.main()
