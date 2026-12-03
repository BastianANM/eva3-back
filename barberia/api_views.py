from rest_framework import viewsets

from .models import Servicio
from .serializers import ServicioSerializer


class ServicioViewSet(viewsets.ModelViewSet):
    queryset = Servicio.objects.select_related("especialidad").all()
    serializer_class = ServicioSerializer
