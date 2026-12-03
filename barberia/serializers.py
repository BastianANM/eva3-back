from rest_framework import serializers

from .models import Servicio


class ServicioSerializer(serializers.ModelSerializer):
    slug = serializers.SlugField(required=False, allow_blank=True)

    class Meta:
        model = Servicio
        fields = (
            "id",
            "especialidad",
            "codigo",
            "nombre",
            "slug",
            "descripcion",
            "precio",
            "duracion_minutos",
            "estado",
            "imagen",
            "activo",
            "creado",
        )
        read_only_fields = ("id", "creado")
