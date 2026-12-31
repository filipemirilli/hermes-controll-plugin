# Hermes Controll Plugin

Plugin nativo do Hermes Agent para integrar mensagens financeiras ao Controll.

## Arquitetura

`Telegram -> Hermes Agent -> plugin controll-finance -> API HTTPS do Controll`

O token e solicitado pelo instalador oficial do Hermes e salvo no `.env` do perfil.
Ele nao deve ser colocado em skills, prompts, arquivos versionados ou conversas.

## Requisitos

- Hermes Agent 0.20.0 ou posterior (com suporte ao isolamento `agent.secret_scope` do gateway multiplexado no Hermes v1.1.2+)
- Controll com a integracao `transactions:write,reports:read` configurada (`reviews:write` para pendencias)
- Variavel obrigatoria `CONTROLL_API_URL` com a URL HTTPS base da sua instancia (ex.: `https://seu-controll.exemplo.com`)
- Variavel secreta `CONTROLL_API_TOKEN`

## Ferramentas

- `controll_reviews`: consulta, cria duvidas, marca como perguntadas, resolve ou ignora pendencias privadas no Telegram
- `controll_create_transaction`: registra receitas e despesas operacionais, incluindo forma de pagamento e banco
- `controll_register_credit_card_invoice`: registra todos os itens de uma fatura de cartao no vencimento e agenda somente as parcelas futuras
- `controll_list_transactions`: consulta lancamentos criados pelo Hermes e lancamentos do Open Finance ja aprovados (somente leitura)
- `controll_update_transaction`: corrige um lancamento feito pelo Hermes
- `controll_delete_transaction`: exclui um lancamento apos confirmacao explicita
- `controll_monthly_report`: consulta o resumo mensal

O plugin identifica Filipe, Renata ou Conjunta, forma de pagamento (débito, crédito, Pix,
em conta ou boleto) e o banco utilizado. Se algum desses dados nao estiver claro na mensagem, ele pede
uma confirmacao objetiva em vez de inventar. Tambem bloqueia repeticoes exatas ate que o
usuario confirme que o segundo lancamento e realmente desejado.

Para faturas de cartao, o Hermes usa o vencimento mostrado na propria fatura como a data
de desembolso. Uma compra `3/10` em uma fatura que vence em 10/08 cria `3/10` em 10/08 e
somente `4/10` a `10/10` nos vencimentos futuros. Parcelas anteriores nunca sao criadas e
o pagamento total da fatura nao e registrado como uma despesa adicional, evitando dupla
contagem. Ao receber a fatura seguinte, as parcelas que ja estavam programadas sao
conferidas pelo identificador estavel e retornam como ja registradas, sem criar uma segunda
despesa.

Investimentos, aportes, resgates, transferencias, saldo inicial e ajustes patrimoniais
ficam fora da ferramenta para preservar a contabilidade correta.
Esses registros continuam sendo feitos manualmente no Controll.

## Migracao do perfil financeiro

Depois da ativacao, o Controll deve ser a unica fonte ativa dos lancamentos. O banco
SQLite e os relatorios antigos do Hermes devem permanecer somente como arquivo historico
de leitura. Pause os crons antigos antes de usar o plugin em producao, evitando que os dois
sistemas continuem registrando ou enviando relatorios diferentes.

As orientacoes prontas para substituir as regras financeiras antigas estao em
[`PROFILE_FINANCEIRO_CONTROLL.md`](PROFILE_FINANCEIRO_CONTROLL.md).

## Testes

```bash
python -m unittest discover -s tests -v
```

## Pendências, Telegram e gateway multiplexado na versão 1.7.2

Atualize o plugin e o perfil financeiro usando PROFILE_FINANCEIRO_CONTROLL.md.
No Hermes v1.1.2+ (gateway multiplexado), `CONTROLL_API_URL` e `CONTROLL_API_TOKEN` sao lidas
de forma isolada por perfil via `agent.secret_scope.get_secret` (com fallback para `os.getenv`
apenas fora do modo multiplexado). Nao coloque o token no `.env` global de outros perfis.
O gateway deve fornecer `gateway.session_context.get_session_env`, incluindo plataforma,
ID da conversa privada e do remetente e, para criar perguntas, ID da mensagem.
A ferramenta `controll_reviews` aceita `list`, `mark_asked`, `ask`, `post` e `ignore`. Ela
identifica o titular pelo contexto da conversa privada (ou de um cron Telegram confiável
do próprio gateway na rotina de curadoria). Nunca forneça chaves Pluggy ao Hermes.
Responda com o identificador da pendência, por exemplo “P34 foi uma compra do casal no mercado”.

Para transferências entre Filipe e Renata, confirme se o titular quer registrar
uma receita ou despesa real antes de usar `confirm_transfer=true`. Ignore transferências
próprias. Pergunte se um recebimento é salário da **CGE (CLT)**, uma venda da
**Cromoz** ou outra receita quando a origem não estiver clara.

No servidor do Controll v.26, mantenha as permissões anteriores e adicione
`reviews:write` em CONTROLL_INTEGRATION_SCOPES. Configure também
CONTROLL_TELEGRAM_BOT_TOKEN e CONTROLL_TELEGRAM_CHATS como descrito em OPEN_FINANCE.md
do Controll. Quando o mapa de conversas está ativo, o servidor exige uma conversa
privada vinculada também para relatórios e lançamentos. Use o mesmo token aleatório
de pelo menos 32 caracteres em CONTROLL_API_TOKEN e CONTROLL_INTEGRATION_TOKEN.
Se revogar o acesso, faça a reativação com um novo token nos dois serviços.

Para modo **curadoria pelo Hermes**, defina `CONTROLL_TELEGRAM_DIRECT_REMINDERS=false`
no Controll: o servidor deixa de enviar avisos crus diretamente e o cron de curadoria
do Hermes analisa as pendências, ignora `blocked`, lança apenas alta confiança, marca as
dúvidas reais com `mark_asked` e envia somente o que precisa de esclarecimento.
