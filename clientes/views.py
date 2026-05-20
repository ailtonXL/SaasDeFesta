from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms import ColaboradorTaskForm, ClienteForm, FestaInfoForm, FornecedorTaskForm, MaterialTaskForm
from .models import Cliente, ColaboradorTask, FestaInfo, FornecedorTask, MaterialTask


TIPOS_VALIDOS = {
	Cliente.TipoEvento.CASAMENTO,
	Cliente.TipoEvento.FESTA_DIVERSA,
	Cliente.TipoEvento.ALUGUEL,
}

ABAS_INTERNAS_VALIDAS = {'fornecedores', 'materiais', 'colaboradores'}


def agora_local():
	return timezone.localtime(timezone.now())


def bloquear_se_finalizada(request, cliente, aba_interna=None):
	if not cliente.finalizada:
		return None

	messages.warning(request, 'Festa finalizada. Edicoes bloqueadas.')
	return redirect(url_festa(cliente.id, aba_interna=aba_interna))


def url_festa(cliente_id, aba_interna=None, fragment='checklists'):
	url = reverse('clientes:festa_cliente', args=[cliente_id])
	if aba_interna:
		url = f'{url}?aba_interna={aba_interna}'
	if fragment:
		url = f'{url}#{fragment}'
	return url


@login_required
def painel(request):
	aba_ativa = request.GET.get('aba', Cliente.TipoEvento.CASAMENTO)
	if aba_ativa not in TIPOS_VALIDOS:
		aba_ativa = Cliente.TipoEvento.CASAMENTO
	busca = request.GET.get('busca', '').strip()
	data_festa_busca = request.GET.get('data_festa', '').strip()

	def filtrar_clientes(tipo_evento):
		queryset = Cliente.objects.filter(usuario=request.user, tipo_evento=tipo_evento)
		if busca:
			queryset = queryset.filter(nome_completo__icontains=busca)
		if data_festa_busca:
			queryset = queryset.filter(data_festa=data_festa_busca)
		return queryset.order_by('finalizada', 'data_festa', 'nome_completo')

	clientes_por_aba = {
		tipo: filtrar_clientes(tipo)
		for tipo in TIPOS_VALIDOS
	}

	agora = agora_local()
	limite_notificacao = agora + timedelta(hours=1)
	proximos_compromissos = []
	clientes_com_horario = Cliente.objects.filter(usuario=request.user).exclude(hora_festa__isnull=True)
	for cliente in clientes_com_horario:
		compromisso = timezone.make_aware(
			datetime.combine(cliente.data_festa, cliente.hora_festa),
			timezone.get_current_timezone(),
		)
		if agora <= compromisso <= limite_notificacao:
			proximos_compromissos.append(
				{
					'id': cliente.id,
					'nome': cliente.nome_completo,
					'tipo': cliente.get_tipo_evento_display(),
					'data_hora': compromisso,
				}
			)

	proximos_compromissos.sort(key=lambda item: item['data_hora'])
	alertas_navegador = [
		{
			'id': item['id'],
			'nome': item['nome'],
			'tipo': item['tipo'],
			'data_hora': timezone.localtime(item['data_hora']).strftime('%d/%m/%Y %H:%M'),
		}
		for item in proximos_compromissos
	]

	return render(
		request,
		'clientes/painel.html',
		{
			'aba_ativa': aba_ativa,
			'clientes_aba_ativa': clientes_por_aba[aba_ativa],
			'busca': busca,
			'data_festa_busca': data_festa_busca,
			'proximos_compromissos': proximos_compromissos,
			'alertas_navegador': alertas_navegador,
			'tipos_evento': Cliente.TipoEvento,
		},
	)


