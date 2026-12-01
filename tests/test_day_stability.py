"""Re-runs must be safe ACROSS DAYS: proposal keys may not depend on today's date."""
import datetime
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock as umock

from operators import bellhaven as op
from ownership_sync import apply as applier
from ownership_sync import pipeline
from ownership_sync.store import Store
from tests.helpers import locations, mock, snapshot_accounts, snapshot_contacts, start_mock


class DayStability(unittest.TestCase):
    def keys(self):
        return [p.key for p in pipeline.generate(op, snapshot_accounts(), locations(), None, snapshot_contacts())[1]]

    def test_keys_are_identical_on_a_different_day(self):
        today = self.keys()

        class Tomorrow(datetime.date):
            @classmethod
            def today(cls):
                return datetime.date(2031, 7, 4)

        with umock.patch.object(pipeline.datetime, "date", Tomorrow):
            self.assertEqual(today, self.keys())

    def test_no_stored_write_contains_a_literal_date(self):
        for p in pipeline.generate(op, snapshot_accounts(), locations(), None, snapshot_contacts())[1]:
            for a in p.actions:
                self.assertFalse(re.search(r"\d{4}-\d{2}-\d{2}", str(a)), f"{p.type}: date baked into a write")


class DateIsFilledInAtWriteTime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.crm = start_mock(4015)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_crm_note_gets_the_real_date_and_no_placeholder(self):
        mock.reset()
        store = Store(Path(tempfile.mkdtemp()) / "d.db")
        pipeline.run(op, self.crm, store, locations())
        row = next(r for r in store.list(status="pending") if r["type"] == "stale")
        status, _ = applier.apply(row, self.crm, store)
        self.assertEqual(status, "applied")
        note = self.crm.get_account(row["actions"][0]["account_id"])["note"]
        self.assertIn(datetime.date.today().isoformat(), note)
        self.assertNotIn("{today}", note)


if __name__ == "__main__":
    unittest.main()
