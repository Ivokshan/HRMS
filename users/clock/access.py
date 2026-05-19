from app.access import get_visible_user_ids


def filter_clock_queryset(queryset, user):
    visible_user_ids = get_visible_user_ids(user)
    if visible_user_ids is None:
        return queryset
    return queryset.filter(user_id__in=visible_user_ids)
