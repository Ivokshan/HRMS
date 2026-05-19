from django.utils import timezone
from rest_framework import serializers

from clock.models import ClockEntry
from clock.utils import get_office_today


class ClockEntryGetSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(source="user.id", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    role = serializers.CharField(source="user.role.designation", read_only=True)
    date = serializers.DateField(source="work_date", read_only=True)
    clock_in = serializers.DateTimeField(source="clock_in_at", read_only=True)
    clock_out = serializers.DateTimeField(source="clock_out_at", read_only=True)
    duration = serializers.SerializerMethodField()
    attendance = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()

    class Meta:
        model = ClockEntry
        fields = [
            "id",
            "user_id",
            "username",
            "role",
            "date",
            "clock_in",
            "clock_out",
            "duration",
            "attendance",
            "status",
        ]

    def get_duration(self, obj):
        total_minutes = max(int(obj.duration().total_seconds() // 60), 0)
        rounded_hours = (total_minutes // 30) / 2

        if rounded_hours.is_integer():
            return int(rounded_hours)
        return rounded_hours

    def get_attendance(self, obj):
        return obj.attendance()

    def get_status(self, obj):
        return obj.arrival_status()


class ClockActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["clock_in", "clock_out"])

    def validate(self, data):
        user = self.context["user"]
        today = get_office_today()

        active_entry = ClockEntry.objects.filter(
            user=user,
            work_date=today,
            clock_out_at__isnull=True,
        ).order_by("-clock_in_at").first()
        existing_entry_today = ClockEntry.objects.filter(
            user=user,
            work_date=today,
        ).order_by("-clock_in_at").first()

        if data["action"] == "clock_in":
            if active_entry is not None:
                raise serializers.ValidationError(
                    "You are already clocked in. Please clock out before clocking in again."
                )

            if existing_entry_today is not None:
                raise serializers.ValidationError(
                    "You have already used your clock-in for today."
                )

        if data["action"] == "clock_out" and active_entry is None:
            raise serializers.ValidationError(
                "You do not have an active clock-in record to clock out from."
            )

        data["active_entry"] = active_entry
        return data

    def save(self):
        user = self.context["user"]
        action = self.validated_data["action"]
        now = timezone.now()

        if action == "clock_in":
            return ClockEntry.objects.create(
                user=user,
                work_date=get_office_today(),
                clock_in_at=now,
            )

        entry = self.validated_data["active_entry"]
        entry.clock_out_at = now
        entry.save(update_fields=["clock_out_at"])
        return entry
