from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.views import APIView
from .api_utils import (
    build_error_response,
    build_forbidden_response,
    build_success_response,
    get_lookup_value,
)
from .access import (
    AUTHENTICATION_CLASSES,
    PERMISSION_CLASSES,
    can_get_endpoint,
    can_post_to_endpoint,
    can_write_endpoint,
    filter_cto_approval_queryset,
    filter_feedback_queryset,
    filter_recruitment_queryset,
    filter_screening_queryset,
    filter_source_screen_queryset,
    filter_staff_request_queryset,
)
from .services.offer_letter_pdf import generate_offer_letter_pdf
from .serializers import StaffRequestSerializer, StaffRequestGetSerializer, SourceAndScreenSerializer, SourceAndScreenGetSerializer, ScreeningSerializer, ScreeningGetSerializer
from .serializers import TeamTypeGetSerializer, RoleGetSerializer, EmployeeTypeRecGetSerializer, PriorityGetSerializer, ScreeningStatusGetSerializer, FeedbackSerializer, FeedbackGetSerializer, RecruitmentDetailsSerializer, RecruitmentDetailsGetSerializer, TeamTypeSerializer, SourceSerializer
from .serializers import OfferLetterGenerateSerializer
from .serializers import SourceGetSerializer, CtoApprovalSerializer, CtoApprovalGetSerializer
from .serializers import RoleSerializer, EmployeeTypeRecSerializer, PrioritySerializer, ScreeningStatusSerializer
from .models import StaffRequest, SourceAndScreen, RecruitmentDetails, TeamType, Source, Screening, Feedback, Role, EmployeeTypeRec, Priority, ScreeningStatus


def require_write_access(request, access_key, action_label):
    if not can_write_endpoint(request.user, access_key):
        return build_forbidden_response(
            f"You do not have permission to {action_label}"
        )
    return None

