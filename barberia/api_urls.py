from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .api_views import ServicioViewSet
from .views import api_demo


router = DefaultRouter()
router.register("servicios", ServicioViewSet, basename="servicio")

urlpatterns = [
    path("demo/", api_demo, name="api_demo"),
    path("token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("", include(router.urls)),
]
