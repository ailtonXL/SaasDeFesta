import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from unittest.mock import Mock
from unittest.mock import patch

from django.contrib import admin as django_admin
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import override_settings
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .admin import ClienteInline, UserAdmin, UsuarioConfiguracaoAdmin, UsuarioConfiguracaoInline
from .models import Cliente, ColaboradorTask, FestaInfo, FornecedorTask, MaterialTask, UsuarioConfiguracao


class AutenticacaoSegurancaTests(TestCase):
	def setUp(self):
		self.User = get_user_model()
		self.user_ativo = self.User.objects.create_user(username='ativo', password='1234')
		self.user_inativo = self.User.objects.create_user(username='inativo', password='1234', is_active=False)
		UsuarioConfiguracao.objects.filter(usuario=self.user_ativo).update(obrigar_troca_senha=False)

	def test_login_com_csrf_valido_funciona(self):
		client = Client(enforce_csrf_checks=True)
		login_url = reverse('login')

		resposta_get = client.get(login_url)
		self.assertEqual(resposta_get.status_code, 200)

		html = resposta_get.content.decode('utf-8')
		match = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)
		self.assertIsNotNone(match, 'Token CSRF nao encontrado no formulario de login.')
		csrf_token = match.group(1)

		resposta_post = client.post(
			login_url,
			{
				'username': 'ativo',
				'password': '1234',
				'csrfmiddlewaretoken': csrf_token,
			},
			HTTP_REFERER=login_url,
		)

		self.assertEqual(resposta_post.status_code, 302)
		self.assertEqual(resposta_post.url, '/clientes/')

	def test_login_sem_csrf_retorna_403(self):
		client = Client(enforce_csrf_checks=True)
		login_url = reverse('login')

		resposta_post = client.post(
			login_url,
			{
				'username': 'ativo',
				'password': '1234',
			},
		)

		self.assertEqual(resposta_post.status_code, 403)

	def test_usuario_inativo_nao_consegue_logar(self):
		login_ok = self.client.login(username='inativo', password='1234')
		self.assertFalse(login_ok)

	def test_login_sem_lembrar_mim_expira_ao_fechar_navegador(self):
		resposta = self.client.post(
			reverse('login'),
			{
				'username': 'ativo',
				'password': '1234',
			},
		)

		self.assertEqual(resposta.status_code, 302)
		self.assertTrue(self.client.session.get_expire_at_browser_close())

	def test_login_com_lembrar_mim_mantem_sessao(self):
		resposta = self.client.post(
			reverse('login'),
			{
				'username': 'ativo',
				'password': '1234',
				'remember_me': '1',
			},
		)

		self.assertEqual(resposta.status_code, 302)
		self.assertFalse(self.client.session.get_expire_at_browser_close())

	def test_usuario_desativado_com_sessao_ativa_e_redirecionado_para_login(self):
		self.client.force_login(self.user_ativo)
		self.user_ativo.is_active = False
		self.user_ativo.save(update_fields=['is_active'])

		resposta = self.client.get(reverse('clientes:painel'))

		self.assertEqual(resposta.status_code, 302)
		self.assertTrue(resposta.url.startswith(reverse('login')))
		self.assertNotIn('_auth_user_id', self.client.session)

	def test_logout_por_link_redireciona_para_login(self):
		self.client.force_login(self.user_ativo)

		resposta = self.client.get(reverse('logout'))

		self.assertEqual(resposta.status_code, 302)
		self.assertEqual(resposta.url, reverse('login'))

	@override_settings(SESSION_SERVER_BOOT_ID='boot-id-teste')
	def test_sessao_autenticada_e_invalidada_quando_boot_id_muda(self):
		self.client.force_login(self.user_ativo)
		sessao = self.client.session
		sessao['server_boot_id'] = 'boot-antigo'
		sessao.save()

		resposta = self.client.get(reverse('clientes:painel'))

		self.assertEqual(resposta.status_code, 302)
		self.assertTrue(resposta.url.startswith(reverse('login')))
		self.assertNotIn('_auth_user_id', self.client.session)