@login_required
def dashboard(request):
	hoje = timezone.localdate()
	clientes_usuario = Cliente.objects.filter(usuario=request.user)
	total_clientes = clientes_usuario.count()
	total_finalizadas = clientes_usuario.filter(finalizada=True).count()
	total_em_andamento = total_clientes - total_finalizadas
	percentual_finalizadas = 0.0
	percentual_em_andamento = 0.0
	if total_clientes > 0:
		percentual_finalizadas = (total_finalizadas / total_clientes) * 100
		percentual_em_andamento = (total_em_andamento / total_clientes) * 100
	proximos_eventos = list(clientes_usuario.filter(data_festa__gte=hoje).order_by('data_festa', 'hora_festa')[:5])

	labels_por_tipo = {
		Cliente.TipoEvento.CASAMENTO: 'Casamento',
		Cliente.TipoEvento.FESTA_DIVERSA: 'Festa Diversa',
		Cliente.TipoEvento.ALUGUEL: 'Aluguel',
	}

	totais = [
		{'tipo': Cliente.TipoEvento.CASAMENTO, 'label': labels_por_tipo[Cliente.TipoEvento.CASAMENTO], 'total': Decimal('0.00')},
		{'tipo': Cliente.TipoEvento.FESTA_DIVERSA, 'label': labels_por_tipo[Cliente.TipoEvento.FESTA_DIVERSA], 'total': Decimal('0.00')},
		{'tipo': Cliente.TipoEvento.ALUGUEL, 'label': labels_por_tipo[Cliente.TipoEvento.ALUGUEL], 'total': Decimal('0.00')},
	]
	totais_por_tipo = {item['tipo']: item for item in totais}

	for festa_info in FestaInfo.objects.filter(cliente__usuario=request.user).select_related('cliente'):
		cliente = festa_info.cliente
		total_concluido = sum(
			(task.valor for task in cliente.tasks_fornecedores.filter(concluido=True)),
			Decimal('0.00'),
		)
		total_concluido += sum(
			(task.valor for task in cliente.tasks_colaboradores.filter(concluido=True)),
			Decimal('0.00'),
		)
		valor_restante = festa_info.valor_total_contrato - total_concluido
		totais_por_tipo[cliente.tipo_evento]['total'] += valor_restante

	cores = {
		Cliente.TipoEvento.CASAMENTO: '#d4af37',
		Cliente.TipoEvento.FESTA_DIVERSA: '#7cb76f',
		Cliente.TipoEvento.ALUGUEL: '#6fa8dc',
	}
	for item in totais:
		item['cor'] = cores[item['tipo']]

	maior_total = max((item['total'] for item in totais), default=Decimal('0.00'))
	if maior_total <= Decimal('0.00'):
		maior_total = Decimal('1.00')

	for item in totais:
		item['percentual'] = float((item['total'] / maior_total) * Decimal('100.00'))

	total_geral = sum((item['total'] for item in totais), Decimal('0.00'))
	ticket_medio = Decimal('0.00')
	if total_clientes > 0:
		ticket_medio = (total_geral / Decimal(total_clientes)).quantize(Decimal('0.01'))

	for item in totais:
		if total_geral > Decimal('0.00'):
			item['percentual_total'] = float((item['total'] / total_geral) * Decimal('100.00'))
		else:
			item['percentual_total'] = 0.0

	chart_data = [
		{
			'label': item['label'],
			'total': float(item['total']),
			'cor': item['cor'],
		}
		for item in totais
	]

	return render(
		request,
		'clientes/dashboard.html',
		{
			'totais': totais,
			'total_geral': total_geral,
			'total_clientes': total_clientes,
			'total_em_andamento': total_em_andamento,
			'total_finalizadas': total_finalizadas,
			'percentual_finalizadas': percentual_finalizadas,
			'percentual_em_andamento': percentual_em_andamento,
			'ticket_medio': ticket_medio,
			'proximos_eventos': proximos_eventos,
			'hoje': hoje,
			'chart_data': chart_data,
		},
	)


@login_required
def cadastrar_cliente(request):
	tipo_evento = request.GET.get('aba', Cliente.TipoEvento.CASAMENTO)
	if tipo_evento not in TIPOS_VALIDOS:
		tipo_evento = Cliente.TipoEvento.CASAMENTO

	if request.method == 'POST':
		form = ClienteForm(request.POST)
		if form.is_valid():
			cliente = form.save(commit=False)
			cliente.usuario = request.user
			cliente.save()
			return redirect(f"{reverse('clientes:painel')}?aba={cliente.tipo_evento}")
	else:
		form = ClienteForm(initial={'tipo_evento': tipo_evento})

	return render(
		request,
		'clientes/cadastro_cliente.html',
		{
			'form': form,
			'aba_ativa': tipo_evento,
			'tipos_evento': Cliente.TipoEvento,
		},
	)


