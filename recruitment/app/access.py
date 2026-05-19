from django.db.models import Q
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import IsAuthenticated

from app.models import RecruitmentUser


AUTHENTICATION_CLASSES = [TokenAuthentication]
PERMISSION_CLASSES = [IsAuthenticated]


def is_hr(user):
    return getattr(user, "role_id", None) == 4


def is_cto(user):
    return getattr(user, "role_id", None) == 5


def is_manager(user):
    return getattr(user, "role_id", None) == 3


def is_tech_lead(user):
    return getattr(user, "role_id", None) == 2


def is_employee(user):
    return getattr(user, "role_id", None) == 1


def get_visible_user_ids(user):
    if is_hr(user) or is_cto(user):
        return None

    visible_user_ids = {user.id}
    pending_parent_ids = [user.id]

    while pending_parent_ids:
        child_ids = list(
            RecruitmentUser.objects.filter(
                Q(reports_to_id__in=pending_parent_ids)
                | Q(manager_id__in=pending_parent_ids)
                | Q(tech_lead_id__in=pending_parent_ids)
            )
            .exclude(id__in=visible_user_ids)
            .values_list("id", flat=True)
        )

        if not child_ids:
            break

        visible_user_ids.update(child_ids)
        pending_parent_ids = child_ids

    return list(visible_user_ids)


def can_view_reference_data(user):
    return is_manager(user) or is_hr(user) or is_cto(user)


def can_post_to_endpoint(user, access_key):
    allowed = {
        "staffrequest": is_manager(user),
        "sourceandscreen": is_hr(user),
        "screening": is_hr(user),
        "feedback": is_manager(user),
        "recruitment": is_hr(user),
        "ctoapproval": is_cto(user),
        "reference": False,
    }
    return allowed.get(access_key, False)


def can_write_endpoint(user, access_key):
    if access_key == "reference":
        return is_hr(user) or is_cto(user)
    return can_post_to_endpoint(user, access_key)


def can_get_endpoint(user, access_key):
    if access_key == "reference":
        return can_view_reference_data(user)

    if is_hr(user) or is_cto(user):
        return True

    if access_key in ["sourceandscreen", "screening", "feedback", "recruitment"]:
        return is_manager(user) or is_tech_lead(user) or is_employee(user)

    if access_key == "staffrequest":
        return is_manager(user)

    if access_key == "ctoapproval":
        return is_manager(user) or is_cto(user)

    return False


def get_visible_candidate_ids(user):
    visible_user_ids = get_visible_user_ids(user)
    if visible_user_ids is None:
        return None

    return list(
        RecruitmentUser.objects.filter(
            id__in=visible_user_ids,
            candidate__isnull=False,
        ).values_list("candidate_id", flat=True)
    )


def filter_staff_request_queryset(queryset, user):
    if is_hr(user) or is_cto(user):
        return queryset
    if is_manager(user):
        return queryset.filter(user=user)
    return queryset.none()


def filter_source_screen_queryset(queryset, user):
    if is_hr(user) or is_cto(user):
        return queryset

    if is_manager(user):
        return queryset.filter(job_id__user=user)

    visible_candidate_ids = get_visible_candidate_ids(user)
    return queryset.filter(id__in=visible_candidate_ids)


def filter_screening_queryset(queryset, user):
    if is_hr(user) or is_cto(user):
        return queryset

    if is_manager(user):
        return queryset.filter(source_screen__job_id__user=user)

    visible_candidate_ids = get_visible_candidate_ids(user)
    return queryset.filter(source_screen_id__in=visible_candidate_ids)


def filter_feedback_queryset(queryset, user):
    if is_hr(user) or is_cto(user):
        return queryset

    if is_manager(user):
        return queryset.filter(candidate__job_id__user=user)

    visible_candidate_ids = get_visible_candidate_ids(user)
    return queryset.filter(candidate_id__in=visible_candidate_ids)


def filter_recruitment_queryset(queryset, user):
    if is_hr(user) or is_cto(user):
        return queryset

    if is_manager(user):
        return queryset.filter(candidate__job_id__user=user)

    visible_candidate_ids = get_visible_candidate_ids(user)
    return queryset.filter(candidate_id__in=visible_candidate_ids)


def filter_cto_approval_queryset(queryset, user):
    if is_cto(user):
        return queryset
    if is_manager(user):
        return queryset.filter(user=user)
    return queryset.none()