class IsolamentoPorUsuarioTests(TestCase):
	def setUp(self):
		self.User = get_user_model()
		self.dono_a = self.User.objects.create_user(username='dono_a', password='1234')
		self.dono_b = self.User.objects.create_user(username='dono_b', password='1234')
		UsuarioConfiguracao.objects.filter(usuario__in=[self.dono_a, self.dono_b]).update(obrigar_troca_senha=False)

		self.cliente_a = Cliente.objects.create(
			usuario=self.dono_a,
			nome_completo='Cliente A',
			cpf='12345678901',
			cep='12345678',
			endereco='Rua A',
			numero_residencia='10',
			complemento='',
			tipo_evento=Cliente.TipoEvento.CASAMENTO,
			data_festa=date(2027, 1, 10),
		)

		self.cliente_b = Cliente.objects.create(
			usuario=self.dono_b,
			nome_completo='Cliente B',
			cpf='12345678902',
			cep='87654321',
			endereco='Rua B',
			numero_residencia='20',
			complemento='',
			tipo_evento=Cliente.TipoEvento.CASAMENTO,
			data_festa=date(2027, 2, 10),
		)

		self.task_b = FornecedorTask.objects.create(
			cliente=self.cliente_b,
			nome_fornecedor='Fornecedor B',
			valor=Decimal('100.00'),
			pago=False,
			concluido=False,
		)

		self.colaborador_b = ColaboradorTask.objects.create(
			cliente=self.cliente_b,
			nome_colaborador='Colaborador B',
			concluido=False,
		)

	def test_painel_lista_apenas_clientes_do_usuario_logado(self):
		self.client.login(username='dono_a', password='1234')
		resposta = self.client.get(reverse('clientes:painel'))

		self.assertContains(resposta, 'Cliente A')
		self.assertNotContains(resposta, 'Cliente B')

	def test_schema_cliente_contem_coluna_finalizada(self):
		with connection.cursor() as cursor:
			colunas = [col.name for col in connection.introspection.get_table_description(cursor, 'clientes_cliente')]
		self.assertIn('finalizada', colunas)

	def test_cadastro_cliente_salva_horario_da_festa(self):
		self.client.login(username='dono_a', password='1234')
		resposta = self.client.post(
			reverse('clientes:cadastro_cliente'),
			{
				'nome_completo': 'Cliente Horario',
				'cpf': '12345678909',
				'cep': '12345672',
				'endereco': 'Rua F',
				'numero_residencia': '90',
				'complemento': '',
				'tipo_evento': Cliente.TipoEvento.CASAMENTO,
				'data_festa': '2027-06-10',
				'hora_festa': '18:30',
			},
		)

		self.assertEqual(resposta.status_code, 302)
		cliente = Cliente.objects.get(nome_completo='Cliente Horario')
		self.assertEqual(cliente.hora_festa, time(18, 30))

	def test_painel_mostra_alerta_de_compromisso_na_proxima_hora(self):
		cliente_alerta = Cliente.objects.create(
			usuario=self.dono_a,
			nome_completo='Cliente Alerta',
			cpf='12345678910',
			cep='12345673',
			endereco='Rua G',
			numero_residencia='70',
			complemento='',
			tipo_evento=Cliente.TipoEvento.CASAMENTO,
			data_festa=date(2027, 6, 10),
			hora_festa=time(15, 30),
		)
		momento = timezone.make_aware(datetime(2027, 6, 10, 15, 0))

		self.client.login(username='dono_a', password='1234')
		with patch('clientes.views.agora_local', return_value=momento):
			resposta = self.client.get(reverse('clientes:painel'))

		self.assertEqual(resposta.status_code, 200)
		self.assertContains(resposta, 'Compromissos na proxima 1 hora')
		self.assertContains(resposta, cliente_alerta.nome_completo)
		self.assertContains(resposta, '10/06/2027 15:30')

	def test_usuario_nao_acessa_festa_de_outro_usuario(self):
		self.client.login(username='dono_a', password='1234')
		url_festa_outro = reverse('clientes:festa_cliente', args=[self.cliente_b.id])

		resposta = self.client.get(url_festa_outro)
		self.assertEqual(resposta.status_code, 302)
		self.assertEqual(resposta.url, reverse('clientes:painel'))

	def test_usuario_nao_consegue_alterar_task_de_outro_usuario(self):
		self.client.login(username='dono_a', password='1234')
		url_alternar = reverse(
			'clientes:alternar_task_pago',
			args=[self.cliente_b.id, self.task_b.id],
		)

		resposta = self.client.post(url_alternar)
		self.assertEqual(resposta.status_code, 404)

		self.task_b.refresh_from_db()
		self.assertFalse(self.task_b.pago)

	def test_usuario_nao_consegue_alterar_colaborador_de_outro_usuario(self):
		self.client.login(username='dono_a', password='1234')
		url_alternar = reverse(
			'clientes:alternar_colaborador_pago',
			args=[self.cliente_b.id, self.colaborador_b.id],
		)

		resposta = self.client.post(url_alternar)
		self.assertEqual(resposta.status_code, 404)

		self.colaborador_b.refresh_from_db()
		self.assertFalse(self.colaborador_b.concluido)

	def test_usuario_consegue_marcar_colaborador_como_pago(self):
		colaborador_a = ColaboradorTask.objects.create(
			cliente=self.cliente_a,
			nome_colaborador='Colaborador A',
			pago=False,
			concluido=False,
		)

		self.client.login(username='dono_a', password='1234')
		url_alternar = reverse(
			'clientes:alternar_colaborador_pago',
			args=[self.cliente_a.id, colaborador_a.id],
		)

		resposta = self.client.post(url_alternar)
		self.assertEqual(resposta.status_code, 302)

		colaborador_a.refresh_from_db()
		self.assertTrue(colaborador_a.pago)
		self.assertTrue(colaborador_a.concluido)

	def test_dashboard_mostra_totais_por_categoria_filtrados_por_usuario(self):
		self.cliente_a.tipo_evento = Cliente.TipoEvento.CASAMENTO
		self.cliente_a.finalizada = True
		self.cliente_a.save(update_fields=['tipo_evento', 'finalizada'])

		cliente_a_festa_diversa = Cliente.objects.create(
			usuario=self.dono_a,
			nome_completo='Cliente Festa Diversa',
			cpf='12345678903',
			cep='12345679',
			endereco='Rua C',
			numero_residencia='30',
			complemento='',
			tipo_evento=Cliente.TipoEvento.FESTA_DIVERSA,
			data_festa=date(2027, 3, 10),
		)

		cliente_a_aluguel = Cliente.objects.create(
			usuario=self.dono_a,
			nome_completo='Cliente Aluguel',
			cpf='12345678904',
			cep='12345670',
			endereco='Rua D',
			numero_residencia='40',
			complemento='',
			tipo_evento=Cliente.TipoEvento.ALUGUEL,
			data_festa=date(2027, 4, 10),
		)

		FestaInfo.objects.create(cliente=self.cliente_a, valor_total_contrato=Decimal('1000.00'))
		FestaInfo.objects.create(cliente=cliente_a_festa_diversa, valor_total_contrato=Decimal('500.00'))
		FestaInfo.objects.create(cliente=cliente_a_aluguel, valor_total_contrato=Decimal('300.00'))
		FestaInfo.objects.create(cliente=self.cliente_b, valor_total_contrato=Decimal('9000.00'))

		# Restante do casamento: 1000 - (200 fornecedor pago + 100 colaborador pago) = 700
		FornecedorTask.objects.create(
			cliente=self.cliente_a,
			nome_fornecedor='Buffet A',
			valor=Decimal('200.00'),
			pago=True,
			concluido=True,
		)
		ColaboradorTask.objects.create(
			cliente=self.cliente_a,
			nome_colaborador='Cerimonial A',
			valor=Decimal('100.00'),
			pago=True,
			concluido=True,
		)
		# Valor em material nao deve entrar no calculo do restante.
		MaterialTask.objects.create(
			cliente=self.cliente_a,
			nome_item='Material Ignorado',
			valor_aluguel=Decimal('999.00'),
		)

		self.client.login(username='dono_a', password='1234')
		resposta = self.client.get(reverse('clientes:dashboard'))

		self.assertEqual(resposta.status_code, 200)
		self.assertContains(resposta, 'Clientes ativos')
		self.assertContains(resposta, 'Festas em andamento')
		self.assertContains(resposta, 'Festas finalizadas')
		self.assertContains(resposta, 'Ticket medio por cliente')
		self.assertContains(resposta, 'Conversao por status')
		self.assertContains(resposta, 'Proximos eventos')
		self.assertContains(resposta, 'Cliente Festa Diversa')
		self.assertContains(resposta, 'Cliente Aluguel')
		self.assertContains(resposta, 'R$ 700,00')
		self.assertContains(resposta, 'R$ 500,00')
		self.assertContains(resposta, 'R$ 300,00')
		self.assertContains(resposta, 'R$ 1500,00')
		self.assertContains(resposta, 'R$ 500,00')
		self.assertNotContains(resposta, 'R$ 9000,00')
		self.assertNotContains(resposta, 'R$ 999,00')
		self.assertContains(resposta, 'id="barChart"', html=False)
		self.assertContains(resposta, 'id="pieChart"', html=False)
		self.assertAlmostEqual(resposta.context['percentual_finalizadas'], 33.33333333333333)
		self.assertAlmostEqual(resposta.context['percentual_em_andamento'], 66.66666666666666)

	def test_cliente_aluguel_exibe_pecas_e_valor_do_aluguel(self):
		cliente_aluguel = Cliente.objects.create(
			usuario=self.dono_a,
			nome_completo='Cliente Aluguel Detalhe',
			cpf='12345678905',
			cep='12345671',
			endereco='Rua E',
			numero_residencia='50',
			complemento='',
			tipo_evento=Cliente.TipoEvento.ALUGUEL,
			data_festa=date(2027, 5, 10),
		)
		self.client.login(username='dono_a', password='1234')

		resposta_post = self.client.post(
			reverse('clientes:festa_cliente', args=[cliente_aluguel.id]),
			{
				'action': 'adicionar_material',
				'nome_item': 'Mesa de vidro',
				'data_devolucao': '2027-05-15',
				'hora_devolucao': '10:30',
			},
		)
		self.assertEqual(resposta_post.status_code, 302)
		material = cliente_aluguel.tasks_materiais.get(nome_item='Mesa de vidro')
		self.assertEqual(material.valor_aluguel, Decimal('0.00'))
		self.assertEqual(material.data_devolucao, date(2027, 5, 15))
		self.assertEqual(material.hora_devolucao, time(10, 30))

		resposta_get = self.client.get(reverse('clientes:festa_cliente', args=[cliente_aluguel.id]) + '?aba_interna=materiais')
		self.assertEqual(resposta_get.status_code, 200)
		self.assertContains(resposta_get, 'Pecas do aluguel')
		self.assertContains(resposta_get, 'Peca que sera alugada')
		self.assertNotContains(resposta_get, 'Valor do aluguel')
		self.assertContains(resposta_get, 'Data de devolucao')
		self.assertContains(resposta_get, 'Hora de devolucao')
		self.assertContains(resposta_get, 'Mesa de vidro')
		self.assertContains(resposta_get, 'Total de pecas alugadas: 1')
		self.assertContains(resposta_get, 'Devolucao: 15/05/2027 as 10:30')
		self.assertContains(resposta_get, 'Marcar como entregue')
		self.assertNotContains(resposta_get, 'Checklist de fornecedores')
		self.assertNotContains(resposta_get, 'Checklist de colaboradores')

	def test_finalizar_festa_risca_no_painel_e_envia_para_o_final(self):
		cliente_pendente = Cliente.objects.create(
			usuario=self.dono_a,
			nome_completo='Cliente Pendente',
			cpf='12345678906',
			cep='12345674',
			endereco='Rua H',
			numero_residencia='60',
			complemento='',
			tipo_evento=Cliente.TipoEvento.CASAMENTO,
			data_festa=date(2027, 6, 1),
		)
		cliente_finalizado = Cliente.objects.create(
			usuario=self.dono_a,
			nome_completo='Cliente Finalizado',
			cpf='12345678907',
			cep='12345675',
			endereco='Rua I',
			numero_residencia='61',
			complemento='',
			tipo_evento=Cliente.TipoEvento.CASAMENTO,
			data_festa=date(2027, 1, 1),
		)

		self.client.login(username='dono_a', password='1234')
		resposta_post = self.client.post(reverse('clientes:finalizar_festa', args=[cliente_finalizado.id]))
		self.assertEqual(resposta_post.status_code, 302)

		cliente_finalizado.refresh_from_db()
		self.assertTrue(cliente_finalizado.finalizada)

		resposta_painel = self.client.get(reverse('clientes:painel') + '?aba=casamento')
		self.assertEqual(resposta_painel.status_code, 200)
		self.assertContains(resposta_painel, 'Festa finalizada')
		self.assertContains(resposta_painel, 'cliente-item finalizada', html=False)

		clientes_ordenados = list(
			resposta_painel.context['clientes_aba_ativa'].values_list('nome_completo', flat=True)
		)
		self.assertLess(clientes_ordenados.index(cliente_pendente.nome_completo), clientes_ordenados.index(cliente_finalizado.nome_completo))

	def test_painel_pesquisa_por_nome_e_data(self):
		cliente_data_alvo = Cliente.objects.create(
			usuario=self.dono_a,
			nome_completo='Amanda Pesquisa',
			cpf='12345678908',
			cep='12345676',
			endereco='Rua J',
			numero_residencia='62',
			complemento='',
			tipo_evento=Cliente.TipoEvento.CASAMENTO,
			data_festa=date(2027, 7, 10),
		)
		Cliente.objects.create(
			usuario=self.dono_a,
			nome_completo='Bruna Pesquisa',
			cpf='12345678911',
			cep='12345677',
			endereco='Rua K',
			numero_residencia='63',
			complemento='',
			tipo_evento=Cliente.TipoEvento.CASAMENTO,
			data_festa=date(2027, 8, 15),
		)

		self.client.login(username='dono_a', password='1234')
		resposta_nome = self.client.get(reverse('clientes:painel'), {'aba': 'casamento', 'busca': 'Amanda'})
		self.assertContains(resposta_nome, cliente_data_alvo.nome_completo)
		self.assertNotContains(resposta_nome, 'Bruna Pesquisa')

		resposta_data = self.client.get(reverse('clientes:painel'), {'aba': 'casamento', 'data_festa': '2027-07-10'})
		self.assertContains(resposta_data, cliente_data_alvo.nome_completo)
		self.assertNotContains(resposta_data, 'Bruna Pesquisa')

	def test_painel_exibe_status_de_data_da_festa(self):
		hoje = timezone.localdate()
		Cliente.objects.create(
			usuario=self.dono_a,
			nome_completo='Cliente Hoje',
			cpf='12345678913',
			cep='12345670',
			endereco='Rua M',
			numero_residencia='65',
			complemento='',
			tipo_evento=Cliente.TipoEvento.CASAMENTO,
			data_festa=hoje,
		)

		self.client.login(username='dono_a', password='1234')
		resposta = self.client.get(reverse('clientes:painel'), {'aba': 'casamento'})

		self.assertEqual(resposta.status_code, 200)
		self.assertContains(resposta, 'Hoje')
		self.assertContains(resposta, 'deadline-hoje', html=False)

	def test_aluguel_exibe_status_de_data_devolucao(self):
		hoje = timezone.localdate()
		cliente_aluguel = Cliente.objects.create(
			usuario=self.dono_a,
			nome_completo='Cliente Devolucao',
			cpf='12345678914',
			cep='12345671',
			endereco='Rua N',
			numero_residencia='66',
			complemento='',
			tipo_evento=Cliente.TipoEvento.ALUGUEL,
			data_festa=hoje,
		)
		MaterialTask.objects.create(
			cliente=cliente_aluguel,
			nome_item='Cadeira Tiffany',
			data_devolucao=hoje,
			hora_devolucao=time(11, 0),
		)

		self.client.login(username='dono_a', password='1234')
		resposta = self.client.get(reverse('clientes:festa_cliente', args=[cliente_aluguel.id]) + '?aba_interna=materiais')

		self.assertEqual(resposta.status_code, 200)
		self.assertContains(resposta, 'Devolucao hoje')
		self.assertContains(resposta, 'deadline-hoje', html=False)

	def test_festa_finalizada_bloqueia_todas_as_edicoes(self):
		cliente_finalizada = Cliente.objects.create(
			usuario=self.dono_a,
			nome_completo='Cliente Travado',
			cpf='12345678912',
			cep='12345679',
			endereco='Rua L',
			numero_residencia='64',
			complemento='',
			tipo_evento=Cliente.TipoEvento.CASAMENTO,
			data_festa=date(2027, 9, 10),
			finalizada=True,
		)
		festa_info = FestaInfo.objects.create(cliente=cliente_finalizada, valor_total_contrato=Decimal('1000.00'))
		fornecedor = FornecedorTask.objects.create(
			cliente=cliente_finalizada,
			nome_fornecedor='Fornecedor Travado',
			valor=Decimal('200.00'),
			pago=False,
			concluido=False,
		)
		material = MaterialTask.objects.create(
			cliente=cliente_finalizada,
			nome_item='Item Travado',
			valor_aluguel=Decimal('50.00'),
			concluido=False,
		)
		colaborador = ColaboradorTask.objects.create(
			cliente=cliente_finalizada,
			nome_colaborador='Colaborador Travado',
			pago=False,
			concluido=False,
		)

		self.client.login(username='dono_a', password='1234')

		resposta_get = self.client.get(reverse('clientes:festa_cliente', args=[cliente_finalizada.id]))
		self.assertEqual(resposta_get.status_code, 200)
		self.assertContains(resposta_get, 'Festa finalizada. Edicoes bloqueadas.')
		self.assertNotContains(resposta_get, 'Adicionar fornecedor')
		self.assertNotContains(resposta_get, 'Adicionar material')
		self.assertNotContains(resposta_get, 'Adicionar colaborador')
		self.assertNotContains(resposta_get, 'Editar valor do contrato')

		resposta_contrato = self.client.post(
			reverse('clientes:festa_cliente', args=[cliente_finalizada.id]),
			{'action': 'salvar_contrato', 'valor_total_contrato': '9999.00'},
		)
		self.assertEqual(resposta_contrato.status_code, 302)

		resposta_fornecedor = self.client.post(
			reverse('clientes:festa_cliente', args=[cliente_finalizada.id]),
			{'action': 'adicionar_fornecedor', 'nome_fornecedor': 'Novo Fornecedor', 'valor': '10.00', 'pago': 'on'},
		)
		self.assertEqual(resposta_fornecedor.status_code, 302)

		resposta_material = self.client.post(
			reverse('clientes:festa_cliente', args=[cliente_finalizada.id]),
			{'action': 'adicionar_material', 'nome_item': 'Novo Material', 'valor_aluguel': '33.00'},
		)
		self.assertEqual(resposta_material.status_code, 302)

		resposta_colaborador = self.client.post(
			reverse('clientes:festa_cliente', args=[cliente_finalizada.id]),
			{'action': 'adicionar_colaborador', 'nome_colaborador': 'Novo Colaborador', 'pago': 'on'},
		)
		self.assertEqual(resposta_colaborador.status_code, 302)

		resposta_alternar_fornecedor = self.client.post(
			reverse('clientes:alternar_task_pago', args=[cliente_finalizada.id, fornecedor.id]),
		)
		self.assertEqual(resposta_alternar_fornecedor.status_code, 302)

		resposta_alternar_material = self.client.post(
			reverse('clientes:alternar_material_concluido', args=[cliente_finalizada.id, material.id]),
		)
		self.assertEqual(resposta_alternar_material.status_code, 302)

		resposta_alternar_colaborador = self.client.post(
			reverse('clientes:alternar_colaborador_pago', args=[cliente_finalizada.id, colaborador.id]),
		)
		self.assertEqual(resposta_alternar_colaborador.status_code, 302)

		resposta_editar_fornecedor = self.client.get(
			reverse('clientes:editar_task', args=[cliente_finalizada.id, fornecedor.id]),
		)
		self.assertEqual(resposta_editar_fornecedor.status_code, 302)

		festa_info.refresh_from_db()
		fornecedor.refresh_from_db()
		material.refresh_from_db()
		colaborador.refresh_from_db()

		self.assertEqual(festa_info.valor_total_contrato, Decimal('1000.00'))
		self.assertEqual(cliente_finalizada.tasks_fornecedores.count(), 1)
		self.assertEqual(cliente_finalizada.tasks_materiais.count(), 1)
		self.assertEqual(cliente_finalizada.tasks_colaboradores.count(), 1)
		self.assertFalse(fornecedor.pago)
		self.assertFalse(material.concluido)
		self.assertFalse(colaborador.pago)


