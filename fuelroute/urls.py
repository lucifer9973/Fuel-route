from django.http import JsonResponse
from django.urls import path, include


def home(request):
    return JsonResponse({
        'message': 'Fuel route API is running.',
        'endpoint': '/api/route/',
        'method': 'POST',
    })

urlpatterns = [
    path('', home),
    path('health', home),
    path('api/', include('api.urls')),
]
