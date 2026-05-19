from io import BytesIO

from django.core.files.base import ContentFile
from django.utils import timezone
from django.utils.text import slugify


def _build_story(recruitment_detail):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Spacer

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "OfferLetterTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=18,
        textColor=HexColor("#934824"),
        spaceAfter=10,
    )
    body_style = ParagraphStyle(
        "OfferLetterBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=11,
        leading=17,
        spaceAfter=10,
    )

    candidate = recruitment_detail.candidate
    job = candidate.job_id

    compensation = f"LKR {recruitment_detail.offer_letter_amount_per_annum:,.2f}"
    joining_date = recruitment_detail.offer_letter_joining_date.strftime("%B %d, %Y")
    deadline = recruitment_detail.offer_letter_deadline.strftime("%B %d, %Y")
    issued_on = timezone.localdate().strftime("%B %d, %Y")

    return [
        Paragraph("Offer Letter", title_style),
        Paragraph(f"Issue Date: {issued_on}", body_style),
        Spacer(1, 4 * mm),
        Paragraph(f"Dear {candidate.candidate_name},", body_style),
        Paragraph(
            (
                "We are pleased to offer you the position of "
                f"<b>{recruitment_detail.offer_letter_position}</b> for the "
                f"<b>{job.project_name}</b> project."
            ),
            body_style,
        ),
        Paragraph(
            (
                "Your annual compensation will be "
                f"<b>{compensation}</b> per annum."
            ),
            body_style,
        ),
        Paragraph(
            f"Your joining date will be <b>{joining_date}</b>.",
            body_style,
        ),
        Paragraph(
            (
                "Please confirm your acceptance of this offer on or before "
                f"<b>{deadline}</b>."
            ),
            body_style,
        ),
        Paragraph(
            (
                "We are excited about the opportunity to have you join the team "
                "and contribute to our continued growth."
            ),
            body_style,
        ),
        Spacer(1, 8 * mm),
        Paragraph("Sincerely,", body_style),
        Paragraph("HR Team", body_style),
    ]


def generate_offer_letter_pdf(recruitment_detail):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=22 * mm,
        rightMargin=22 * mm,
        topMargin=22 * mm,
        bottomMargin=22 * mm,
    )
    document.build(_build_story(recruitment_detail))
    buffer.seek(0)

    candidate_name = slugify(recruitment_detail.candidate.candidate_name) or "candidate"
    timestamp = timezone.now().strftime("%Y%m%d%H%M%S")
    filename = f"offer-letter-{candidate_name}-{timestamp}.pdf"

    recruitment_detail.offer_letter_file.save(
        filename,
        ContentFile(buffer.read()),
        save=False,
    )
    recruitment_detail.offer_letter_generated_at = timezone.now()

    return recruitment_detail