class PrimeiroAcessoTrocaSenhaTests(TestCase):
	def setUp(self):
		self.User = get_user_model()
		self.user = self.User.objects.create_user(username='primeiro', password='Temp@1234')

	def test_primeiro_login_exige_troca_de_senha(self):
		resposta = self.client.post(
			reverse('login'),
			{
				'username': 'primeiro',
				'password': 'Temp@1234',
			},
		)

		self.assertEqual(resposta.status_code, 302)
		self.assertEqual(resposta.url, reverse('password_change'))

		resposta_form = self.client.get(reverse('password_change'))
		self.assertContains(resposta_form, 'Primeiro acesso confirmado. Agora defina sua nova senha para continuar.')
		self.assertNotContains(resposta_form, 'Senha atual')

	def test_apos_troca_de_senha_fluxo_e_liberado(self):
		self.client.login(username='primeiro', password='Temp@1234')

		resposta = self.client.post(
			reverse('password_change'),
			{
				'new_password1': '123456',
				'new_password2': '123456',
			},
			follow=True,
		)
		self.assertEqual(resposta.status_code, 200)

		config = UsuarioConfiguracao.objects.get(usuario=self.user)
		self.assertFalse(config.obrigar_troca_senha)

		resposta_painel = self.client.get(reverse('clientes:painel'))
		self.assertEqual(resposta_painel.status_code, 200)

	def test_troca_de_senha_rejeita_menos_de_seis_caracteres(self):
		self.client.login(username='primeiro', password='Temp@1234')

		resposta = self.client.post(
			reverse('password_change'),
			{
				'new_password1': '12345',
				'new_password2': '12345',
			},
		)

		self.assertEqual(resposta.status_code, 200)
		self.assertContains(resposta, 'Esta senha é muito curta. Ela precisa conter pelo menos 6 caracteres.', html=False)

		config = UsuarioConfiguracao.objects.get(usuario=self.user)
		self.assertTrue(config.obrigar_troca_senha)


