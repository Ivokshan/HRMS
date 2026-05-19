from django.db.models import Q
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import IsAuthenticated

from .models import CustomUser


AUTHENTICATION_CLASSES = [TokenAuthentication]
PERMISSION_CLASSES = [IsAuthenticated]

ROLE_LABELS = {
    1: "employee",
    2: "tech lead",
    3: "manager",
    4: "hr",
    5: "cto",
}


def get_role_name(user):
    return ROLE_LABELS.get(getattr(user, "role_id", None), "unknown")


def is_hr(user):
    return getattr(user, "role_id", None) == 4


def is_cto(user):
    return getattr(user, "role_id", None) == 5


def get_reporting_chain(user):
    chain = []
    seen_user_ids = set()
    current = getattr(user, "reports_to", None)

    if current is None and getattr(user, "tech_lead_id", None):
        current = getattr(user, "tech_lead", None)
    elif current is None:
        current = getattr(user, "manager", None)

    while current is not None and current.id not in seen_user_ids:
        chain.append(current)
        seen_user_ids.add(current.id)

        next_user = getattr(current, "reports_to", None)
        if next_user is None and getattr(current, "tech_lead_id", None):
            next_user = getattr(current, "tech_lead", None)
        elif next_user is None:
            next_user = getattr(current, "manager", None)

        current = next_user

    return chain


def format_user_with_role(user):
    role = getattr(getattr(user, "role", None), "designation", "Unknown")
    return f"{user.username} ({role})"


def get_descendant_user_ids(user):
    descendant_ids = set()
    pending_parent_ids = [user.id]

    while pending_parent_ids:
        child_ids = list(
            CustomUser.objects.filter(
                Q(reports_to_id__in=pending_parent_ids)
                | Q(manager_id__in=pending_parent_ids)
                | Q(tech_lead_id__in=pending_parent_ids)
            )
            .exclude(id__in=descendant_ids)
            .values_list("id", flat=True)
            .distinct()
        )

        if not child_ids:
            break

        descendant_ids.update(child_ids)
        pending_parent_ids = child_ids

    descendant_ids.discard(user.id)
    return list(descendant_ids)


def get_visible_user_ids(user):
    if is_hr(user) or is_cto(user):
        return None

    visible_user_ids = {user.id}
    pending_parent_ids = [user.id]

    while pending_parent_ids:
        child_ids = list(
            CustomUser.objects.filter(
                Q(reports_to_id__in=pending_parent_ids)
                | Q(manager_id__in=pending_parent_ids)
                | Q(tech_lead_id__in=pending_parent_ids)
            )
            .exclude(id__in=visible_user_ids)
            .values_list("id", flat=True)
            .distinct()
        )

        if not child_ids:
            break

        visible_user_ids.update(child_ids)
        pending_parent_ids = child_ids

    return list(visible_user_ids)


def filter_user_queryset(queryset, user):
    visible_user_ids = get_visible_user_ids(user)
    if visible_user_ids is None:
        return queryset
    return queryset.filter(id__in=visible_user_ids)


def can_post_to_endpoint(user, access_key):
    allowed = {
        "usercreate": is_hr(user),
        "clock": True,
    }
    return allowed.get(access_key, False)


def can_write_endpoint(user, access_key):
    return can_post_to_endpoint(user, access_key)


def can_get_endpoint(user, access_key):
    if access_key == "usercreate":
        return True
    if access_key == "clock":
        return True
    return False


def get_allowed_actions(user):
    return {
        "can_get_user_data": can_get_endpoint(user, "usercreate"),
        "can_create_user": can_post_to_endpoint(user, "usercreate"),
        "can_update_user": can_write_endpoint(user, "usercreate"),
        "can_delete_user": can_write_endpoint(user, "usercreate"),
        "can_get_clock": can_get_endpoint(user, "clock"),
        "can_post_clock": can_post_to_endpoint(user, "clock"),
    }
