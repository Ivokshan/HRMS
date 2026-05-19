from datetime import time

from django.db import models
from django.utils import timezone

from clock.utils import get_office_today, to_office_time


class ClockEntry(models.Model):
    OFFICE_START_TIME = time(hour=9, minute=30)
    user = models.ForeignKey(
        "app.CustomUser",
        on_delete=models.CASCADE,
        related_name="clock_entries",
    )
    work_date = models.DateField(default=get_office_today)
    clock_in_at = models.DateTimeField()
    clock_out_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-clock_in_at"]
        db_table = "users_clockentry"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "work_date"],
                name="unique_clock_entry_per_user_per_day",
            )
        ]

    def __str__(self):
        return f"{self.user.username} | {self.work_date}"

    def duration(self):
        end_time = self.clock_out_at or timezone.now()
        return max(end_time - self.clock_in_at, timezone.timedelta())

    def is_absent(self):
        today = get_office_today()

        if self.clock_out_at is None:
            return self.work_date < today

        return self.duration().total_seconds() < 8 * 60 * 60

    def is_active(self):
        return self.clock_out_at is None and self.work_date == get_office_today()

    def is_late(self):
        local_clock_in = to_office_time(self.clock_in_at)
        return local_clock_in.time().replace(second=0, microsecond=0) > self.OFFICE_START_TIME

    def arrival_status(self):
        return "late" if self.is_late() else "on_time"

    def attendance(self):
        return "absent" if self.is_absent() else "present"
