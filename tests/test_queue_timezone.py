import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from servicos import anti_spam_controller as ctrl
from servicos import fila_mensagens as fila

class QueueTimezone(unittest.TestCase):
    def test_next_morning(self):
        c = ctrl.AntiSpamController("test")
        with patch.object(ctrl, "datetime", wraps=datetime) as clock, patch.object(c, "_fetch_limits", return_value={"total_sent":0,"total_failed":0}), patch.multiple(ctrl, BUSINESS_START=8, BUSINESS_END=19, OUTSIDE_HOURS_ACTION="reequeue"):
            clock.now.return_value = datetime(2026,12,5,19,59,tzinfo=ctrl.TZ_BRASIL)
            self.assertEqual(c.can_send_now(), (False,"reequeue:2026-12-06T11:00:00+00:00"))

    def test_persist_utc(self):
        with patch.object(fila, "_anti_spam") as controller, patch.object(fila, "_db_reequeue_item", return_value=True) as persist:
            controller.can_send_now.return_value = (False,"reequeue:2026-12-06T08:00:00-03:00")
            fila._check_anti_spam_and_sleep(1, '5548999999999', {})
            persist.assert_called_once_with(1, datetime(2026,12,6,11))
