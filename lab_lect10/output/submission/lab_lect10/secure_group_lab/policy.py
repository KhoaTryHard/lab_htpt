"""Thuộc tính role và thời gian chỉ lấy từ nguồn tin cậy phía server."""

from datetime import datetime, time, timedelta, timezone

SAIGON = timezone(timedelta(hours=7))


class Policy:
    def __init__(self, demo_time=None):
        self.demo_time = time.fromisoformat(demo_time) if demo_time else None

    def now(self):
        return self.demo_time or datetime.now(SAIGON).time()

    def evaluate(self, active, role, action, now=None):
        now = now if now is not None else self.now()
        if not active:
            return False, "NOT_MEMBER"
        if role != "Publisher":
            return False, "ROLE_DENIED"
        if action != "MULTICAST":
            return False, "ACTION_DENIED"
        if not time(8) <= now <= time(18):
            return False, "TIME_DENIED"
        return True, "ALLOW"
