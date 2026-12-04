# Validação contra o Boletim Susep

Conferência feita em 03/12/2026 entre os números do painel e os boletins mensais oficiais da SUSEP
(Boletim Susep de dezembro de 2025 e de setembro de 2026, publicados em gov.br/susep).
Valores em R$ bilhões, acumulados no ano. O boletim considera seguros de danos e de pessoas, sem VGBL.

## Dezembro de 2025

| Indicador | Boletim Susep | Painel | Diferença |
|---|---:|---:|---:|
| Seguros (danos + pessoas), pela DRE das companhias | 223,30 | 223,53 | +0,1% |
| Seguros (danos + pessoas), pela base por ramo | 223,30 | 204,98 | **-8,2%** |
| Seguros de danos | 145,71 | 145,65 | 0,0% |
| Auto | 61,58 | 61,55 | 0,0% |
| Rural | 12,91 | 12,90 | -0,1% |
| Habitacional | 8,02 | 8,04 | +0,2% |
| Transporte | 6,61 | 6,60 | -0,2% |
| Responsabilidade civil | 4,51 | 4,57 | +1,3% |
| Seguros de pessoas | 77,59 | 59,33 | **-23,5%** |
| Prestamista | 21,65 | 21,79 | +0,6% |
| Acidentes pessoais | 9,58 | 9,50 | -0,8% |
| Vida | 38,53 | cerca de 21,5 | **cerca de -44%** |
| Indenizações de seguros | 79,19 | 79,18 | 0,0% |

## Setembro de 2026

| Indicador | Boletim Susep | Painel | Diferença |
|---|---:|---:|---:|
| Seguros (danos + pessoas), pela DRE das companhias | 174,13 | 174,35 | +0,1% |
| Seguros (danos + pessoas), pela base por ramo | 174,13 | 159,34 | **-8,5%** |
| Seguros de danos | 111,79 | 111,65 | -0,1% |
| Auto | 47,99 | 47,94 | -0,1% |
| Rural | 9,04 | 9,03 | -0,1% |
| Seguros de pessoas | 62,34 | 47,69 | **-23,5%** |
| Indenizações de seguros | 62,12 | 62,14 | 0,0% |

## Conclusão (03/12/2026, antes da correção)

1. Seguros de danos, indenizações e o total pela DRE batem com o boletim, com diferença de até 0,2% (RC 1,3%).
2. A diferença está toda em **seguro de vida individual (ramo 1391)** das seguradoras de vida e previdência.
   Nessas companhias o arquivo por ramo (Ses_seguros), que o painel usa para prêmio por ramo, traz bem menos prêmio
   do que o arquivo por UF (SES_UF2) e do que a DRE. Exemplos de 2025: Prudential 5,43 no SES_UF2 e zero no Ses_seguros,
   Bradesco Vida e Previdência 8,84 contra 0,59, MetLife 1,17 contra 0,03, Mongeral 1,40 contra 0,31.
   No SES_UF2, Vida em Grupo (0993) mais Vida (1391) somam 38,37, quase o valor do boletim (38,53).
3. Por isso o "Prêmio emitido" do topo do painel e o ranking de grupos subestimam o mercado de pessoas em cerca de R$ 18 bi
   em 2025, e quem vende vida individual (Prudential, Bradesco Vida, MetLife, Mongeral, Icatu, XP) aparece menor do que é.

**Situação em 04/12/2026: corrigido.** O prêmio emitido bruto passou a somar o prêmio em capitalização fora do VGBL
(regra registrada na Nota 6 das Notas Explicativas). Com isso o total do painel bate com o Painel de Inteligência da SUSEP
(tabela abaixo) e as companhias de vida individual voltaram às posições corretas no ranking. Os números acima ficam
como registro do diagnóstico.

## Painel de Inteligência do Mercado de Seguros (conferência de 04/12/2026)

