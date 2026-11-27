# 0003. Pedir capacidades lógicas, não modelos físicos

- Status: aceita
- Data: 2026-11-27
- Nível: solução

## Contexto

Os dois modelos large são equivalentes: a mesma entrada produz a mesma saída. Os mini são mais rápidos e mais baratos, e piores em pelo menos uma tarefa. Na v1 o nome físico estava em `config.py` (`gpt-fake-large` para F1 e F4, `claude-fake-large` para F2 e F3). A aplicação não tem motivo para conhecer essa escolha.

## Opções consideradas

1. Manter o nome físico na aplicação, lido de variável de ambiente.
2. Um nome lógico por feature (`helpdesk-classify`, `helpdesk-suggest`, `helpdesk-topics`, `helpdesk-extract`). O primário repete o provider da v1; o large do outro provider é o fallback técnico, com outro nome lógico que só o gateway conhece.
3. Um único nome lógico para as quatro features.

## Decisão

A opção 2. Cada feature pede a sua capacidade. O mapeamento físico fica em `gateway/config.yaml`. Um nome só para tudo impediria timeout e fallback diferentes: classificação cabe em 4 s de timeout, o lote de temas precisa de 20 s, a sugestão em streaming precisa de 25 s.

O primário preserva a escolha da v1, então o caminho feliz continua no mesmo modelo que a suíte de caracterização fixou. O large do outro provider é intercambiável e entra só quando o primário falha.

## Consequências

A aplicação não muda quando o modelo físico muda. Quatro capacidades em vez de uma dão política por feature, ao custo de mais entradas no `model_list`.

## Evidência

No caminho feliz, `/admin/calls` registra `gpt-fake-large` para classify e extract, e `claude-fake-large` para suggest e topics. O nome que a aplicação envia é o lógico; o físico só aparece na configuração do gateway.
