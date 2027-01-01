from django.http import JsonResponse, HttpResponse
from django.template.loader import render_to_string
from django.utils.translation import get_language


def _error(request, status):
    if request.path_info.startswith("/api/"):
        return JsonResponse({"detail": {403: "Forbidden", 404: "Not found", 500: "Server error"}[status]}, status=status)
    lang = "fr" if (get_language() or "").startswith("fr") else "en"
    strings = {
        "en": {403: ("Access denied", "You do not have permission to perform this action."),
               404: ("Page not found", "The requested page could not be found."),
               500: ("Something went wrong", "Please try again later.")},
        "fr": {403: ("Accès refusé", "Vous n’avez pas l’autorisation d’effectuer cette action."),
               404: ("Page introuvable", "La page demandée est introuvable."),
               500: ("Une erreur est survenue", "Veuillez réessayer plus tard.")},
    }
    title, description = strings[lang][status]
    response = HttpResponse(render_to_string("error.html", {
        "lang": lang, "status": status, "title": title, "description": description,
        "return_label": "Retour à l’accueil" if lang == "fr" else "Return home",
        "return_url": "/admin-portal/" if request.path_info.startswith(("/admin/", "/admin-portal/")) else "/",
    }), status=status)
    response["Cache-Control"] = "no-store"
    return response


def forbidden(request, exception):
    return _error(request, 403)


def not_found(request, exception):
    return _error(request, 404)


def server_error(request):
    return _error(request, 500)