Fonte: Painel Susep (www2.susep.gov.br/safe/menuestatistica/pims.html), aba "Danos e Pessoas",
dados de jan/2021 a set/2026, atualizado em 30/11/2026. Valores em R$ bilhões, acumulados no ano, sem VGBL.
O painel da SUSEP chama de "Prêmios" o prêmio emitido e de "Sinistros" os sinistros ocorridos.
No Insurance Analytics a comparação é com "Prêmio emitido bruto" e "Sinistros ocorridos brutos".

| Indicador | Painel Susep | Insurance Analytics | Diferença |
|---|---:|---:|---:|
| Dez/2025 · Prêmio emitido, danos + pessoas | 223,287 | 204,984 | **-8,2%** |
| Dez/2025 · Prêmio emitido, danos | 145,700 | 145,660 | 0,0% |
| Dez/2025 · Prêmio emitido, pessoas | 77,587 | 59,324 | **-23,5%** |
| Dez/2025 · Sinistros ocorridos, danos + pessoas | 79,182 | 79,182 | 0,0% |
| Dez/2025 · Sinistros ocorridos, danos | 62,732 | 62,732 | 0,0% |
| Dez/2025 · Sinistros ocorridos, pessoas | 16,450 | 16,450 | 0,0% |
| Set/2026 · Prêmio emitido, danos + pessoas | 174,161 | 159,340 | **-8,5%** |
| Set/2026 · Prêmio emitido, danos | 111,789 | 111,649 | -0,1% |
| Set/2026 · Prêmio emitido, pessoas | 62,373 | 47,691 | **-23,5%** |
| Set/2026 · Sinistros ocorridos, danos + pessoas | 62,139 | 62,139 | 0,0% |
| Set/2026 · Sinistros ocorridos, danos | 49,166 | 49,165 | 0,0% |
| Set/2026 · Sinistros ocorridos, pessoas | 12,974 | 12,974 | 0,0% |

Pessoas no Insurance Analytics = macro-ramos 09 (Pessoas Coletivo), 13 (Pessoas Individual) e 22 (Pessoas EFPC).
Danos = total menos pessoas.

Resultado: sinistros ocorridos batem até o real em danos e em pessoas. Prêmio emitido de danos bate (diferença de até 0,1%).
A única diferença é o prêmio emitido de pessoas, a mesma lacuna de vida individual (ramo 1391) descrita acima:
os sinistros desses ramos estão completos no Ses_seguros, só o prêmio vem a menor.

## Depois da correção (04/12/2026)

A causa foi confirmada: o prêmio que faltava está na coluna `premio_emitido_cap` (prêmio emitido em regime de
capitalização) da própria Ses_seguros. Desde 04/12/2026 o prêmio emitido bruto soma essa coluna, exceto nos ramos
de VGBL (0992, 0994 e 1392). Detalhes e quebra de série na Nota 6 de `docs_susep/NOTAS_EXPLICATIVAS.md`.

| Indicador | Painel Susep | Insurance Analytics | Diferença |
|---|---:|---:|---:|
| Dez/2025 · Prêmio emitido, danos + pessoas | 223,287 | 223,548 | +0,1% |
| Dez/2025 · Prêmio emitido, danos | 145,700 | 145,659 | 0,0% |
| Dez/2025 · Prêmio emitido, pessoas | 77,587 | 77,888 | +0,4% |
| Set/2026 · Prêmio emitido, danos + pessoas | 174,161 | 174,294 | +0,1% |
| Set/2026 · Prêmio emitido, danos | 111,789 | 111,649 | -0,1% |
| Set/2026 · Prêmio emitido, pessoas | 62,373 | 62,646 | +0,4% |

Contra o Boletim Susep, o total de dez/2025 passa de -8,2% para +0,1% (223,30 contra 223,55), o mesmo valor da DRE.
Sinistros ocorridos não mudam e continuam batendo até o real.

Situação: **corrigido**.
