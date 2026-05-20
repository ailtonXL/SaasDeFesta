# SaasDeFestas

Sistema Django para cadastro de clientes por tipo de evento:
- Casamentos
- Festas diversas
- Aluguel

Cada aba mostra:
- Nome do cliente
- Dia da festa

## Campos de cadastro
- Nome completo
- CPF (11 digitos numericos)
- CEP (8 digitos numericos)
- Endereco
- Tipo de evento
- Dia da festa

## Estrutura de diretorios

```text
SaasDeFestas/
  manage.py
  db.sqlite3
  SaasDeFestas/
    settings.py
    urls.py
    ...
  clientes/
    admin.py
    forms.py
    models.py
    urls.py
    views.py
    migrations/
    static/clientes/css/styles.css
    templates/clientes/
      base.html
      painel.html
      cadastro_cliente.html
```

## Como executar

1. Ative seu ambiente virtual.
2. Rode as migracoes:
   - `python manage.py migrate`
3. Inicie o servidor:
   - `python manage.py runserver`
4. Acesse:
   - `http://127.0.0.1:8000/`

## Bloquear acesso sem apagar dados

Como o sistema e SaaS mensal, quando um cliente parar de pagar voce pode bloquear apenas o login dele sem remover nenhum cadastro.

O Django ja possui isso no campo `is_active` da tabela `auth_user`:

- Bloquear login: definir `is_active = 0` (False)
- Reativar login: definir `is_active = 1` (True)

Exemplo direto no SQLite:

```sql
UPDATE auth_user SET is_active = 0 WHERE username = 'cliente_x';
UPDATE auth_user SET is_active = 1 WHERE username = 'cliente_x';
```

Observacao:
- Os dados de clientes/eventos/tasks permanecem no banco.
- A relacao entre `Cliente` e `Usuario` foi configurada com protecao contra exclusao acidental do usuario.

## Troca obrigatoria de senha no primeiro acesso

- Todo usuario comum novo entra com `obrigar_troca_senha = True`.
- No primeiro login, o sistema redireciona para `/accounts/password_change/`.
- Ate trocar a senha, o acesso as demais telas fica bloqueado.
- Apos trocar a senha, o acesso ao painel e liberado automaticamente.
- Nessa troca inicial nao e necessario informar a senha atual.
- A unica regra de senha ativa e: minimo de 6 caracteres.

### Forcar troca novamente via admin

Se precisar exigir nova troca de senha (exemplo: renovacao de seguranca):

1. Acesse `/admin/`.
2. Entre em `Clientes > Configuracoes de usuarios`.
3. Selecione os usuarios desejados.
4. Execute a acao `Forcar troca de senha no proximo login`.

Tambem existe a acao inversa `Remover obrigatoriedade de troca de senha`.

## Organizacao no admin por usuario

- Na tela de cada usuario do Django admin, os clientes vinculados aparecem dentro do proprio usuario.
- A configuracao de troca obrigatoria de senha tambem fica dentro do usuario.
- A listagem separada de clientes continua disponivel para consulta geral, com coluna de usuario responsavel.

## CSRF 403 no login (como resolver)

Se aparecer "Verificacao CSRF falhou" no login:

1. Faca um hard refresh da pagina (`Ctrl + Shift + R`).
2. Feche abas antigas do sistema e abra novamente o login.
3. Se necessario, limpe cookies de `127.0.0.1` no navegador.

O projeto ja usa nomes de cookie exclusivos para reduzir conflito com outros projetos Django locais:
- `saasdefestas_sessionid`
- `saasdefestas_csrftoken`
