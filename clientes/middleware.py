from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse

from .models import UsuarioConfiguracao


class ForcarTrocaSenhaPrimeiroAcessoMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        def limpar_sessao_autenticacao():
            request.session.pop(SESSION_KEY, None)
            request.session.pop(BACKEND_SESSION_KEY, None)
            request.session.pop(HASH_SESSION_KEY, None)

        boot_id_atual = getattr(settings, 'SESSION_SERVER_BOOT_ID', None)
        boot_id_sessao = request.session.get('server_boot_id')

        if boot_id_atual:
            if boot_id_sessao is None:
                request.session['server_boot_id'] = boot_id_atual
            elif boot_id_sessao != boot_id_atual:
                limpar_sessao_autenticacao()
                request.session['server_boot_id'] = boot_id_atual

        if '_auth_user_id' in request.session and not request.user.is_authenticated:
            limpar_sessao_autenticacao()
            if request.path != reverse('login'):
                return redirect('login')

        if request.user.is_authenticated:
            if not request.user.is_active:
                limpar_sessao_autenticacao()
                return redirect('login')

            config, _ = UsuarioConfiguracao.objects.get_or_create(
                usuario=request.user,
                defaults={'obrigar_troca_senha': not request.user.is_superuser},
            )

            if config.obrigar_troca_senha:
                paths_liberados = {
                    reverse('password_change'),
                    reverse('password_change_done'),
                    reverse('logout'),
                }

                if (
                    request.path not in paths_liberados
                    and not request.path.startswith('/static/')
                    and not request.path.startswith('/admin/')
                ):
                    return redirect('password_change')

        return self.get_response(request)