class AdminUsuarioConfiguracaoActionsTests(TestCase):
	def setUp(self):
		self.User = get_user_model()
		self.user = self.User.objects.create_user(username='admin_target', password='1234')
		self.config = UsuarioConfiguracao.objects.get(usuario=self.user)
		self.model_admin = UsuarioConfiguracaoAdmin(UsuarioConfiguracao, admin_site=Mock())

	def test_action_forcar_troca_senha(self):
		self.config.obrigar_troca_senha = False
		self.config.save(update_fields=['obrigar_troca_senha'])

		self.model_admin.forcar_troca_senha(request=Mock(), queryset=UsuarioConfiguracao.objects.filter(id=self.config.id))

		self.config.refresh_from_db()
		self.assertTrue(self.config.obrigar_troca_senha)

	def test_action_liberar_sem_troca_senha(self):
		self.config.obrigar_troca_senha = True
		self.config.save(update_fields=['obrigar_troca_senha'])

		self.model_admin.liberar_sem_troca_senha(request=Mock(), queryset=UsuarioConfiguracao.objects.filter(id=self.config.id))

		self.config.refresh_from_db()
		self.assertFalse(self.config.obrigar_troca_senha)


class UserAdminIntegracaoTests(TestCase):
	def test_user_admin_exibe_clientes_e_configuracao_como_inlines(self):
		User = get_user_model()
		model_admin = django_admin.site._registry[User]

		self.assertIsInstance(model_admin, UserAdmin)
		self.assertIn(ClienteInline, model_admin.inlines)
		self.assertIn(UsuarioConfiguracaoInline, model_admin.inlines)


