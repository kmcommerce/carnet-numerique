from django.conf import settings

def context(request):
    return {"IS_STAGING": settings.CARNET_ENV == "staging"}
