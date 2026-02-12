from django.urls import path, include
from rest_framework.routers import DefaultRouter
from entities.views import EntityTypeViewSet, EntityViewSet

router = DefaultRouter()

router.register(r"entity_types", EntityTypeViewSet, basename="entity-type")
router.register(r"entities", EntityViewSet, basename="entity")

urlpatterns = router.urls