@login_required
def festa_cliente(request, cliente_id):
	cliente = Cliente.objects.filter(id=cliente_id, usuario=request.user).first()
	if cliente is None:
		messages.warning(request, 'Cliente nao encontrado para a sua conta.')
		return redirect('clientes:painel')
	eh_aluguel = cliente.tipo_evento == Cliente.TipoEvento.ALUGUEL
	abas_disponiveis = {'materiais'} if eh_aluguel else ABAS_INTERNAS_VALIDAS
	aba_padrao = 'materiais' if eh_aluguel else 'fornecedores'
	aba_interna = request.GET.get('aba_interna', aba_padrao)
	if aba_interna not in abas_disponiveis:
		aba_interna = aba_padrao

	festa_info = FestaInfo.objects.filter(cliente=cliente).first()
	if festa_info is None:
		festa_info = FestaInfo(cliente=cliente, valor_total_contrato=Decimal('0.00'))

	contrato_definido = festa_info.pk is not None
	mostrar_form_contrato = ((not contrato_definido) or request.GET.get('editar_contrato') == '1') and not cliente.finalizada

	if request.method == 'POST':
		action = request.POST.get('action')
		bloqueio = bloquear_se_finalizada(request, cliente, aba_interna)
		if bloqueio is not None:
			return bloqueio

		if eh_aluguel and action in {'adicionar_fornecedor', 'adicionar_colaborador'}:
			messages.warning(request, 'Na aba Aluguel, apenas materiais/pecas podem ser gerenciados.')
			return redirect(url_festa(cliente.id, aba_interna='materiais'))

		if action == 'salvar_contrato':
			if contrato_definido:
				contrato_form = FestaInfoForm(request.POST, instance=festa_info)
			else:
				contrato_form = FestaInfoForm(request.POST)
			fornecedor_form = FornecedorTaskForm()
			material_form = MaterialTaskForm()
			if contrato_form.is_valid():
				if contrato_definido:
					festa_info = contrato_form.save()
				else:
					festa_info = contrato_form.save(commit=False)
					festa_info.cliente = cliente
					festa_info.save()
				return redirect(url_festa(cliente.id, aba_interna=aba_interna, fragment='resumo-festa'))

		elif action == 'adicionar_fornecedor':
			contrato_form = FestaInfoForm(instance=festa_info)
			fornecedor_form = FornecedorTaskForm(request.POST)
			material_form = MaterialTaskForm()
			colaborador_form = ColaboradorTaskForm()
			if fornecedor_form.is_valid():
				task = fornecedor_form.save(commit=False)
				task.cliente = cliente
				task.concluido = task.pago
				task.save()
				return redirect(url_festa(cliente.id, aba_interna='fornecedores'))

		elif action == 'adicionar_material':
			contrato_form = FestaInfoForm(instance=festa_info)
			fornecedor_form = FornecedorTaskForm()
			material_form = MaterialTaskForm(request.POST)
			colaborador_form = ColaboradorTaskForm()
			if material_form.is_valid():
				material = material_form.save(commit=False)
				material.cliente = cliente
				material.save()
				return redirect(url_festa(cliente.id, aba_interna='materiais'))

		elif action == 'adicionar_colaborador':
			contrato_form = FestaInfoForm(instance=festa_info)
			fornecedor_form = FornecedorTaskForm()
			material_form = MaterialTaskForm()
			colaborador_form = ColaboradorTaskForm(request.POST)
			if colaborador_form.is_valid():
				colaborador = colaborador_form.save(commit=False)
				colaborador.cliente = cliente
				colaborador.concluido = colaborador.pago
				colaborador.save()
				return redirect(url_festa(cliente.id, aba_interna='colaboradores'))

		else:
			contrato_form = FestaInfoForm(instance=festa_info)
			fornecedor_form = FornecedorTaskForm()
			material_form = MaterialTaskForm()
			colaborador_form = ColaboradorTaskForm()
	else:
		contrato_form = FestaInfoForm(instance=festa_info)
		fornecedor_form = FornecedorTaskForm()
		material_form = MaterialTaskForm()
		colaborador_form = ColaboradorTaskForm()

	# Nao pagos aparecem primeiro; pagos vao para o final da lista.
	fornecedores = list(cliente.tasks_fornecedores.order_by('pago', 'criado_em'))
	materiais = list(cliente.tasks_materiais.order_by('concluido', 'criado_em'))
	colaboradores = list(cliente.tasks_colaboradores.order_by('pago', 'criado_em'))
	valor_total_contrato = festa_info.valor_total_contrato if festa_info.pk else Decimal('0.00')
	total_fornecedores = sum((task.valor for task in fornecedores), Decimal('0.00'))
	total_colaboradores = sum((task.valor for task in colaboradores), Decimal('0.00'))
	total_materiais = sum((item.valor_aluguel for item in materiais), Decimal('0.00'))
	total_pecas_alugadas = len(materiais)
	total_concluido = sum((task.valor for task in fornecedores if task.concluido), Decimal('0.00'))
	total_concluido += sum((task.valor for task in colaboradores if task.concluido), Decimal('0.00'))
	valor_restante = valor_total_contrato - total_concluido

	return render(
		request,
		'clientes/festa_cliente.html',
		{
			'cliente': cliente,
			'contrato_form': contrato_form,
			'fornecedor_form': fornecedor_form,
			'material_form': material_form,
			'colaborador_form': colaborador_form,
			'fornecedores': fornecedores,
			'materiais': materiais,
			'colaboradores': colaboradores,
			'aba_interna': aba_interna,
			'mostrar_form_contrato': mostrar_form_contrato,
			'contrato_definido': contrato_definido,
			'valor_total_contrato': valor_total_contrato,
			'total_fornecedores': total_fornecedores,
			'total_colaboradores': total_colaboradores,
			'total_materiais': total_materiais,
			'total_pecas_alugadas': total_pecas_alugadas,
			'total_concluido': total_concluido,
			'valor_restante': valor_restante,
			'eh_aluguel': eh_aluguel,
			'abas_disponiveis': abas_disponiveis,
			'aba_ativa': cliente.tipo_evento,
			'tipos_evento': Cliente.TipoEvento,
		},
	)


