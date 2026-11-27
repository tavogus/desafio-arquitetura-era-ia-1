# 0008. Guardar o relatório assíncrono na memória do processo

- Status: aceita
- Data: 2026-11-27
- Nível: software

## Contexto

F3 responde 202 e o resultado fica para depois (ADR 0004). Isso exige estado: identificador, progresso, falha ou relatório pronto. O requisito diz que sobreviver a um reinício da aplicação com tarefa em andamento não é cobrado. Cada serviço extra no compose precisa de um requisito que o justifique.

## Opções consideradas

1. Fila e worker em containers separados, com o estado no Postgres.
2. Tabela no Postgres que o gateway já usa, lida pela aplicação.
3. Um dicionário no processo da aplicação (`helpdesk.jobs`), com a tarefa numa thread.

## Decisão

A opção 3. O `POST` devolve em milissegundos, a thread percorre os lotes e o status lê o dicionário. Não há fila, não há worker e o Postgres continua sendo só o banco do gateway (ADR 0002). Perder um relatório no meio se o processo cair é aceitável: quem pediu vê 404 na próxima consulta e pede de novo. O painel não deduplica período; isso está fora de escopo.

## Consequências

Menos peças para operar. Um relatório em andamento não atravessa deploy da aplicação. O progresso (`150/5000`) só existe enquanto o processo vive.

## Evidência

O mês inteiro responde 202 com `Location: /reports/topics/status/{id}` e `Retry-After: 5` em cerca de 0,01 s. O status passa por `running` com progresso e, ao terminar, 303 para o resultado com `total_tickets` 5000. Não existe serviço de fila no `compose.yaml`.
