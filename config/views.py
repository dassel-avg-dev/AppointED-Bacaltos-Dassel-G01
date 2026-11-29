from django.conf import settings
from django.db import DatabaseError, connection
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from accounts.models import Department
from scheduling.models import AppointmentType

THEME_MAX_AGE = 60 * 60 * 24 * 365

DEFAULT_DEPARTMENTS = [
    "College of Computer Studies",
    "College of Engineering",
    "College of Business",
    "Registrar",
    "Guidance Office",
]

APPOINTMENT_TYPE_DESCRIPTIONS = {
    "Consultation": "Ask a question, review a project, or get clarity on a lesson.",
    "Advising": "Talk through your course load, academic plans, or next steps.",
    "Clearance": "Coordinate the faculty or office review your clearance needs.",
    "Document Request": "Arrange a conversation about the university documents you need.",
}
DEFAULT_APPOINTMENT_TYPE_DESCRIPTION = "Schedule a dedicated campus consultation for this request."


@require_GET
def landing(request):
    if request.user.is_authenticated:
        if request.user.is_admin_role:
            return redirect("admin_panel:overview")
        return redirect("scheduling:dashboard")

    try:
        departments = list(Department.objects.order_by("name").values_list("name", flat=True))
    except DatabaseError:
        departments = []
    if not departments:
        departments = DEFAULT_DEPARTMENTS

    try:
        type_names = list(AppointmentType.objects.order_by("pk").values_list("type_name", flat=True))
    except DatabaseError:
        type_names = []
    if not type_names:
        type_names = list(APPOINTMENT_TYPE_DESCRIPTIONS.keys())
    appointment_types = [
        {
            "num": f"{idx:02d}",
            "name": name,
            "description": APPOINTMENT_TYPE_DESCRIPTIONS.get(name, DEFAULT_APPOINTMENT_TYPE_DESCRIPTION),
        }
        for idx, name in enumerate(type_names, start=1)
    ]

    return render(
        request,
        "landing.html",
        {
            "departments": departments,
            "appointment_types": appointment_types,
        },
    )


@require_GET
def health_check(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        response = HttpResponse("unavailable", status=503, content_type="text/plain")
    else:
        response = HttpResponse("ok", content_type="text/plain")
    response["Cache-Control"] = "no-store"
    return response


@require_POST
def set_theme(request):
    chosen = "dark" if request.POST.get("theme") == "dark" else "light"
    nxt = request.POST.get("next", "")
    if not (nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()})):
        nxt = "/"
    response = redirect(nxt)
    response.set_cookie(
        "theme",
        chosen,
        max_age=THEME_MAX_AGE,
        samesite="Lax",
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
    )
    return response


def permission_denied(request, exception=None):
    return render(request, "403.html", status=403)


def page_not_found(request, exception=None):
    return render(request, "404.html", status=404)


def server_error(request):
    return render(request, "500.html", status=500)
