import unittest
from datetime import datetime
from scripts.should_refresh import edition_is_current, edition_window

def utc(value):
    return datetime.fromisoformat(value + "+00:00")

class EditionTests(unittest.TestCase):
    def test_winter_atlantic_boundaries(self):
        self.assertIsNone(edition_window(utc("2026-12-04T11:59:00")))
        self.assertEqual(edition_window(utc("2026-12-04T12:07:00")), utc("2026-12-04T12:00:00"))
        self.assertEqual(edition_window(utc("2026-12-04T22:59:00")), utc("2026-12-04T12:00:00"))
        self.assertEqual(edition_window(utc("2026-12-04T23:07:00")), utc("2026-12-04T23:00:00"))
        self.assertIsNone(edition_window(utc("2026-12-05T04:00:00")))

    def test_summer_atlantic_boundaries(self):
        self.assertIsNone(edition_window(utc("2027-06-04T10:59:00")))
        self.assertEqual(edition_window(utc("2027-06-04T11:07:00")), utc("2027-06-04T11:00:00"))
        self.assertEqual(edition_window(utc("2027-06-04T22:07:00")), utc("2027-06-04T22:00:00"))

    def test_morning_does_not_suppress_evening(self):
        now = utc("2026-12-04T23:20:00")
        edition = {"updated_at": "2026-12-04T12:10:00Z", "edition_status": "live"}
        self.assertFalse(edition_is_current(edition, edition_window(now), now))

    def test_partial_with_no_audio_still_counts(self):
        now = utc("2026-12-05T00:10:00")
        edition = {"updated_at": "2026-12-04T23:09:00Z", "edition_status": "partial", "audio_status": "unavailable"}
        self.assertTrue(edition_is_current(edition, edition_window(now), now))

    def test_future_and_starter_editions_do_not_count(self):
        now = utc("2026-12-04T12:20:00")
        for stamp, state in [("2026-12-04T12:30:00Z", "live"), ("2026-12-04T12:10:00Z", "starter")]:
            self.assertFalse(edition_is_current({"updated_at": stamp, "edition_status": state}, edition_window(now), now))