class StaffRequestView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def post(self, request):
        StaffRequest.delete_expired_closed_requests()

        if not can_post_to_endpoint(request.user, "staffrequest"):
            return build_forbidden_response(
                "You do not have permission to create staff requests"
            )

        serializer = StaffRequestSerializer(data=request.data, context={"request": request})

        if serializer.is_valid():
            serializer.save()
            return build_success_response("Staff request created successfully")

        return build_error_response(serializer.errors)

    def get(self, request):
        StaffRequest.delete_expired_closed_requests()

        if not can_get_endpoint(request.user, "staffrequest"):
            return build_forbidden_response(
                "You do not have permission to view staff requests"
            )

        staff_requests = StaffRequest.objects.select_related("team_type", "employee_type", "user").all()
        staff_requests = filter_staff_request_queryset(staff_requests, request.user)

        record_id = request.query_params.get("id")
        job_id = request.query_params.get("job_id")
        job_status = request.query_params.get("job_status")

        if record_id:
            staff_request = get_object_or_404(staff_requests, id=record_id)
            serializer = StaffRequestGetSerializer(staff_request)
            return build_success_response("Staff request fetched successfully", serializer.data)

        if job_id:
            staff_requests = staff_requests.filter(job_id=job_id)

        if job_status:
            staff_requests = staff_requests.filter(job_status=job_status)

        serializer = StaffRequestGetSerializer(staff_requests, many=True)
        return build_success_response("Staff requests fetched successfully", serializer.data)

    def put(self, request):
        StaffRequest.delete_expired_closed_requests()

        queryset = filter_staff_request_queryset(
            StaffRequest.objects.select_related("team_type", "employee_type", "user").all(),
            request.user,
        )
        denied = require_write_access(request, "staffrequest", "update staff requests")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        staff_request = get_object_or_404(queryset, id=record_id)
        serializer = StaffRequestSerializer(staff_request, data=request.data, context={"request": request})
        if serializer.is_valid():
            serializer.save()
            response_serializer = StaffRequestGetSerializer(serializer.instance)
            return build_success_response("Staff request updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def patch(self, request):
        StaffRequest.delete_expired_closed_requests()

        queryset = filter_staff_request_queryset(
            StaffRequest.objects.select_related("team_type", "employee_type", "user").all(),
            request.user,
        )
        denied = require_write_access(request, "staffrequest", "update staff requests")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        staff_request = get_object_or_404(queryset, id=record_id)
        serializer = StaffRequestSerializer(
            staff_request,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        if serializer.is_valid():
            serializer.save()
            response_serializer = StaffRequestGetSerializer(serializer.instance)
            return build_success_response("Staff request updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def delete(self, request):
        StaffRequest.delete_expired_closed_requests()

        queryset = filter_staff_request_queryset(StaffRequest.objects.all(), request.user)
        denied = require_write_access(request, "staffrequest", "delete staff requests")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        staff_request = get_object_or_404(queryset, id=record_id)
        staff_request.delete()
        return build_success_response("Staff request deleted successfully")

class SourceAndScreenView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES
    
    def post(self, request):
        StaffRequest.delete_expired_closed_requests()

        if not can_post_to_endpoint(request.user, "sourceandscreen"):
            return build_forbidden_response(
                "You do not have permission to create sourcing records"
            )

        serializer = SourceAndScreenSerializer(data=request.data)

        if serializer.is_valid():
            serializer.save()
            return build_success_response("Candidate created successfully")

        return build_error_response(serializer.errors)
    
    def get(self, request):
        StaffRequest.delete_expired_closed_requests()

        if not can_get_endpoint(request.user, "sourceandscreen"):
            return build_forbidden_response(
                "You do not have permission to view sourcing records"
            )

        source_screen = SourceAndScreen.objects.select_related("job_id__team_type", "screening_status").all()
        source_screen = filter_source_screen_queryset(source_screen, request.user)

        record_id = request.query_params.get("id")
        job_id = request.query_params.get("job_id")
        screening_status = request.query_params.get("screening_status")
        cto_approval = request.query_params.get("cto_approval")

        if record_id:
            candidate = get_object_or_404(source_screen, id=record_id)
            serializer = SourceAndScreenGetSerializer(candidate)
            return build_success_response("Candidate fetched successfully", serializer.data)

        if job_id:
            source_screen = source_screen.filter(job_id_id=job_id)

        if screening_status:
            source_screen = source_screen.filter(screening_status_id=screening_status)

        if cto_approval:
            source_screen = source_screen.filter(job_id__cto_approval=cto_approval)

        serializer = SourceAndScreenGetSerializer(source_screen, many=True)
        return build_success_response("Candidates fetched successfully", serializer.data)

    def put(self, request):
        queryset = filter_source_screen_queryset(
            SourceAndScreen.objects.select_related("job_id__team_type", "screening_status").all(),
            request.user,
        )
        denied = require_write_access(request, "sourceandscreen", "update sourcing records")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        candidate = get_object_or_404(queryset, id=record_id)
        serializer = SourceAndScreenSerializer(candidate, data=request.data)
        if serializer.is_valid():
            serializer.save()
            response_serializer = SourceAndScreenGetSerializer(serializer.instance)
            return build_success_response("Candidate updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def patch(self, request):
        queryset = filter_source_screen_queryset(
            SourceAndScreen.objects.select_related("job_id__team_type", "screening_status").all(),
            request.user,
        )
        denied = require_write_access(request, "sourceandscreen", "update sourcing records")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        candidate = get_object_or_404(queryset, id=record_id)
        serializer = SourceAndScreenSerializer(candidate, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            response_serializer = SourceAndScreenGetSerializer(serializer.instance)
            return build_success_response("Candidate updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def delete(self, request):
        queryset = filter_source_screen_queryset(SourceAndScreen.objects.all(), request.user)
        denied = require_write_access(request, "sourceandscreen", "delete sourcing records")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        candidate = get_object_or_404(queryset, id=record_id)
        candidate.delete()
        return build_success_response("Candidate deleted successfully")
    
class ScreeningView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def post(self, request):
        if not can_post_to_endpoint(request.user, "screening"):
            return build_forbidden_response(
                "You do not have permission to create screening records"
            )

        serializer = ScreeningSerializer(data=request.data)

        if serializer.is_valid():
            serializer.save()
            return build_success_response("Screening submitted successfully")

        return build_error_response(serializer.errors)

    def get(self, request):
        if not can_get_endpoint(request.user, "screening"):
            return build_forbidden_response(
                "You do not have permission to view screening records"
            )

        screenings = Screening.objects.select_related("source_screen__job_id", "source", "interviewer").all()
        screenings = filter_screening_queryset(screenings, request.user)

        record_id = request.query_params.get("id")
        candidate_id = request.query_params.get("candidate_id")
        job_id = request.query_params.get("job_id")

        if record_id:
            screening = get_object_or_404(screenings, id=record_id)
            serializer = ScreeningGetSerializer(screening)
            return build_success_response("Screening fetched successfully", serializer.data)

        if candidate_id:
            screenings = screenings.filter(source_screen_id=candidate_id)

        if job_id:
            screenings = screenings.filter(source_screen__job_id_id=job_id)

        serializer = ScreeningGetSerializer(screenings, many=True)
        return build_success_response("Screenings fetched successfully", serializer.data)

    def put(self, request):
        queryset = filter_screening_queryset(
            Screening.objects.select_related("source_screen__job_id", "source", "interviewer").all(),
            request.user,
        )
        denied = require_write_access(request, "screening", "update screening records")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        screening = get_object_or_404(queryset, id=record_id)
        serializer = ScreeningSerializer(screening, data=request.data)
        if serializer.is_valid():
            serializer.save()
            response_serializer = ScreeningGetSerializer(serializer.instance)
            return build_success_response("Screening updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def patch(self, request):
        queryset = filter_screening_queryset(
            Screening.objects.select_related("source_screen__job_id", "source", "interviewer").all(),
            request.user,
        )
        denied = require_write_access(request, "screening", "update screening records")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        screening = get_object_or_404(queryset, id=record_id)
        serializer = ScreeningSerializer(screening, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            response_serializer = ScreeningGetSerializer(serializer.instance)
            return build_success_response("Screening updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def delete(self, request):
        queryset = filter_screening_queryset(Screening.objects.all(), request.user)
        denied = require_write_access(request, "screening", "delete screening records")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        screening = get_object_or_404(queryset, id=record_id)
        screening.delete()
        return build_success_response("Screening deleted successfully")
    
class FeedbackView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def post(self, request):
        if not can_post_to_endpoint(request.user, "feedback"):
            return build_forbidden_response(
                "You do not have permission to create feedback records"
            )

        serializer = FeedbackSerializer(data=request.data)

        if serializer.is_valid():
            serializer.save()
            return build_success_response("Feedback submitted successfully")

        return build_error_response(serializer.errors)

    def get(self, request):
        if not can_get_endpoint(request.user, "feedback"):
            return build_forbidden_response(
                "You do not have permission to view feedback records"
            )

        feedbacks = Feedback.objects.select_related("candidate__job_id", "candidate__screening_status").all()
        feedbacks = filter_feedback_queryset(feedbacks, request.user)

        record_id = request.query_params.get("id")
        candidate_id = request.query_params.get("candidate_id")
        job_id = request.query_params.get("job_id")

        if record_id:
            feedback = get_object_or_404(feedbacks, id=record_id)
            serializer = FeedbackGetSerializer(feedback)
            return build_success_response("Feedback fetched successfully", serializer.data)

        if candidate_id:
            feedbacks = feedbacks.filter(candidate_id=candidate_id)

        if job_id:
            feedbacks = feedbacks.filter(candidate__job_id_id=job_id)

        serializer = FeedbackGetSerializer(feedbacks, many=True)
        return build_success_response("Feedback records fetched successfully", serializer.data)

    def put(self, request):
        queryset = filter_feedback_queryset(
            Feedback.objects.select_related("candidate__job_id", "candidate__screening_status").all(),
            request.user,
        )
        denied = require_write_access(request, "feedback", "update feedback records")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        feedback = get_object_or_404(queryset, id=record_id)
        serializer = FeedbackSerializer(feedback, data=request.data)
        if serializer.is_valid():
            serializer.save()
            response_serializer = FeedbackGetSerializer(serializer.instance)
            return build_success_response("Feedback updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def patch(self, request):
        queryset = filter_feedback_queryset(
            Feedback.objects.select_related("candidate__job_id", "candidate__screening_status").all(),
            request.user,
        )
        denied = require_write_access(request, "feedback", "update feedback records")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        feedback = get_object_or_404(queryset, id=record_id)
        serializer = FeedbackSerializer(feedback, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            response_serializer = FeedbackGetSerializer(serializer.instance)
            return build_success_response("Feedback updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def delete(self, request):
        queryset = filter_feedback_queryset(Feedback.objects.all(), request.user)
        denied = require_write_access(request, "feedback", "delete feedback records")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        feedback = get_object_or_404(queryset, id=record_id)
        feedback.delete()
        return build_success_response("Feedback deleted successfully")
    
class RecruitmentDetailsView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def post(self, request):
        if not can_post_to_endpoint(request.user, "recruitment"):
            return build_forbidden_response(
                "You do not have permission to create recruitment records"
            )

        candidate_id = request.data.get("candidate")

        try:
            instance = RecruitmentDetails.objects.get(candidate_id=candidate_id)
            serializer = RecruitmentDetailsSerializer(instance, data=request.data)
        except RecruitmentDetails.DoesNotExist:
            serializer = RecruitmentDetailsSerializer(data=request.data)

        if serializer.is_valid():
            serializer.save()
            return build_success_response("Recruitment details saved successfully")

        return build_error_response(serializer.errors)
    
    def get(self, request):
        if not can_get_endpoint(request.user, "recruitment"):
            return build_forbidden_response(
                "You do not have permission to view recruitment records"
            )

        recruitment = RecruitmentDetails.objects.select_related("candidate__job_id").all()
        recruitment = filter_recruitment_queryset(recruitment, request.user)

        record_id = request.query_params.get("id")
        candidate_id = request.query_params.get("candidate_id")

        if record_id:
            recruitment_detail = get_object_or_404(recruitment, id=record_id)
            serializer = RecruitmentDetailsGetSerializer(recruitment_detail)
            return build_success_response("Recruitment details fetched successfully", serializer.data)

        if candidate_id:
            recruitment = recruitment.filter(candidate_id=candidate_id)

        serializer = RecruitmentDetailsGetSerializer(recruitment, many=True)
        return build_success_response("Recruitment details fetched successfully", serializer.data)

    def put(self, request):
        queryset = filter_recruitment_queryset(
            RecruitmentDetails.objects.select_related("candidate__job_id").all(),
            request.user,
        )
        denied = require_write_access(request, "recruitment", "update recruitment records")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        recruitment_detail = get_object_or_404(queryset, id=record_id)
        serializer = RecruitmentDetailsSerializer(recruitment_detail, data=request.data)
        if serializer.is_valid():
            serializer.save()
            response_serializer = RecruitmentDetailsGetSerializer(serializer.instance, context={"request": request})
            return build_success_response("Recruitment details updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def patch(self, request):
        queryset = filter_recruitment_queryset(
            RecruitmentDetails.objects.select_related("candidate__job_id").all(),
            request.user,
        )
        denied = require_write_access(request, "recruitment", "update recruitment records")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        recruitment_detail = get_object_or_404(queryset, id=record_id)
        serializer = RecruitmentDetailsSerializer(recruitment_detail, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            response_serializer = RecruitmentDetailsGetSerializer(serializer.instance, context={"request": request})
            return build_success_response("Recruitment details updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def delete(self, request):
        queryset = filter_recruitment_queryset(RecruitmentDetails.objects.all(), request.user)
        denied = require_write_access(request, "recruitment", "delete recruitment records")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        recruitment_detail = get_object_or_404(queryset, id=record_id)
        recruitment_detail.delete()
        return build_success_response("Recruitment details deleted successfully")


class OfferLetterGenerateView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def post(self, request):
        if not can_post_to_endpoint(request.user, "recruitment"):
            return build_forbidden_response(
                "You do not have permission to generate offer letters"
            )

        serializer = OfferLetterGenerateSerializer(data=request.data)
        if not serializer.is_valid():
            return build_error_response(serializer.errors)

        candidate = serializer.validated_data["candidate"]
        recruitment_detail, _ = RecruitmentDetails.objects.get_or_create(
            candidate=candidate
        )

        recruitment_detail.offer_letter_position = serializer.validated_data["position"]
        recruitment_detail.offer_letter_amount_per_annum = serializer.validated_data["amount_per_annum"]
        recruitment_detail.offer_letter_joining_date = serializer.validated_data["joining_date"]
        recruitment_detail.offer_letter_deadline = serializer.validated_data["deadline"]

        try:
            generate_offer_letter_pdf(recruitment_detail)
        except ModuleNotFoundError as exc:
            return build_error_response(
                "Offer letter generation needs the reportlab package installed in this service environment"
            )
        recruitment_detail.save()

        response_serializer = RecruitmentDetailsGetSerializer(
            recruitment_detail,
            context={"request": request},
        )
        return build_success_response(
            "Offer letter generated successfully",
            response_serializer.data,
        )
    
class TeamTypeView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def post(self, request):
        denied = require_write_access(request, "reference", "create team types")
        if denied:
            return denied

        serializer = TeamTypeSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return build_success_response(
                "Team type created successfully",
                TeamTypeGetSerializer(serializer.instance).data,
                status.HTTP_201_CREATED,
            )
        return build_error_response(serializer.errors)
   
    def get(self, request):
       if not can_get_endpoint(request.user, "reference"):
           return build_forbidden_response(
               "You do not have permission to view team types"
           )

       teamtype = TeamType.objects.all()
       record_id = request.query_params.get("id")

       if record_id:
           team = get_object_or_404(teamtype, id=record_id)
           serializer = TeamTypeGetSerializer(team)
           return build_success_response("Team type fetched successfully", serializer.data)

       serializer = TeamTypeGetSerializer(teamtype, many=True)
       return build_success_response("Team types fetched successfully", serializer.data)

    def put(self, request):
        denied = require_write_access(request, "reference", "update team types")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        team_type = get_object_or_404(TeamType.objects.all(), id=record_id)
        serializer = TeamTypeSerializer(team_type, data=request.data)
        if serializer.is_valid():
            serializer.save()
            response_serializer = TeamTypeGetSerializer(serializer.instance)
            return build_success_response("Team type updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def patch(self, request):
        denied = require_write_access(request, "reference", "update team types")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        team_type = get_object_or_404(TeamType.objects.all(), id=record_id)
        serializer = TeamTypeSerializer(team_type, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            response_serializer = TeamTypeGetSerializer(serializer.instance)
            return build_success_response("Team type updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def delete(self, request):
        denied = require_write_access(request, "reference", "delete team types")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        team_type = get_object_or_404(TeamType.objects.all(), id=record_id)
        team_type.delete()
        return build_success_response("Team type deleted successfully")


class RoleView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def get(self, request):
        if not can_get_endpoint(request.user, "reference"):
            return build_forbidden_response(
                "You do not have permission to view roles"
            )

        roles = Role.objects.all()
        record_id = request.query_params.get("id")

        if record_id:
            role = get_object_or_404(roles, id=record_id)
            serializer = RoleGetSerializer(role)
            return build_success_response("Role fetched successfully", serializer.data)

        serializer = RoleGetSerializer(roles, many=True)
        return build_success_response("Roles fetched successfully", serializer.data)

    def post(self, request):
        denied = require_write_access(request, "reference", "create roles")
        if denied:
            return denied

        serializer = RoleSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return build_success_response(
                "Role created successfully",
                RoleGetSerializer(serializer.instance).data,
                status.HTTP_201_CREATED,
            )
        return build_error_response(serializer.errors)

    def put(self, request):
        denied = require_write_access(request, "reference", "update roles")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        role = get_object_or_404(Role.objects.all(), id=record_id)
        serializer = RoleSerializer(role, data=request.data)
        if serializer.is_valid():
            serializer.save()
            response_serializer = RoleGetSerializer(serializer.instance)
            return build_success_response("Role updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def patch(self, request):
        denied = require_write_access(request, "reference", "update roles")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        role = get_object_or_404(Role.objects.all(), id=record_id)
        serializer = RoleSerializer(role, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            response_serializer = RoleGetSerializer(serializer.instance)
            return build_success_response("Role updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def delete(self, request):
        denied = require_write_access(request, "reference", "delete roles")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        role = get_object_or_404(Role.objects.all(), id=record_id)
        role.delete()
        return build_success_response("Role deleted successfully")


class EmployeeTypeRecView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def get(self, request):
        if not can_get_endpoint(request.user, "reference"):
            return build_forbidden_response(
                "You do not have permission to view employee types"
            )

        employee_types = EmployeeTypeRec.objects.all()
        record_id = request.query_params.get("id")

        if record_id:
            employee_type = get_object_or_404(employee_types, id=record_id)
            serializer = EmployeeTypeRecGetSerializer(employee_type)
            return build_success_response("Employee type fetched successfully", serializer.data)

        serializer = EmployeeTypeRecGetSerializer(employee_types, many=True)
        return build_success_response("Employee types fetched successfully", serializer.data)

    def post(self, request):
        denied = require_write_access(request, "reference", "create employee types")
        if denied:
            return denied

        serializer = EmployeeTypeRecSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return build_success_response(
                "Employee type created successfully",
                EmployeeTypeRecGetSerializer(serializer.instance).data,
                status.HTTP_201_CREATED,
            )
        return build_error_response(serializer.errors)

    def put(self, request):
        denied = require_write_access(request, "reference", "update employee types")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        employee_type = get_object_or_404(EmployeeTypeRec.objects.all(), id=record_id)
        serializer = EmployeeTypeRecSerializer(employee_type, data=request.data)
        if serializer.is_valid():
            serializer.save()
            response_serializer = EmployeeTypeRecGetSerializer(serializer.instance)
            return build_success_response("Employee type updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def patch(self, request):
        denied = require_write_access(request, "reference", "update employee types")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        employee_type = get_object_or_404(EmployeeTypeRec.objects.all(), id=record_id)
        serializer = EmployeeTypeRecSerializer(employee_type, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            response_serializer = EmployeeTypeRecGetSerializer(serializer.instance)
            return build_success_response("Employee type updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def delete(self, request):
        denied = require_write_access(request, "reference", "delete employee types")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        employee_type = get_object_or_404(EmployeeTypeRec.objects.all(), id=record_id)
        employee_type.delete()
        return build_success_response("Employee type deleted successfully")


class PriorityView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def get(self, request):
        if not can_get_endpoint(request.user, "reference"):
            return build_forbidden_response(
                "You do not have permission to view priorities"
            )

        priorities = Priority.objects.all()
        record_id = request.query_params.get("id")

        if record_id:
            priority = get_object_or_404(priorities, id=record_id)
            serializer = PriorityGetSerializer(priority)
            return build_success_response("Priority fetched successfully", serializer.data)

        serializer = PriorityGetSerializer(priorities, many=True)
        return build_success_response("Priorities fetched successfully", serializer.data)

    def post(self, request):
        denied = require_write_access(request, "reference", "create priorities")
        if denied:
            return denied

        serializer = PrioritySerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return build_success_response(
                "Priority created successfully",
                PriorityGetSerializer(serializer.instance).data,
                status.HTTP_201_CREATED,
            )
        return build_error_response(serializer.errors)

    def put(self, request):
        denied = require_write_access(request, "reference", "update priorities")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        priority = get_object_or_404(Priority.objects.all(), id=record_id)
        serializer = PrioritySerializer(priority, data=request.data)
        if serializer.is_valid():
            serializer.save()
            response_serializer = PriorityGetSerializer(serializer.instance)
            return build_success_response("Priority updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def patch(self, request):
        denied = require_write_access(request, "reference", "update priorities")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        priority = get_object_or_404(Priority.objects.all(), id=record_id)
        serializer = PrioritySerializer(priority, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            response_serializer = PriorityGetSerializer(serializer.instance)
            return build_success_response("Priority updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def delete(self, request):
        denied = require_write_access(request, "reference", "delete priorities")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        priority = get_object_or_404(Priority.objects.all(), id=record_id)
        priority.delete()
        return build_success_response("Priority deleted successfully")


class ScreeningStatusView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def get(self, request):
        if not can_get_endpoint(request.user, "reference"):
            return build_forbidden_response(
                "You do not have permission to view screening statuses"
            )

        statuses = ScreeningStatus.objects.all()
        record_id = request.query_params.get("id")

        if record_id:
            screening_status = get_object_or_404(statuses, id=record_id)
            serializer = ScreeningStatusGetSerializer(screening_status)
            return build_success_response("Screening status fetched successfully", serializer.data)

        serializer = ScreeningStatusGetSerializer(statuses, many=True)
        return build_success_response("Screening statuses fetched successfully", serializer.data)

    def post(self, request):
        denied = require_write_access(request, "reference", "create screening statuses")
        if denied:
            return denied

        serializer = ScreeningStatusSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return build_success_response(
                "Screening status created successfully",
                ScreeningStatusGetSerializer(serializer.instance).data,
                status.HTTP_201_CREATED,
            )
        return build_error_response(serializer.errors)

    def put(self, request):
        denied = require_write_access(request, "reference", "update screening statuses")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        screening_status = get_object_or_404(ScreeningStatus.objects.all(), id=record_id)
        serializer = ScreeningStatusSerializer(screening_status, data=request.data)
        if serializer.is_valid():
            serializer.save()
            response_serializer = ScreeningStatusGetSerializer(serializer.instance)
            return build_success_response("Screening status updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def patch(self, request):
        denied = require_write_access(request, "reference", "update screening statuses")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        screening_status = get_object_or_404(ScreeningStatus.objects.all(), id=record_id)
        serializer = ScreeningStatusSerializer(screening_status, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            response_serializer = ScreeningStatusGetSerializer(serializer.instance)
            return build_success_response("Screening status updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def delete(self, request):
        denied = require_write_access(request, "reference", "delete screening statuses")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        screening_status = get_object_or_404(ScreeningStatus.objects.all(), id=record_id)
        screening_status.delete()
        return build_success_response("Screening status deleted successfully")
   
class SourceView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def post(self, request):
        denied = require_write_access(request, "reference", "create sources")
        if denied:
            return denied

        serializer = SourceSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return build_success_response(
                "Source created successfully",
                SourceGetSerializer(serializer.instance).data,
                status.HTTP_201_CREATED,
            )
        return build_error_response(serializer.errors)
    
    def get(self, request):
       if not can_get_endpoint(request.user, "reference"):
           return build_forbidden_response(
               "You do not have permission to view sources"
           )

       sources = Source.objects.all()
       record_id = request.query_params.get("id")

       if record_id:
           source = get_object_or_404(sources, id=record_id)
           serializer = SourceGetSerializer(source)
           return build_success_response("Source fetched successfully", serializer.data)

       serializer = SourceGetSerializer(sources, many=True)
       return build_success_response("Sources fetched successfully", serializer.data)

    def put(self, request):
        denied = require_write_access(request, "reference", "update sources")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        source = get_object_or_404(Source.objects.all(), id=record_id)
        serializer = SourceSerializer(source, data=request.data)
        if serializer.is_valid():
            serializer.save()
            response_serializer = SourceGetSerializer(serializer.instance)
            return build_success_response("Source updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def patch(self, request):
        denied = require_write_access(request, "reference", "update sources")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        source = get_object_or_404(Source.objects.all(), id=record_id)
        serializer = SourceSerializer(source, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            response_serializer = SourceGetSerializer(serializer.instance)
            return build_success_response("Source updated successfully", response_serializer.data)

        return build_error_response(serializer.errors)

    def delete(self, request):
        denied = require_write_access(request, "reference", "delete sources")
        if denied:
            return denied

        record_id = get_lookup_value(request, "id")
        if record_id is None:
            return build_error_response("id is required")

        source = get_object_or_404(Source.objects.all(), id=record_id)
        source.delete()
        return build_success_response("Source deleted successfully")
    
class CtoApprovalView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def post(self, request):
        StaffRequest.delete_expired_closed_requests()

        if not can_post_to_endpoint(request.user, "ctoapproval"):
            return build_forbidden_response(
                "You do not have permission to create CTO approval records"
            )

        serializer = CtoApprovalSerializer(data=request.data, context={"request": request})

        if serializer.is_valid():
            staff_request = serializer.save()
            return build_success_response(
                "CTO approval updated successfully",
                CtoApprovalGetSerializer(staff_request).data,
            )

        return build_error_response(serializer.errors)

    def get(self, request):
        StaffRequest.delete_expired_closed_requests()

        if not can_get_endpoint(request.user, "ctoapproval"):
            return build_forbidden_response(
                "You do not have permission to view CTO approval records"
            )

        staff_requests = StaffRequest.objects.select_related("team_type", "employee_type", "user").all()
        staff_requests = filter_cto_approval_queryset(staff_requests, request.user)

        staff_request_id = request.query_params.get("staff_request_id")
        approval = request.query_params.get("cto_approval")

        if staff_request_id:
            staff_request = get_object_or_404(staff_requests, id=staff_request_id)
            serializer = CtoApprovalGetSerializer(staff_request)
            return build_success_response("CTO approval record fetched successfully", serializer.data)

        if approval:
            staff_requests = staff_requests.filter(cto_approval=approval)

        serializer = CtoApprovalGetSerializer(staff_requests, many=True)
        return build_success_response("CTO approval records fetched successfully", serializer.data)

    def put(self, request):
        StaffRequest.delete_expired_closed_requests()

        queryset = filter_cto_approval_queryset(StaffRequest.objects.all(), request.user)
        denied = require_write_access(request, "ctoapproval", "update CTO approval records")
        if denied:
            return denied

        staff_request_id = get_lookup_value(request, "staff_request_id", "id")
        if staff_request_id is None:
            return build_error_response("staff_request_id is required")

        instance = get_object_or_404(queryset, id=staff_request_id)
        serializer = CtoApprovalSerializer(
            instance,
            data=request.data,
            context={"request": request},
        )
        if not serializer.is_valid():
            return build_error_response(serializer.errors)

        staff_request = serializer.save()
        return build_success_response(
            "CTO approval updated successfully",
            CtoApprovalGetSerializer(staff_request).data,
        )

    def patch(self, request):
        StaffRequest.delete_expired_closed_requests()

        queryset = filter_cto_approval_queryset(StaffRequest.objects.all(), request.user)
        denied = require_write_access(request, "ctoapproval", "update CTO approval records")
        if denied:
            return denied

        staff_request_id = get_lookup_value(request, "staff_request_id", "id")
        if staff_request_id is None:
            return build_error_response("staff_request_id is required")

        instance = get_object_or_404(queryset, id=staff_request_id)
        serializer = CtoApprovalSerializer(
            instance,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        if not serializer.is_valid():
            return build_error_response(serializer.errors)

        staff_request = serializer.save()
        return build_success_response(
            "CTO approval updated successfully",
            CtoApprovalGetSerializer(staff_request).data,
        )

    def delete(self, request):
        StaffRequest.delete_expired_closed_requests()

        queryset = filter_cto_approval_queryset(StaffRequest.objects.all(), request.user)
        denied = require_write_access(request, "ctoapproval", "delete CTO approval records")
        if denied:
            return denied

        staff_request_id = get_lookup_value(request, "staff_request_id", "id")
        if staff_request_id is None:
            return build_error_response("staff_request_id is required")

        staff_request = get_object_or_404(queryset, id=staff_request_id)
        staff_request.cto_approval = 3
        staff_request.save(update_fields=["cto_approval"])
        return build_success_response(
            "CTO approval reset successfully",
            CtoApprovalGetSerializer(staff_request).data,
        )
