# Plano de refatoração

O objetivo é tirar o SDK e o nome do modelo de dentro das features sem mudar o contrato HTTP da v1. O juiz é a suíte em `tests/characterization/` mais a métrica em `metrics/coupling.py`.

## Componentes-alvo

Medição da `v1-coupled` (`metrics/results/v1-coupled.csv`):

| Componente | Ca | Ce | I | A | D | Leitura |
|---|---:|---:|---:|---:|---:|---|
| config | 6 | 0 | 0.00 | 0.00 | 1.00 | Zona de dor. Folha concreta: credencial, URL e nome de modelo. |
| llm | 4 | 1 | 0.20 | 0.00 | 0.80 | Zona de dor. As quatro features importam o cliente concreto. |
| schemas | 5 | 0 | 0.00 | 0.00 | 1.00 | Zona de dor pela fórmula. Tipos de valor do contrato, estáveis por natureza. |
| classification, suggestion, extraction | 1 | 3 | 0.75 | 0.00 | 0.25 | Fora da zona. Dependem de config, llm e schemas. |
| report | 1 | 4 | 0.80 | 0.00 | 0.20 | Fora da zona. Também depende de tickets. |
| tickets | 1 | 1 | 0.50 | 0.00 | 0.50 | Na fronteira, fora da zona (I não é menor que 0,5). |
| main | 0 | 5 | 1.00 | 0.00 | 0.00 | Ponto de composição, instável como deve ser. |

`llm` e `config` são o alvo. As features não estão na zona de dor; o problema é que todas apontam para um detalhe volátil (provider, modelo, chave).

## Estratégia

1. **Inverter a dependência.** `ports.ModelGateway` e `ports.TicketSource` são `Protocol`. A feature pede uma capacidade lógica; não escolhe SDK.
2. **Aumentar A onde a mudança dói.** O módulo `ports` fica abstrato e estável (A alto, I baixo), sobre a Main Sequence.
3. **Reduzir Ca do cliente.** O código que chama o gateway mora em `adapters.gateway` e só `main` o importa. Nenhuma feature o importa.
4. **Compor, não herdar a infraestrutura.** `main` instancia `GatewayClient` e `FileTicketSource` e entrega para as funções das features.
5. **Apagar `config` como módulo.** Variável de ambiente é lida no ponto de composição. Nome físico de modelo e chave de provider saem de `app/` e vão para `gateway/config.yaml`.

## Critério de pronto

- `pytest tests/characterization -q` verde, com `git diff v1-coupled -- tests/characterization/` vazio.
- Na medição, nenhum componente de feature e nem `adapters.gateway` na zona de dor (A < 0,5, I < 0,5 e D ≥ 0,5 ao mesmo tempo).
- `schemas` pode continuar na zona: são os tipos do contrato, e o ADR da métrica registra isso. Não é exceção para feature nem para o cliente do gateway.
- `grep` em `app/` não encontra `gpt-fake`, `claude-fake` nem as chaves dos providers.

## Piloto

Alvo: só `classification`. Foi criado `ports.ModelGateway` e `llm.SdkGateway`. A classificação passou a receber o gateway; as outras features continuaram importando `llm` e `config`.

| Componente | Antes (v1) | Depois do piloto |
|---|---|---|
| llm | Ca 4, Ce 1, I 0.20, D 0.80 | Ca 4, Ce 2, I 0.33, D 0.67 |
| config | Ca 6, Ce 0, I 0.00, D 1.00 | Ca 6, Ce 0, I 0.00, D 1.00 |
| classification | Ca 1, Ce 3, I 0.75, D 0.25 | Ca 1, Ce 2, I 0.67, D 0.33 |
| ports | não existia | Ca 2, Ce 0, I 0.00, A 1.00, D 0.00 |

`llm` melhorou e continuou na zona de dor. `config` não se moveu. A classificação se afastou um pouco da Main Sequence porque perdeu uma dependência eferente (`config`) sem deixar de ser concreta.

## Revisão do plano

O piloto mostrou que inverter uma feature não desfaz o acoplamento: o cliente concreto continua estável enquanto as outras três features e o próprio `main` o importam. O critério de pronto deixa de ser "diminuir o D de cada feature" — elas já estavam fora da zona, e o piloto aumentou o D da classificação de 0,25 para 0,33. O critério passa a ser tirar `llm` e `config` da zona, com o cliente novo importado só pelo ponto de composição.

A escala, então, não repete o piloto feature por feature em cima do SDK antigo. Apaga `llm.py` e `config.py`, coloca um único `adapters.gateway` na frente do AI Gateway e faz as quatro features dependerem só de `ports` e `schemas`.

## Handoff para o agente

O que foi entregue ao agente (Cursor, nesta sessão):

- este plano, com o piloto já medido e a revisão acima;
- a suíte de caracterização, que tinha de continuar verde e intocada;
- `metrics/coupling.py`, como juiz numérico;
- a restrição de manter rotas e corpos síncronos, com modelo large atrás de cada capacidade;
- a restrição de não deixar nome físico de modelo nem chave de provider em `app/`.

Como a entrega foi aceita: a suíte passou contra o compose (8 testes, mesmos corpos da v1) e a medição seguinte ficou com um único componente na zona de dor, `schemas`. `adapters.gateway` tem Ca 1, Ce 1, I 0,50, A 0, D 0,50: fora da zona, e o único importador é `main`. Uma entrega em que alguma feature importasse `adapters.gateway`, ou em que a suíte mudasse de corpo, seria rejeitada e refeita.

Medição depois da escala (`metrics/results/v2-decoupled.csv`):

| Componente | Ca | Ce | I | A | D |
|---|---:|---:|---:|---:|---:|
| adapters.gateway | 1 | 1 | 0.50 | 0.00 | 0.50 |
| classification | 1 | 2 | 0.67 | 0.00 | 0.33 |
| extraction | 1 | 2 | 0.67 | 0.00 | 0.33 |
| suggestion | 1 | 2 | 0.67 | 0.00 | 0.33 |
| report | 1 | 2 | 0.67 | 0.00 | 0.33 |
| tickets | 1 | 1 | 0.50 | 0.00 | 0.50 |
| ports | 6 | 0 | 0.00 | 0.67 | 0.33 |
| schemas | 5 | 0 | 0.00 | 0.00 | 1.00 |
| main | 0 | 7 | 1.00 | 0.00 | 0.00 |

Zona de dor: só `schemas`.
