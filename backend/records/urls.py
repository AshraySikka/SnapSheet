from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import RecordViewSet, SheetTypesView

router = SimpleRouter()
router.register("records", RecordViewSet, basename="record")

urlpatterns = [path("sheet-types/", SheetTypesView.as_view(), name="sheet-types"), *router.urls]