@login_required
def finalizar_festa(request, cliente_id):
	if request.method != 'POST':
		return redirect('clientes:painel')

	cliente = get_object_or_404(Cliente, id=cliente_id, usuario=request.user)
	if not cliente.finalizada:
		cliente.finalizada = True
		cliente.save(update_fields=['finalizada'])
		messages.success(request, 'Festa finalizada com sucesso.')

	return redirect(f"{reverse('clientes:painel')}?aba={cliente.tipo_evento}")


@login_required
def alternar_task_pago(request, cliente_id, task_id):
	if request.method != 'POST':
		return redirect(url_festa(cliente_id, aba_interna='fornecedores'))

	task = get_object_or_404(
		FornecedorTask,
		id=task_id,
		cliente_id=cliente_id,
		cliente__usuario=request.user,
	)
	bloqueio = bloquear_se_finalizada(request, task.cliente, 'fornecedores')
	if bloqueio is not None:
		return bloqueio
	task.pago = not task.pago
	task.concluido = task.pago
	task.save(update_fields=['pago', 'concluido'])
	return redirect(url_festa(cliente_id, aba_interna='fornecedores'))


@login_required
def editar_task(request, cliente_id, task_id):
	cliente = get_object_or_404(Cliente, id=cliente_id, usuario=request.user)
	task = get_object_or_404(
		FornecedorTask,
		id=task_id,
		cliente_id=cliente_id,
		cliente__usuario=request.user,
	)
	bloqueio = bloquear_se_finalizada(request, cliente, 'fornecedores')
	if bloqueio is not None:
		return bloqueio

	if request.method == 'POST':
		form = FornecedorTaskForm(request.POST, instance=task)
		if form.is_valid():
			task_atualizada = form.save(commit=False)
			task_atualizada.concluido = task_atualizada.pago
			task_atualizada.save()
			return redirect(url_festa(cliente_id, aba_interna='fornecedores'))
	else:
		form = FornecedorTaskForm(instance=task)

	return render(
		request,
		'clientes/editar_task.html',
		{
			'cliente': cliente,
			'task': task,
			'form': form,
			'aba_ativa': cliente.tipo_evento,
			'tipos_evento': Cliente.TipoEvento,
		},
	)


@login_required
def excluir_task(request, cliente_id, task_id):
	cliente = get_object_or_404(Cliente, id=cliente_id, usuario=request.user)
	task = get_object_or_404(
		FornecedorTask,
		id=task_id,
		cliente_id=cliente_id,
		cliente__usuario=request.user,
	)
	bloqueio = bloquear_se_finalizada(request, cliente, 'fornecedores')
	if bloqueio is not None:
		return bloqueio

	if request.method == 'POST':
		task.delete()
		return redirect(url_festa(cliente_id, aba_interna='fornecedores'))

	return render(
		request,
		'clientes/excluir_task.html',
		{
			'cliente': cliente,
			'task': task,
			'aba_ativa': cliente.tipo_evento,
			'tipos_evento': Cliente.TipoEvento,
		},
	)


@login_required
def alternar_material_concluido(request, cliente_id, task_id):
	if request.method != 'POST':
		return redirect(url_festa(cliente_id, aba_interna='materiais'))

	task = get_object_or_404(
		MaterialTask,
		id=task_id,
		cliente_id=cliente_id,
		cliente__usuario=request.user,
	)
	bloqueio = bloquear_se_finalizada(request, task.cliente, 'materiais')
	if bloqueio is not None:
		return bloqueio
	task.concluido = not task.concluido
	task.save(update_fields=['concluido'])
	return redirect(url_festa(cliente_id, aba_interna='materiais'))


