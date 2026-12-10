from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def home(request):
    """Home dashboard. Will grow to include search and recent activity."""
    return render(request, "home.html")
