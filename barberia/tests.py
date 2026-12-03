from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Barbero, Especialidad, Servicio, SolicitudReserva
from .services import SESSION_KEY


class ServicioAPITests(TestCase):
    def setUp(self):
        self.especialidad = Especialidad.objects.create(nombre="Corte API", slug="corte-api")
        self.servicio = Servicio.objects.create(
            especialidad=self.especialidad,
            codigo="API-01",
            nombre="Servicio API",
            slug="servicio-api",
            descripcion="Servicio para probar la API.",
            precio=10000,
            duracion_minutos=30,
        )
        self.client = APIClient()
        user_model = get_user_model()
        self.limited_user = user_model.objects.create_user(username="operador_api", password="StrongTestPassword456!")
        group = Group.objects.create(name="API solo lectura")
        permission = Permission.objects.get(content_type__app_label="barberia", codename="view_servicio")
        group.permissions.add(permission)
        self.limited_user.groups.add(group)

    @patch.dict("os.environ", {
        "DJANGO_SUPERUSER_PASSWORD": "SuperSecureProvisioningPass123!",
        "DEMO_USER_PASSWORD": "LimitedProvisioningPass456!",
    })
    def test_comando_crea_cuentas_y_grupo_de_solo_lectura(self):
        call_command("provisionar_usuarios_demo", stdout=StringIO())

        admin_user = get_user_model().objects.get(username="admin")
        limited_user = get_user_model().objects.get(username="operador_api")
        self.assertTrue(admin_user.is_superuser)
        self.assertFalse(limited_user.is_superuser)
        self.assertFalse(limited_user.is_staff)
        self.assertEqual(
            set(limited_user.get_all_permissions()),
            {"barberia.view_servicio"},
        )

    def test_api_requiere_autenticacion(self):
        response = self.client.get(reverse("servicio-list"))
        self.assertEqual(response.status_code, 401)

    def test_interfaz_de_consumo_de_api_esta_disponible(self):
        response = self.client.get(reverse("api_demo"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Consultar servicios")

    def test_jwt_permite_al_usuario_limitado_consultar_servicios(self):
        token_response = self.client.post(reverse("token_obtain_pair"), {
            "username": "operador_api",
            "password": "StrongTestPassword456!",
        })
        self.assertEqual(token_response.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_response.data['access']}")

        response = self.client.get(reverse("servicio-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["codigo"], self.servicio.codigo)

    def test_usuario_limitado_no_puede_modificar_servicios(self):
        self.client.force_authenticate(user=self.limited_user)
        detail_url = reverse("servicio-detail", args=[self.servicio.pk])
        payload = {"nombre": "Servicio cambiado"}

        self.assertEqual(self.client.post(reverse("servicio-list"), {}).status_code, 403)
        self.assertEqual(self.client.patch(detail_url, payload).status_code, 403)
        self.assertEqual(self.client.delete(detail_url).status_code, 403)

    def test_superusuario_puede_completar_crud_de_servicios(self):
        admin_user = get_user_model().objects.create_superuser(
            username="admin_api",
            email="admin@example.test",
            password="StrongAdminPassword456!",
        )
        self.client.force_authenticate(user=admin_user)
        list_url = reverse("servicio-list")
        create_response = self.client.post(list_url, {
            "especialidad": self.especialidad.pk,
            "codigo": "API-02",
            "nombre": "Nuevo servicio",
            "descripcion": "Creado desde la API.",
            "precio": "12000",
            "duracion_minutos": 40,
        }, format="json")
        self.assertEqual(create_response.status_code, 201)
        detail_url = reverse("servicio-detail", args=[create_response.data["id"]])

        update_response = self.client.patch(detail_url, {"nombre": "Servicio actualizado"}, format="json")
        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(update_response.data["nombre"], "Servicio actualizado")
        self.assertEqual(self.client.delete(detail_url).status_code, 204)


class BarberiaFlowTests(TestCase):
    def setUp(self):
        self.especialidad = Especialidad.objects.create(nombre="Corte", slug="corte")
        self.servicio = Servicio.objects.create(
            especialidad=self.especialidad,
            codigo="TEST-01",
            nombre="Corte de prueba",
            slug="corte-prueba",
            descripcion="Servicio de prueba para el catálogo.",
            precio=12000,
            duracion_minutos=40,
        )
        self.barbero = Barbero.objects.create(nombre="Barbero Demo", slug="barbero-demo")

    def fecha_futura(self):
        fecha = timezone.localdate() + timedelta(days=1)
        while fecha.weekday() == 6:
            fecha += timedelta(days=1)
        return fecha

    def test_precio_negativo_es_invalido(self):
        self.servicio.precio = -1
        with self.assertRaises(ValidationError):
            self.servicio.full_clean()

    def test_catalogo_filtra_por_nombre_codigo_y_descripcion(self):
        response = self.client.get(reverse("catalogo"), {"q": "TEST-01"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Corte de prueba")
        self.assertEqual(len(response.context["pagina"].object_list), 1)

    def test_solicitud_se_guarda_al_enviar_y_vacia_el_carro_temporal(self):
        response = self.client.post(reverse("agregar_reserva"), {
            "servicio_id": self.servicio.pk,
            "barbero_id": self.barbero.pk,
            "fecha": self.fecha_futura().isoformat(),
            "hora": "11:00",
            "cantidad": "1",
        })
        self.assertRedirects(response, reverse("reserva"))
        self.assertEqual(sum(self.client.session[SESSION_KEY][key]["cantidad"] for key in self.client.session[SESSION_KEY]), 1)

        response = self.client.post(reverse("enviar_solicitud"), {
            "nombre_cliente": "Cliente de Prueba",
            "email": "cliente@example.test",
            "telefono": "+56912345678",
        })
        self.assertEqual(response.status_code, 302)
        solicitud = SolicitudReserva.objects.get()
        self.assertEqual(solicitud.estado, SolicitudReserva.Estado.PENDIENTE)
        self.assertEqual(solicitud.detalles.count(), 1)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertEqual(self.client.session["ultimo_comprobante"], solicitud.codigo)

    def test_sesion_rechaza_horarios_que_se_solapan(self):
        otro_servicio = Servicio.objects.create(
            especialidad=self.especialidad,
            codigo="TEST-02",
            nombre="Barba de prueba",
            slug="barba-prueba",
            descripcion="Segundo servicio para probar disponibilidad.",
            precio=8000,
            duracion_minutos=30,
        )
        fecha = self.fecha_futura().isoformat()
        self.client.post(reverse("agregar_reserva"), {
            "servicio_id": self.servicio.pk,
            "barbero_id": self.barbero.pk,
            "fecha": fecha,
            "hora": "11:00",
            "cantidad": "1",
        })
        response = self.client.post(reverse("agregar_reserva"), {
            "servicio_id": otro_servicio.pk,
            "barbero_id": self.barbero.pk,
            "fecha": fecha,
            "hora": "11:30",
            "cantidad": "1",
        })
        self.assertRedirects(response, reverse("detalle_servicio", args=[otro_servicio.slug]))
        self.assertEqual(len(self.client.session[SESSION_KEY]), 1)

    def test_gestion_requiere_personal_autenticado(self):
        response = self.client.get(reverse("gestion_servicios"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)
