from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone


def get_office_timezone():
    return ZoneInfo(getattr(settings, "CLOCK_TIME_ZONE", settings.TIME_ZONE))


def get_office_today():
    return timezone.localdate(timezone=get_office_timezone())


def to_office_time(value):
    return timezone.localtime(value, get_office_timezone())
