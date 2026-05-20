from django.urls import path

from . import views

app_name = 'clientes'

urlpatterns = [
    path('', views.painel, name='painel'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('cadastro/', views.cadastrar_cliente, name='cadastro_cliente'),
    path('<int:cliente_id>/festa/', views.festa_cliente, name='festa_cliente'),
    path('<int:cliente_id>/finalizar/', views.finalizar_festa, name='finalizar_festa'),
    path('<int:cliente_id>/tasks/<int:task_id>/pago/', views.alternar_task_pago, name='alternar_task_pago'),
    path('<int:cliente_id>/tasks/<int:task_id>/editar/', views.editar_task, name='editar_task'),
    path('<int:cliente_id>/tasks/<int:task_id>/excluir/', views.excluir_task, name='excluir_task'),
    path(
        '<int:cliente_id>/materiais/<int:task_id>/conclusao/',
        views.alternar_material_concluido,
        name='alternar_material_concluido',
    ),
    path('<int:cliente_id>/materiais/<int:task_id>/editar/', views.editar_material_task, name='editar_material_task'),
    path('<int:cliente_id>/materiais/<int:task_id>/excluir/', views.excluir_material_task, name='excluir_material_task'),
    path(
        '<int:cliente_id>/colaboradores/<int:task_id>/pago/',
        views.alternar_colaborador_pago,
        name='alternar_colaborador_pago',
    ),
    path(
        '<int:cliente_id>/colaboradores/<int:task_id>/editar/',
        views.editar_colaborador_task,
        name='editar_colaborador_task',
    ),
    path(
        '<int:cliente_id>/colaboradores/<int:task_id>/excluir/',
        views.excluir_colaborador_task,
        name='excluir_colaborador_task',
    ),
]
