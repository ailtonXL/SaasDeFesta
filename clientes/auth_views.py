from django.contrib.auth import logout
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.views import LoginView, PasswordChangeDoneView, PasswordChangeView
from django.http import HttpResponseRedirect
from django.urls import reverse, reverse_lazy
from django.views import View

from .models import UsuarioConfiguracao


class PrimeiroAcessoLoginView(LoginView):
    template_name = 'clientes/auth_login.html'

    def form_valid(self, form):
        response = super().form_valid(form)

        lembrar_me = self.request.POST.get('remember_me')
        if lembrar_me:
            self.request.session.set_expiry(60 * 60 * 24 * 30)
        else:
            self.request.session.set_expiry(0)

        configuracao, _ = UsuarioConfiguracao.objects.get_or_create(
            usuario=form.get_user(),
            defaults={'obrigar_troca_senha': not form.get_user().is_superuser},
        )

        if configuracao.obrigar_troca_senha:
            response['Location'] = reverse('password_change')

        return response


class PrimeiroAcessoPasswordChangeView(PasswordChangeView):
    form_class = SetPasswordForm
    template_name = 'clientes/auth_password_change.html'
    success_url = reverse_lazy('password_change_done')

    def form_valid(self, form):
        response = super().form_valid(form)
        UsuarioConfiguracao.objects.update_or_create(
            usuario=self.request.user,
            defaults={'obrigar_troca_senha': False},
        )
        return response


class PrimeiroAcessoPasswordChangeDoneView(PasswordChangeDoneView):
    template_name = 'clientes/auth_password_change_done.html'


class PrimeiroAcessoLogoutView(View):
    http_method_names = ['get', 'post', 'options']

    def dispatch(self, request, *args, **kwargs):
        logout(request)
        return HttpResponseRedirect(reverse('login'))