class AdminDesativacaoUsuarioTests(TestCase):
	def setUp(self):
		self.User = get_user_model()
		self.admin = self.User.objects.create_superuser(username='root', password='123456', email='root@example.com')
		self.alvo = self.User.objects.create_user(username='alvo', password='123456', is_active=True)

	def test_admin_desativa_usuario_sem_quebra_csrf(self):
		client = Client(enforce_csrf_checks=True)
		login_ok = client.login(username='root', password='123456')
		self.assertTrue(login_ok)

		url = reverse('admin:auth_user_change', args=[self.alvo.id])
		resposta_get = client.get(url)
		self.assertEqual(resposta_get.status_code, 200)

		html = resposta_get.content.decode('utf-8')
		match = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)
		self.assertIsNotNone(match)
		csrf_token = match.group(1)

		post_data = {
			'csrfmiddlewaretoken': csrf_token,
			'username': 'alvo',
			'password': self.alvo.password,
			'is_active': '',
			'is_staff': '',
			'is_superuser': '',
			'last_login_0': '',
			'last_login_1': '',
			'date_joined_0': self.alvo.date_joined.strftime('%Y-%m-%d'),
			'date_joined_1': self.alvo.date_joined.strftime('%H:%M:%S'),
			'configuracao_saas-TOTAL_FORMS': '1',
			'configuracao_saas-INITIAL_FORMS': '1',
			'configuracao_saas-MIN_NUM_FORMS': '0',
			'configuracao_saas-MAX_NUM_FORMS': '1',
			'configuracao_saas-0-id': str(self.alvo.configuracao_saas.id),
			'configuracao_saas-0-usuario': str(self.alvo.id),
			'configuracao_saas-0-obrigar_troca_senha': 'on' if self.alvo.configuracao_saas.obrigar_troca_senha else '',
			'clientes-TOTAL_FORMS': '0',
			'clientes-INITIAL_FORMS': '0',
			'clientes-MIN_NUM_FORMS': '0',
			'clientes-MAX_NUM_FORMS': '1000',
			'_save': 'Salvar',
		}

		resposta_post = client.post(url, post_data, HTTP_REFERER=url)
		self.assertIn(resposta_post.status_code, [302, 200])
		self.assertNotEqual(resposta_post.status_code, 403)


