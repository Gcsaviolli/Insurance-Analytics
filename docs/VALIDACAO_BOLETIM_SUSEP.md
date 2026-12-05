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

## Resseguro (conferência de 05/12/2026)

Fonte: Boletim Susep de setembro de 2026, versão 2, publicada em 09/11/2026 (corrige a capitalização das páginas 19 e 20). Seção de resseguros nas páginas 21 e 22. O PDF fica só na máquina local, em `audit/fontes/`, fora do Git. As referências estão no bloco `resseguro` de `config/susep_painel_inteligencia.json` e a aba Validations do Resseguro mostra a conferência linha a linha.

O que o Boletim mede: prêmio cedido pelas seguradoras em seguros de pessoas e danos, sem VGBL, líquido da comissão de resseguro. De janeiro a setembro de 2026 foram R$ 22,23 bi, ou 12,77% do prêmio emitido de R$ 174,13 bi. Por tipo de resseguradora: locais R$ 11,73 bi, admitidas R$ 5,02 bi e eventuais R$ 5,49 bi. Aceitações do exterior pelos locais até agosto: R$ 959,37 mi em prêmios e R$ 286,13 mi em retrocessões.

| Item (set/2026, acumulado no ano) | Boletim | Painel | Diferença | Situação |
|---|---:|---:|---:|---|
| Prêmio cedido líquido de comissão | 22,23 | 22,93 | +3,15% | Definição diferente |
| Cedido a resseguradoras locais, líquido | 11,73 | 12,28 | +4,72% | Definição diferente |
| Cedido a admitidas e eventuais, líquido | 10,51 | 10,65 | +1,30% | Definição diferente |
| Aceitos do exterior até agosto | 1,25 | | | Fora da base SES |

Por que não fecha ao real: o Boletim soma o que as cedentes declaram ter cedido no FIP, só em pessoas e danos sem VGBL. A base SES pública não traz a cessão pelo lado da cedente. Traz `Ses_cessoes_recebidas`, o que cada resseguradora declara ter recebido de todas as cedentes, sem identificar quem cedeu. O Quadro 23 das cedentes (cedido menos comissão) dá R$ 22,65 bi, ou +1,9%, mas junta seguradoras, EAPC e capitalização e não separa o VGBL. Por isso a aba mostra os dois valores e a diferença com a situação "Definição diferente". A tolerância de 0,1% não foi afrouxada.
