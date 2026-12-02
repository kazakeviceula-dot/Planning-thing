import unittest
import os
import tempfile
from datetime import datetime, timedelta
from models import Test, StudyManager


def day(offset):
    return (datetime.now().date() + timedelta(days=offset)).strftime("%Y-%m-%d")


# PRINT HELPER: lists every slot a subject was given, as "date hour:00" (index + 7 = clock hour)
def where(manager, subject):
    found = []
    for d in sorted(manager.days_dict):
        for idx, slot in enumerate(manager.days_dict[d]):
            if slot == subject:
                found.append(f"{d} {idx + 7:02d}:00")
    return found


class TestPlanner(unittest.TestCase):

    def setUp(self):
        # fresh manager before every test
        self.m = StudyManager()
        print()  # blank line between the tests in the output

    # T-01 Normal allocation
    def test_T01_normal_allocation(self):
        t = Test("Math HL", day(5), ["Derivatives", "Integration"], 3)
        self.m.add_test(t)
        print(f"[T-01] added test: {t.subject}, due {t.due_date_str}, hours_required = {t.hours_required}")
        self.m.ensure_date_range_for_tests()
        warnings = self.m.distribute_study()
        print(f"[T-01] warnings after distribute_study(): {warnings}")
        print(f"[T-01] Math HL slots: {where(self.m, 'Math HL')}")
        print(f"[T-01] today's row ({day(0)}): {self.m.days_dict[day(0)]}")

        self.assertEqual(warnings, [])
        count = 0
        for d, slots in self.m.days_dict.items():
            n = slots.count("Math HL")
            count += n
            if d >= day(5):  # nothing on/after the due date
                self.assertEqual(n, 0)
        print(f"[T-01] total Math HL slots = {count} (expected 2), none on/after {day(5)}")
        self.assertEqual(count, 2)

    # T-02 Activity blocking
    def test_T02_activity_blocking(self):
        print(f"[T-02] today before add_activity: {self.m.days_dict.get(day(0), 'day does not exist yet')}")
        self.m.add_activity(day(0), 14, 16)
        print(f"[T-02] today after add_activity(14, 16): {self.m.days_dict[day(0)]}")
        self.assertEqual(self.m.days_dict[day(0)][7], 1)
        self.assertEqual(self.m.days_dict[day(0)][8], 1)

        self.m.add_test(Test("Math HL", day(3), ["A", "B", "C"], 9))
        self.m.ensure_date_range_for_tests()
        self.m.distribute_study()
        print(f"[T-02] today after distribute_study(): {self.m.days_dict[day(0)]}")
        self.assertEqual(self.m.days_dict[day(0)][7], 1)  # still blocked
        self.assertEqual(self.m.days_dict[day(0)][8], 1)
        print("[T-02] slots 7 (14:00) and 8 (15:00) are still 1 -> blocked time was not overwritten")

    # T-03 Schedule overflow
    def test_T03_overflow(self):
        topics = [f"Topic{i}" for i in range(10)]
        t = Test("Computer Science A3 Networks", day(1), topics, 9)
        self.m.add_test(t)
        print(f"[T-03] hours_required = {t.hours_required}, due {t.due_date_str} (only today is available)")
        self.m.ensure_date_range_for_tests()
        warnings = self.m.distribute_study()  # must not crash
        print(f"[T-03] overflow_warnings: {warnings}")

        self.assertEqual(len(warnings), 1)
        self.assertIn("Schedule Overflow", warnings[0])
        self.assertIn("more slot(s)", warnings[0])  # exact number depends on the time of day

    # T-04 Data persistence
    def test_T04_persistence(self):
        self.m.add_test(Test("Math HL", day(5), ["A", "B"], 3))
        self.m.add_test(Test("English", day(7), ["X"], 5))
        self.m.add_activity(day(1), 17, 19)
        self.m.ensure_date_range_for_tests()
        self.m.distribute_study()
        print(f"[T-04] before saving: tests = {[t.subject for t in self.m.all_tests]}, days = {len(self.m.days_dict)}")

        path = os.path.join(tempfile.gettempdir(), "test_schedule.json")
        self.m.save_to_json(path)
        print(f"[T-04] saved to {path}")

        loaded = StudyManager()
        loaded.load_from_json(path)
        os.remove(path)
        print(f"[T-04] after loading: tests = {[t.subject for t in loaded.all_tests]}, days = {len(loaded.days_dict)}")

        self.assertEqual([t.subject for t in loaded.all_tests],
                         [t.subject for t in self.m.all_tests])
        self.assertEqual(loaded.days_dict, self.m.days_dict)
        print("[T-04] loaded tests and days_dict are identical to the saved ones")

    # T-05 Topic completion
    def test_T05_topic_completion(self):
        t = Test("Math HL", day(5), ["Derivatives", "Integration"], 3)
        self.m.add_test(t)
        print(f"[T-05] hours_required before toggle_topic: {t.hours_required}")
        self.assertEqual(t.hours_required, 2)

        t.toggle_topic("Derivatives")
        print(f"[T-05] hours_required after toggle_topic('Derivatives'): {t.hours_required}")
        self.assertEqual(t.hours_required, 1)

        self.m.ensure_date_range_for_tests()
        self.m.distribute_study()
        total = sum(s.count("Math HL") for s in self.m.days_dict.values())
        print(f"[T-05] Math HL slots after regenerating: {total} (expected 1)")
        self.assertEqual(total, 1)  # excess slot freed

    # T-06 No study in hours that have already passed
    def test_T06_no_past_hours(self):
        now = datetime.now()
        print(f"[T-06] current time: {now.strftime('%H:%M')} -> hours up to index {now.hour - 7} have passed")
        self.m.add_test(Test("Math HL", day(3), ["A", "B", "C"], 9))
        self.m.ensure_date_range_for_tests()
        self.m.distribute_study()

        today_slots = self.m.days_dict[day(0)]
        print(f"[T-06] today after distribute_study(): {today_slots}")
        for idx in range(len(today_slots)):
            if idx + 7 <= now.hour:  # this hour has already started
                self.assertEqual(today_slots[idx], 0)
        print("[T-06] every hour that has already started is still 0 (free) -> nothing scheduled in the past")

    # T-07 A test that is due today (or already past) is ignored, no false overflow warning
    def test_T07_expired_test_ignored(self):
        self.m.add_test(Test("Old test", day(0), ["A", "B"], 5))
        self.m.ensure_date_range_for_tests()
        warnings = self.m.distribute_study()
        total = sum(s.count("Old test") for s in self.m.days_dict.values())
        print(f"[T-07] test due today -> warnings: {warnings}, slots given: {total}")
        self.assertEqual(warnings, [])
        self.assertEqual(total, 0)

    # T-08 Damaged save file does not crash the program
    def test_T08_corrupt_file(self):
        path = os.path.join(tempfile.gettempdir(), "bad_schedule.json")
        with open(path, "w") as f:
            f.write("{ this is not valid json")
        print("[T-08] wrote a damaged schedule file, loading it now...")
        self.m.load_from_json(path)
        os.remove(path)
        print(f"[T-08] program did not crash: tests = {self.m.all_tests}, calendar days rebuilt = {len(self.m.days_dict)}")
        self.assertEqual(self.m.all_tests, [])
        self.assertIn(day(0), self.m.days_dict)  # calendar was still rebuilt

    # Input validation (model-level)
    def test_invalid_date_format(self):
        print("[Validation] creating Test with date '2026/04/15'...")
        with self.assertRaises(ValueError):
            Test("Math", "2026/04/15", ["A"], 5)
        print("[Validation] ValueError was raised as expected")


if __name__ == "__main__":
    unittest.main(verbosity=2)
