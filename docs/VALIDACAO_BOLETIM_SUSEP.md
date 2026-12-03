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

## Conclusão

1. Seguros de danos, indenizações e o total pela DRE batem com o boletim, com diferença de até 0,2% (RC 1,3%).
2. A diferença está toda em **seguro de vida individual (ramo 1391)** das seguradoras de vida e previdência.
   Nessas companhias o arquivo por ramo (Ses_seguros), que o painel usa para prêmio por ramo, traz bem menos prêmio
   do que o arquivo por UF (SES_UF2) e do que a DRE. Exemplos de 2025: Prudential 5,43 no SES_UF2 e zero no Ses_seguros,
   Bradesco Vida e Previdência 8,84 contra 0,59, MetLife 1,17 contra 0,03, Mongeral 1,40 contra 0,31.
   No SES_UF2, Vida em Grupo (0993) mais Vida (1391) somam 38,37, quase o valor do boletim (38,53).
3. Por isso o "Prêmio emitido" do topo do painel e o ranking de grupos subestimam o mercado de pessoas em cerca de R$ 18 bi
   em 2025, e quem vende vida individual (Prudential, Bradesco Vida, MetLife, Mongeral, Icatu, XP) aparece menor do que é.
