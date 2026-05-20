from decimal import Decimal

from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.core.validators import MaxLengthValidator, MinLengthValidator, RegexValidator
from django.db import models
from django.utils import timezone


class Cliente(models.Model):
	class TipoEvento(models.TextChoices):
		CASAMENTO = 'casamento', 'Casamento'
		FESTA_DIVERSA = 'festa_diversa', 'Festa Diversa'
		ALUGUEL = 'aluguel', 'Aluguel'

	nome_completo = models.CharField('Nome completo', max_length=150)
	cpf = models.CharField(
		'CPF',
		max_length=11,
		validators=[
			RegexValidator(r'^\d+$', 'CPF deve conter apenas numeros.'),
			MinLengthValidator(11),
			MaxLengthValidator(11),
		],
	)
	cep = models.CharField(
		'CEP',
		max_length=8,
		validators=[
			RegexValidator(r'^\d+$', 'CEP deve conter apenas numeros.'),
			MinLengthValidator(8),
			MaxLengthValidator(8),
		],
	)
	endereco = models.CharField('Endereco', max_length=255)
	numero_residencia = models.CharField('Numero da residencia', max_length=20, blank=True, default='')
	complemento = models.CharField('Complemento', max_length=120, blank=True)
	tipo_evento = models.CharField('Tipo de evento', max_length=20, choices=TipoEvento.choices)
	data_festa = models.DateField('Dia da festa')
	hora_festa = models.TimeField('Horario da festa', null=True, blank=True)
	finalizada = models.BooleanField('Festa finalizada', default=False)
	usuario = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		on_delete=models.PROTECT,
		related_name='clientes',
		verbose_name='Usuario',
		null=True,
		blank=True,
	)
	criado_em = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ['finalizada', 'data_festa', 'nome_completo']
		verbose_name = 'Cliente'
		verbose_name_plural = 'Clientes'

	def __str__(self):
		return f'{self.nome_completo} - {self.get_tipo_evento_display()}'

	@property
	def status_data_festa(self):
		hoje = timezone.localdate()
		if self.data_festa < hoje:
			return 'atrasado'
		if self.data_festa == hoje:
			return 'hoje'
		return 'futuro'

	@property
	def status_data_festa_label(self):
		labels = {
			'atrasado': 'Atrasado',
			'hoje': 'Hoje',
			'futuro': 'Futuro',
		}
		return labels[self.status_data_festa]


class FestaInfo(models.Model):
	cliente = models.OneToOneField(Cliente, on_delete=models.CASCADE, related_name='festa_info')
	valor_total_contrato = models.DecimalField('Valor total do contrato', max_digits=10, decimal_places=2, default=Decimal('0.00'))

	class Meta:
		verbose_name = 'Informacao da festa'
		verbose_name_plural = 'Informacoes da festa'

	def __str__(self):
		return f'Contrato de {self.cliente.nome_completo}'


class FornecedorTask(models.Model):
	cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='tasks_fornecedores')
	nome_fornecedor = models.CharField('Nome do fornecedor', max_length=120)
	valor = models.DecimalField('Valor do fornecedor', max_digits=10, decimal_places=2)
	pago = models.BooleanField('Pago', default=False)
	concluido = models.BooleanField('Concluido', default=False)
	criado_em = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ['criado_em']
		verbose_name = 'Task de fornecedor'
		verbose_name_plural = 'Tasks de fornecedores'

	def __str__(self):
		return f'{self.nome_fornecedor} ({self.cliente.nome_completo})'


class MaterialTask(models.Model):
	cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='tasks_materiais')
	nome_item = models.CharField('Nome do material ou peca', max_length=140)
	valor_aluguel = models.DecimalField('Valor do aluguel', max_digits=10, decimal_places=2, default=Decimal('0.00'))
	data_devolucao = models.DateField('Data de devolucao da peca', null=True, blank=True)
	hora_devolucao = models.TimeField('Hora de devolucao da peca', null=True, blank=True)
	concluido = models.BooleanField('Concluido', default=False)
	criado_em = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ['concluido', 'criado_em']
		verbose_name = 'Task de material'
		verbose_name_plural = 'Tasks de materiais'

	def __str__(self):
		return f'{self.nome_item} ({self.cliente.nome_completo})'

	@property
	def status_devolucao(self):
		if not self.data_devolucao:
			return None
		hoje = timezone.localdate()
		if self.data_devolucao < hoje:
			return 'atrasado'
		if self.data_devolucao == hoje:
			return 'hoje'
		return 'futuro'

	@property
	def status_devolucao_label(self):
		if not self.status_devolucao:
			return ''
		labels = {
			'atrasado': 'Devolucao atrasada',
			'hoje': 'Devolucao hoje',
			'futuro': 'Devolucao futura',
		}
		return labels[self.status_devolucao]


class ColaboradorTask(models.Model):
	cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='tasks_colaboradores')
	nome_colaborador = models.CharField('Nome do colaborador', max_length=140)
	valor = models.DecimalField('Valor do colaborador', max_digits=10, decimal_places=2, default=Decimal('0.00'))
	pago = models.BooleanField('Pago', default=False)
	concluido = models.BooleanField('Concluido', default=False)
	criado_em = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ['pago', 'criado_em']
		verbose_name = 'Colaborador da equipe'
		verbose_name_plural = 'Colaboradores da equipe'

	def __str__(self):
		return f'{self.nome_colaborador} ({self.cliente.nome_completo})'


class UsuarioConfiguracao(models.Model):
	usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='configuracao_saas')
	obrigar_troca_senha = models.BooleanField(default=True)
	criado_em = models.DateTimeField(auto_now_add=True)

	class Meta:
		verbose_name = 'Configuracao de usuario'
		verbose_name_plural = 'Configuracoes de usuarios'

	def __str__(self):
		return f'Configuracao de {self.usuario.username}'


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def criar_configuracao_usuario(sender, instance, created, **kwargs):
	if not created:
		return

	UsuarioConfiguracao.objects.get_or_create(
		usuario=instance,
		defaults={'obrigar_troca_senha': not instance.is_superuser},
	)
