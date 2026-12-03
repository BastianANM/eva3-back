import getpass
import os

from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Crea un superusuario y un usuario de API con permisos de solo lectura."

    def add_arguments(self, parser):
        parser.add_argument("--admin-username", default="admin")
        parser.add_argument("--limited-username", default="operador_api")

    def _new_password(self, env_name, username):
        password = os.environ.get(env_name)
        if password is None:
            password = getpass.getpass(f"Contraseña para {username}: ")
            confirmation = getpass.getpass("Confirma la contraseña: ")
            if password != confirmation:
                raise CommandError("Las contraseñas no coinciden.")
        if not password:
            raise CommandError(f"La contraseña para {username} no puede estar vacía.")
        try:
            password_validation.validate_password(password)
        except ValidationError as error:
            raise CommandError(str(error)) from error
        return password

    def handle(self, *args, **options):
        User = get_user_model()
        admin_username = options["admin_username"]
        limited_username = options["limited_username"]
        if admin_username == limited_username:
            raise CommandError("El superusuario y el usuario limitado deben ser distintos.")

        admin_user = User.objects.filter(username=admin_username).first()
        if admin_user is None:
            admin_user = User.objects.create_superuser(
                username=admin_username,
                email="",
                password=self._new_password("DJANGO_SUPERUSER_PASSWORD", admin_username),
            )
        else:
            admin_user.is_staff = True
            admin_user.is_superuser = True
            admin_user.save(update_fields=["is_staff", "is_superuser"])

        limited_user = User.objects.filter(username=limited_username).first()
        if limited_user is None:
            limited_user = User.objects.create_user(
                username=limited_username,
                password=self._new_password("DEMO_USER_PASSWORD", limited_username),
            )
        else:
            limited_user.is_staff = False
            limited_user.is_superuser = False
            limited_user.is_active = True
            limited_user.save(update_fields=["is_staff", "is_superuser", "is_active"])

        view_service = Permission.objects.get(
            content_type__app_label="barberia",
            codename="view_servicio",
        )
        group, _ = Group.objects.get_or_create(name="API - Solo lectura de servicios")
        group.permissions.set([view_service])
        limited_user.groups.set([group])
        limited_user.user_permissions.clear()
        self.stdout.write(self.style.SUCCESS(
            f"Usuarios listos: superusuario '{admin_username}' y cuenta limitada '{limited_username}'."
        ))