@login_required
def editar_material_task(request, cliente_id, task_id):
	cliente = get_object_or_404(Cliente, id=cliente_id, usuario=request.user)
	task = get_object_or_404(
		MaterialTask,
		id=task_id,
		cliente_id=cliente_id,
		cliente__usuario=request.user,
	)
	bloqueio = bloquear_se_finalizada(request, cliente, 'materiais')
	if bloqueio is not None:
		return bloqueio

	if request.method == 'POST':
		form = MaterialTaskForm(request.POST, instance=task)
		if form.is_valid():
			form.save()
			return redirect(url_festa(cliente_id, aba_interna='materiais'))
	else:
		form = MaterialTaskForm(instance=task)

	return render(
		request,
		'clientes/editar_material_task.html',
		{
			'cliente': cliente,
			'task': task,
			'form': form,
			'aba_ativa': cliente.tipo_evento,
			'tipos_evento': Cliente.TipoEvento,
		},
	)


@login_required
def excluir_material_task(request, cliente_id, task_id):
	cliente = get_object_or_404(Cliente, id=cliente_id, usuario=request.user)
	task = get_object_or_404(
		MaterialTask,
		id=task_id,
		cliente_id=cliente_id,
		cliente__usuario=request.user,
	)
	bloqueio = bloquear_se_finalizada(request, cliente, 'materiais')
	if bloqueio is not None:
		return bloqueio

	if request.method == 'POST':
		task.delete()
		return redirect(url_festa(cliente_id, aba_interna='materiais'))

	return render(
		request,
		'clientes/excluir_material_task.html',
		{
			'cliente': cliente,
			'task': task,
			'aba_ativa': cliente.tipo_evento,
			'tipos_evento': Cliente.TipoEvento,
		},
	)


@login_required
def alternar_colaborador_pago(request, cliente_id, task_id):
	if request.method != 'POST':
		return redirect(url_festa(cliente_id, aba_interna='colaboradores'))

	task = get_object_or_404(
		ColaboradorTask,
		id=task_id,
		cliente_id=cliente_id,
		cliente__usuario=request.user,
	)
	bloqueio = bloquear_se_finalizada(request, task.cliente, 'colaboradores')
	if bloqueio is not None:
		return bloqueio
	task.pago = not task.pago
	task.concluido = task.pago
	task.save(update_fields=['pago', 'concluido'])
	return redirect(url_festa(cliente_id, aba_interna='colaboradores'))


@login_required
def editar_colaborador_task(request, cliente_id, task_id):
	cliente = get_object_or_404(Cliente, id=cliente_id, usuario=request.user)
	task = get_object_or_404(
		ColaboradorTask,
		id=task_id,
		cliente_id=cliente_id,
		cliente__usuario=request.user,
	)
	bloqueio = bloquear_se_finalizada(request, cliente, 'colaboradores')
	if bloqueio is not None:
		return bloqueio

	if request.method == 'POST':
		form = ColaboradorTaskForm(request.POST, instance=task)
		if form.is_valid():
			task_atualizada = form.save(commit=False)
			task_atualizada.concluido = task_atualizada.pago
			task_atualizada.save()
			return redirect(url_festa(cliente_id, aba_interna='colaboradores'))
	else:
		form = ColaboradorTaskForm(instance=task)

	return render(
		request,
		'clientes/editar_colaborador_task.html',
		{
			'cliente': cliente,
			'task': task,
			'form': form,
			'aba_ativa': cliente.tipo_evento,
			'tipos_evento': Cliente.TipoEvento,
		},
	)


@login_required
def excluir_colaborador_task(request, cliente_id, task_id):
	cliente = get_object_or_404(Cliente, id=cliente_id, usuario=request.user)
	task = get_object_or_404(
		ColaboradorTask,
		id=task_id,
		cliente_id=cliente_id,
		cliente__usuario=request.user,
	)
	bloqueio = bloquear_se_finalizada(request, cliente, 'colaboradores')
	if bloqueio is not None:
		return bloqueio

	if request.method == 'POST':
		task.delete()
		return redirect(url_festa(cliente_id, aba_interna='colaboradores'))

	return render(
		request,
		'clientes/excluir_colaborador_task.html',
		{
			'cliente': cliente,
			'task': task,
			'aba_ativa': cliente.tipo_evento,
			'tipos_evento': Cliente.TipoEvento,
		},
	)
