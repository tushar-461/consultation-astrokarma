from django.urls import path

from .views import (
    SessionAcceptView,
    SessionAssignView,
    SessionBillView,
    SessionCancelView,
    SessionDetailView,
    SessionEndView,
    SessionListCreateView,
    SessionStartView,
)

urlpatterns = [
    path("", SessionListCreateView.as_view(), name="session-list-create"),
    path("<int:session_id>/", SessionDetailView.as_view(), name="session-detail"),
    path("<int:session_id>/assign/", SessionAssignView.as_view(), name="session-assign"),
    path("<int:session_id>/accept/", SessionAcceptView.as_view(), name="session-accept"),
    path("<int:session_id>/start/", SessionStartView.as_view(), name="session-start"),
    path("<int:session_id>/bill/", SessionBillView.as_view(), name="session-bill"),
    path("<int:session_id>/end/", SessionEndView.as_view(), name="session-end"),
    path("<int:session_id>/cancel/", SessionCancelView.as_view(), name="session-cancel"),
]
