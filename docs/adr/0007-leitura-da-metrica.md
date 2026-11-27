# 0007. Ler a Main Sequence e declarar o que é estável por natureza

- Status: aceita
- Data: 2026-11-27
- Nível: software

## Contexto

A régua do requisito 3 mede cada módulo de `app/helpdesk`. Na v1, `config` (D 1,00), `llm` (D 0,80) e `schemas` (D 1,00) caem na zona de dor. O piloto em `classification` moveu `llm` só até D 0,67 e não tirou `config` do lugar; o plano foi revisto por causa disso (`docs/refactoring-plan.md`).

Na main a zona de dor é A < 0,5, I < 0,5 e D ≥ 0,5 ao mesmo tempo. `schemas` continua com A 0,00, I 0,00 e D 1,00.

## Opções consideradas

1. Tratar todo ponto na zona de dor como defeito, inclusive os tipos do contrato.
2. Declarar `schemas` estável por natureza e não abrir exceção para feature nem para o cliente do gateway.
3. Criar um import artificial para tirar `schemas` da zona.

## Decisão

A opção 2. `schemas.py` só tem modelos pydantic do contrato HTTP (entrada, classificação, sugestão, extração, período, tema, relatório). Não tem regra. Quase todo mundo depende dele e ele não depende de nenhum componente nosso, então I é 0 e A é 0: a fórmula empurra tipos de valor para a zona de dor. Mudam quando o contrato muda, não quando o provider muda.

Não entram nessa exceção: `classification`, `suggestion`, `extraction`, `report` e `adapters.gateway`. Na main, o cliente do gateway tem Ca 1, Ce 1, I 0,50, A 0,00, D 0,50. I não é menor que 0,5, então está fora da zona. Só `main` o importa.

## Consequências

A métrica continua apontando `schemas` como dor, e o texto desta decisão diz por que isso não manda refatorar o módulo. Um componente novo de comportamento que cair na zona não herda essa desculpa.

## Evidência

`metrics/results/main.csv`. O script da main, rodado sobre um checkout da `v1-coupled`, reproduz `metrics/results/v1-coupled.csv`.
