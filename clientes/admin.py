from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Cliente, ColaboradorTask, FestaInfo, FornecedorTask, MaterialTask, UsuarioConfiguracao


User = get_user_model()


class UsuarioConfiguracaoInline(admin.StackedInline):
	model = UsuarioConfiguracao
	extra = 0
	can_delete = False


class ClienteInline(admin.TabularInline):
	model = Cliente
	extra = 0
	show_change_link = True
	fields = ('nome_completo', 'tipo_evento', 'data_festa', 'cpf', 'cep')


admin.site.unregister(User)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
	inlines = (UsuarioConfiguracaoInline, ClienteInline)
	list_display = BaseUserAdmin.list_display + ('clientes_cadastrados',)

	def clientes_cadastrados(self, obj):
		return obj.clientes.count()

	clientes_cadastrados.short_description = 'Clientes'


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
	list_display = ('nome_completo', 'usuario', 'tipo_evento', 'data_festa', 'cpf', 'cep')
	list_filter = ('tipo_evento', 'data_festa', 'usuario')
	search_fields = ('nome_completo', 'cpf', 'cep', 'usuario__username')


@admin.register(FestaInfo)
class FestaInfoAdmin(admin.ModelAdmin):
	list_display = ('cliente', 'valor_total_contrato')
	search_fields = ('cliente__nome_completo',)


@admin.register(FornecedorTask)
class FornecedorTaskAdmin(admin.ModelAdmin):
	list_display = ('nome_fornecedor', 'cliente', 'valor', 'pago', 'concluido')
	list_filter = ('pago', 'concluido')
	search_fields = ('nome_fornecedor', 'cliente__nome_completo')


@admin.register(MaterialTask)
class MaterialTaskAdmin(admin.ModelAdmin):
	list_display = ('nome_item', 'cliente', 'concluido')
	list_filter = ('concluido',)
	search_fields = ('nome_item', 'cliente__nome_completo')


@admin.register(ColaboradorTask)
class ColaboradorTaskAdmin(admin.ModelAdmin):
	list_display = ('nome_colaborador', 'cliente', 'concluido')
	list_filter = ('concluido',)
	search_fields = ('nome_colaborador', 'cliente__nome_completo')


@admin.register(UsuarioConfiguracao)
class UsuarioConfiguracaoAdmin(admin.ModelAdmin):
	list_display = ('usuario', 'obrigar_troca_senha', 'criado_em')
	list_filter = ('obrigar_troca_senha',)
	search_fields = ('usuario__username',)
	actions = ('forcar_troca_senha', 'liberar_sem_troca_senha')

	@admin.action(description='Forcar troca de senha no proximo login')
	def forcar_troca_senha(self, request, queryset):
		quantidade = queryset.update(obrigar_troca_senha=True)
		self.message_user(request, f'{quantidade} usuario(s) marcado(s) para troca obrigatoria de senha.')

	@admin.action(description='Remover obrigatoriedade de troca de senha')
	def liberar_sem_troca_senha(self, request, queryset):
		quantidade = queryset.update(obrigar_troca_senha=False)
		self.message_user(request, f'{quantidade} usuario(s) liberado(s) sem troca obrigatoria de senha.')