class ConflitoSessaoAdminSaasTests(TestCase):
	def setUp(self):
		self.User = get_user_model()
		self.superuser = self.User.objects.create_superuser(username='admin_root', password='123456', email='admin@example.com')
		self.usuario_saas = self.User.objects.create_user(username='cliente_app', password='123456')
		UsuarioConfiguracao.objects.filter(usuario=self.usuario_saas).update(obrigar_troca_senha=False)

	def test_mesmo_client_troca_identidade_entre_admin_e_saas(self):
		client = Client()

		login_admin = client.login(username='admin_root', password='123456')
		self.assertTrue(login_admin)
		resposta_admin = client.get(reverse('admin:index'))
		self.assertEqual(resposta_admin.status_code, 200)

		login_saas = client.login(username='cliente_app', password='123456')
		self.assertTrue(login_saas)

		resposta_saas = client.get(reverse('clientes:painel'))
		self.assertEqual(resposta_saas.status_code, 200)

		# No mesmo navegador/sessao, o login mais recente substitui o anterior.
		resposta_admin_apos_troca = client.get(reverse('admin:index'))
		self.assertEqual(resposta_admin_apos_troca.status_code, 302)
		self.assertTrue(resposta_admin_apos_troca.url.startswith('/admin/login/'))

	def test_clients_separados_mantem_sessoes_independentes(self):
		client_admin = Client()
		client_saas = Client()

		self.assertTrue(client_admin.login(username='admin_root', password='123456'))
		self.assertTrue(client_saas.login(username='cliente_app', password='123456'))

		resposta_admin = client_admin.get(reverse('admin:index'))
		resposta_saas = client_saas.get(reverse('clientes:painel'))

		self.assertEqual(resposta_admin.status_code, 200)
		self.assertEqual(resposta_saas.status_code, 200)

	def test_admin_desativa_usuario_enquanto_usuario_esta_logado_no_saas(self):
		client_admin = Client()
		client_saas = Client()

		self.assertTrue(client_admin.login(username='admin_root', password='123456'))
		self.assertTrue(client_saas.login(username='cliente_app', password='123456'))

		self.usuario_saas.is_active = False
		self.usuario_saas.save(update_fields=['is_active'])

		resposta_saas = client_saas.get(reverse('clientes:painel'))
		self.assertEqual(resposta_saas.status_code, 302)
		self.assertTrue(resposta_saas.url.startswith(reverse('login')))
