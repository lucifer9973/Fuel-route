from django.urls import path
from .views.route_view import RouteView

urlpatterns = [
    path('route/', RouteView.as_view(), name='route'),
]
