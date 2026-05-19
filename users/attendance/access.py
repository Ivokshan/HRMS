from app.access import get_visible_user_ids, is_cto, is_hr


def can_manage_holidays(user):
    return is_hr(user)


def can_request_leave(user):
    return bool(getattr(user, "is_authenticated", False))


def can_view_leave_requests(user):
    return bool(getattr(user, "is_authenticated", False))


def filter_leave_queryset(queryset, user):
    if is_hr(user) or is_cto(user):
        return queryset

    visible_user_ids = get_visible_user_ids(user)
    return queryset.filter(user_id__in=visible_user_ids)


def filter_calendar_user_queryset(queryset, user):
    visible_user_ids = get_visible_user_ids(user)
    if visible_user_ids is None:
        return queryset
    return queryset.filter(id__in=visible_user_ids)
