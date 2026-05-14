from django.urls import path
from research import views

urlpatterns = [
    path("research/", views.ResearchCreateView.as_view(), name="research-create"),
    path("sessions/", views.ResearchSessionListView.as_view(), name="session-list"),
    path("sessions/<int:pk>/", views.ResearchSessionDetailView.as_view(), name="session-detail"),
]
