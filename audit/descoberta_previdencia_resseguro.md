# Descoberta: bases de previdência e resseguro (Fase 5)

Gerado a partir de `insurance_analytics.duckdb`. Somente leitura.

## Previdência

### `bronze.ses_contrib_benef`

- Linhas: 28.349
- Colunas: `coenti` (VARCHAR), `damesano` (VARCHAR), `tipoprod` (VARCHAR), `contrib` (VARCHAR), `benef` (VARCHAR)
- Companhias distintas (`coenti`): 124
- Período (`damesano`): 199906 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | contrib | benef |
|---|---|---|---|
| 2026 | 202609 | 11,854 | 0,393 |
| 2025 | 202512 | 15,265 | 0,422 |
| 2024 | 202412 | 19,709 | 0,451 |
| 2023 | 202312 | 17,217 | 0,402 |
| 2022 | 202212 | 15,538 | 0,404 |
| 2021 | 202112 | 15,338 | 0,400 |

Soma de todos os meses de 2026 em `contrib`: R$ 117,399 bi

Valores de `tipoprod`: PrevTrad (15119), PGBL (7084), VGBL (6146)

Amostra:

| coenti | damesano | tipoprod | contrib | benef |
|---|---|---|---|---|
| 06491 | 200210 | PGBL | 2636358,7 | 570 |
| 11088 | 200504 | PrevTrad | 283239,62 | 8966,31 |
| 11134 | 202501 | PrevTrad | 570263,55 | 538559,32 |
| 10987 | 202311 | PrevTrad | 1692887,53 | 67112,15 |
| 05070 | 202405 | VGBL | 1424383661,7 | 1157835,01 |

### `bronze.ses_pgbl_contrib`

- Linhas: 133.073
- Colunas: `coenti` (VARCHAR), `valor` (VARCHAR), `damesano` (VARCHAR), `uf` (VARCHAR)
- Companhias distintas (`coenti`): 99
- Período (`damesano`): 200101 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | valor |
|---|---|---|
| 2026 | 202609 | 1,144 |
| 2025 | 202512 | 3,581 |
| 2024 | 202412 | 3,885 |
| 2023 | 202312 | 3,512 |
| 2022 | 202212 | 3,167 |
| 2021 | 202112 | 2,834 |

Soma de todos os meses de 2026 em `valor`: R$ 9,868 bi

Amostra:

| coenti | valor | damesano | uf |
|---|---|---|---|
| 02101 | 0 | 200903 | SP |
| 02101 | 50 | 201003 | SP |
| 02101 | 150 | 200506 | SP |
| 02101 | 25499,62 | 201107 | SP |
| 02101 | 100 | 201109 | TO |

### `bronze.ses_pgbl_uf`

- Linhas: 130.165
- Colunas: `coenti` (VARCHAR), `damesano` (VARCHAR), `uf` (VARCHAR), `contrib` (VARCHAR), `benefpago` (VARCHAR), `resgpago` (VARCHAR), `numpartic` (VARCHAR), `numbenef` (VARCHAR), `numresg` (VARCHAR)
- Companhias distintas (`coenti`): 99
- Período (`damesano`): 200101 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | contrib |
|---|---|---|
| 2026 | 202609 | 1,144 |
| 2025 | 202512 | 3,581 |
| 2024 | 202412 | 3,885 |
| 2023 | 202312 | 3,512 |
| 2022 | 202212 | 3,167 |
| 2021 | 202112 | 2,834 |

Soma de todos os meses de 2026 em `contrib`: R$ 9,868 bi

Amostra:

| coenti | damesano | uf | contrib | benefpago | resgpago | numpartic | numbenef | numresg |
|---|---|---|---|---|---|---|---|---|
| 06866 | 201305 | MA | 355930,81 | None | 752214,35 | 690 | None | 6 |
| 06866 | 201305 | MG | 2808069,65 | None | 2103848,56 | 4400 | None | 50 |
| 06866 | 201305 | MS | 232212,06 | None | 221494,52 | 937 | None | 3 |
| 06866 | 201305 | MT | 253112,79 | None | 147047,13 | 818 | None | 4 |
| 06866 | 201305 | PA | 773007,61 | None | 215938,49 | 1349 | None | 7 |

### `bronze.ses_pgbl_fundos`

- Linhas: 7.164
- Colunas: `coenti` (VARCHAR), `damesano` (VARCHAR), `fundos` (VARCHAR)
- Companhias distintas (`coenti`): 55
- Período (`damesano`): 200101 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | fundos |
|---|---|---|
| 2026 | 202609 | 301,429 |
| 2025 | 202512 | 274,574 |
| 2024 | 202412 | 237,803 |
| 2023 | 202312 | 216,165 |
| 2022 | 202212 | 189,108 |
| 2021 | 202112 | 170,369 |

Soma de todos os meses de 2026 em `fundos`: R$ 2.596,944 bi

Amostra:

| coenti | damesano | fundos |
|---|---|---|
| 03166 | 200407 | 37870348,5 |
| 03166 | 200506 | 59363719,84 |
| 03166 | 200606 | 86047114,83 |
| 03166 | 200608 | 84617842,07 |
| 03166 | 200702 | 107257343,27 |

### `bronze.ses_pgbl_resgates`

- Linhas: 18.237
- Colunas: `damesano` (VARCHAR), `coenti` (VARCHAR), `resg_total` (VARCHAR), `resg_parcial` (VARCHAR), `resg_pag_programado` (VARCHAR)
- Companhias distintas (`coenti`): 42
- Período (`damesano`): 200401 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | resg_total | resg_parcial |
|---|---|---|---|
| 2026 | 202609 | 0,491 | 0,570 |
| 2025 | 202512 | 0,463 | 0,617 |
| 2024 | 202412 | 0,501 | 0,566 |
| 2023 | 202312 | 0,379 | 0,460 |
| 2022 | 202212 | 0,523 | 0,435 |
| 2021 | 202112 | 0,355 | 0,410 |

Soma de todos os meses de 2026 em `resg_total`: R$ 5,116 bi

Amostra:

| damesano | coenti | resg_total | resg_parcial | resg_pag_programado |
|---|---|---|---|---|
| 200907 | 04707 | 19288074,4 | 19907362,82 | 0 |
| 200807 | 05142 | 0 | 7374947,76 | 0 |
| 200907 | 05142 | 197629,78 | 8744989,14 | 0 |
| 201107 | 09938 | 1156954,24 | 670765,65 | 0 |
| 201209 | 06173 | 315619,58 | 76500 | 0 |

### `bronze.ses_vgbl_fundos`

- Linhas: 6.230
- Colunas: `coenti` (VARCHAR), `damesano` (VARCHAR), `fundos` (VARCHAR)
- Companhias distintas (`coenti`): 40
- Período (`damesano`): 200203 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | fundos |
|---|---|---|
| 2026 | 202609 | 1.561,186 |
| 2025 | 202512 | 1.416,187 |
| 2024 | 202412 | 1.245,768 |
| 2023 | 202312 | 1.096,811 |
| 2022 | 202212 | 942,530 |
| 2021 | 202112 | 827,205 |

Soma de todos os meses de 2026 em `fundos`: R$ 13.472,610 bi

Amostra:

| coenti | damesano | fundos |
|---|---|---|
| 03166 | 200412 | 5804497,55 |
| 03166 | 200610 | 23419181,94 |
| 04707 | 201112 | 25910351250,29 |
| 04707 | 200311 | 217069152,16 |
| 04707 | 200402 | 489614251,68 |

### `bronze.ses_vgbl_resgates`

- Linhas: 19.931
- Colunas: `damesano` (VARCHAR), `coenti` (VARCHAR), `resg_total` (VARCHAR), `resg_parcial` (VARCHAR), `resg_pag_programado` (VARCHAR)
- Companhias distintas (`coenti`): 37
- Período (`damesano`): 200401 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | resg_total | resg_parcial |
|---|---|---|---|
| 2026 | 202609 | 5,172 | 5,703 |
| 2025 | 202512 | 5,337 | 6,387 |
| 2024 | 202412 | 5,118 | 6,120 |
| 2023 | 202312 | 4,073 | 5,053 |
| 2022 | 202212 | 4,774 | 5,675 |
| 2021 | 202112 | 4,294 | 4,041 |

Soma de todos os meses de 2026 em `resg_total`: R$ 46,018 bi

Amostra:

| damesano | coenti | resg_total | resg_parcial | resg_pag_programado |
|---|---|---|---|---|
| 200703 | 06173 | 7175,23 | 9010,24 | 0 |
| 200812 | 03816 | 32624767,14 | 19069949,27 | 0 |
| 200601 | 08141 | 25965965,2 | 6532608,54 | 0 |
| 200409 | 09938 | 204990,19 | 220196,79 | 0 |
| 201111 | 04251 | 52162,09 | 0 | 0 |

### `bronze.ses_prev_uf`

- Linhas: 288.450
- Colunas: `coenti` (VARCHAR), `damesano` (VARCHAR), `uf` (VARCHAR), `contrib` (VARCHAR), `benefpago` (VARCHAR), `resgpago` (VARCHAR), `numpartic` (VARCHAR), `numbenef` (VARCHAR), `numresg` (VARCHAR)
- Companhias distintas (`coenti`): 129
- Período (`damesano`): 200101 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | contrib |
|---|---|---|
| 2026 | 202609 | 0,236 |
| 2025 | 202512 | 0,260 |
| 2024 | 202412 | 0,275 |
| 2023 | 202312 | 0,277 |
| 2022 | 202212 | 0,275 |
| 2021 | 202112 | 0,314 |

Soma de todos os meses de 2026 em `contrib`: R$ 2,165 bi

Amostra:

| coenti | damesano | uf | contrib | benefpago | resgpago | numpartic | numbenef | numresg |
|---|---|---|---|---|---|---|---|---|
| 01007 | 201001 | AL | 4311,09 | 336,86 | 0 | 1389 | 3 | 0 |
| 01007 | 200409 | BA | 846,42 | 0 | 0 | 2 | 0 | 0 |
| 01007 | 200709 | ES | 1560,7 | 0 | 0 | 513 | 0 | 0 |
| 01007 | 200808 | CE | 15207,19 | 0 | 0 | 5046 | 0 | 0 |
| 01007 | 200808 | DF | 19825,66 | 2506,67 | 0 | 6117 | 1 | 0 |

### `bronze.ses_prev_cap_uf`

- Linhas: 409.443
- Colunas: `coenti` (VARCHAR), `damesano` (VARCHAR), `uf` (VARCHAR), `valor` (VARCHAR)
- Companhias distintas (`coenti`): 163
- Período (`damesano`): 200101 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | valor |
|---|---|---|
| 2026 | 202609 | 3,958 |
| 2025 | 202512 | 6,473 |
| 2024 | 202412 | 7,109 |
| 2023 | 202312 | 6,403 |
| 2022 | 202212 | 5,904 |
| 2021 | 202112 | 5,250 |

Soma de todos os meses de 2026 em `valor`: R$ 35,677 bi

Amostra:

| coenti | damesano | uf | valor |
|---|---|---|---|
| 01007 | 200310 | MS | 74 |
| 01007 | 200311 | PR | 121 |
| 01007 | 200311 | RJ | 450 |
| 01007 | 200311 | DF | 4217 |
| 01007 | 200311 | MG | 56 |

### `bronze.ses_prev_trad_resgates`

- Linhas: 20.382
- Colunas: `damesano` (VARCHAR), `coenti` (VARCHAR), `resg_total` (VARCHAR), `resg_parcial` (VARCHAR)
- Companhias distintas (`coenti`): 69
- Período (`damesano`): 200401 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | resg_total | resg_parcial |
|---|---|---|---|
| 2026 | 202609 | 0,163 | 0,041 |
| 2025 | 202512 | 0,190 | 0,045 |
| 2024 | 202412 | 0,188 | 0,050 |
| 2023 | 202312 | 0,229 | 0,053 |
| 2022 | 202212 | 0,173 | 0,057 |
| 2021 | 202112 | 0,153 | 0,044 |

Soma de todos os meses de 2026 em `resg_total`: R$ 1,340 bi

Amostra:

| damesano | coenti | resg_total | resg_parcial |
|---|---|---|---|
| 200603 | 03794 | 0 | 0 |
| 201204 | 03794 | 0 | 0 |
| 200705 | 03794 | 0 | 0 |
| 201307 | 03794 | 0 | 0 |
| 200906 | 03794 | 0 | 0 |

### `bronze.ses_prov_segprev`

- Linhas: 8.282
- Colunas: `coenti` (VARCHAR), `damesano` (VARCHAR), `valor` (VARCHAR)
- Companhias distintas (`coenti`): 67
- Período (`damesano`): 200301 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | valor |
|---|---|---|
| 2026 | 202609 | 363,418 |
| 2025 | 202512 | 337,032 |
| 2024 | 202412 | 305,518 |
| 2023 | 202312 | 284,673 |
| 2022 | 202212 | 262,102 |
| 2021 | 202112 | 240,321 |

Soma de todos os meses de 2026 em `valor`: R$ 3.158,412 bi

Amostra:

| coenti | damesano | valor |
|---|---|---|
| 01007 | 201207 | 2446005,43 |
| 01619 | 201207 | 818,28 |
| 06173 | 201211 | 41368085 |
| 02895 | 201207 | 225094955,83 |
| 09938 | 201301 | 605910989,29 |

### `bronze.ses_transferenciasexternas`

- Linhas: 17.915
- Colunas: `coenti` (VARCHAR), `damesano` (VARCHAR), `tipotransf` (VARCHAR), `tipoplano` (VARCHAR), `valor` (VARCHAR), `quantidade` (VARCHAR)
- Companhias distintas (`coenti`): 37
- Período (`damesano`): 200803 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | valor | quantidade |
|---|---|---|---|
| 2026 | 202609 | 8,978 | 0,000 |
| 2025 | 202512 | 9,051 | 0,000 |
| 2024 | 202412 | 8,586 | 0,000 |
| 2023 | 202312 | 7,543 | 0,000 |
| 2022 | 202212 | 8,020 | 0,000 |
| 2021 | 202112 | 9,640 | 0,000 |

Soma de todos os meses de 2026 em `valor`: R$ 71,045 bi

Valores de `tipotransf`: D (10056), R (7856), r (2), P (1)

Valores de `tipoplano`: VGBL (7835), PGBL (7632), Previdência (2165), PRGP (142), None (45), VRGP (43), PRI-Previdência (37), Vida Individual/Dotal (10), PAGP (3), VAGP (3)

Amostra:

| coenti | damesano | tipotransf | tipoplano | valor | quantidade |
|---|---|---|---|---|---|
| 02895 | 201009 | D | PGBL | 2950916,39 | 8 |
| 02895 | 201009 | D | VGBL | 134196,01 | 4 |
| 02895 | 201009 | R | PGBL | 154242,48 | 4 |
| 02895 | 201009 | R | VGBL | 1490140,01 | 5 |
| 02895 | 201010 | D | PGBL | 1050329,76 | 8 |

### `bronze.ses_quantprev_part`

- Linhas: 186.048
- Colunas: `coenti` (VARCHAR), `damesano` (VARCHAR), `tipo` (VARCHAR), `estoque` (VARCHAR), `inclusoes` (VARCHAR), `exclusoes` (VARCHAR), `cancelados` (VARCHAR)
- Companhias distintas (`coenti`): 122
- Período (`damesano`): 199906 a 202609

Amostra:

| coenti | damesano | tipo | estoque | inclusoes | exclusoes | cancelados |
|---|---|---|---|---|---|---|
| 10677 | 201008 | TRAD-APOSENTADORIA | 37 | 0 | 0 | 2 |
| 05975 | 200006 | TRAD-APOSENTADORIA | 121 | 0 | 0 | 22 |
| 10898 | 200903 | TRAD-APOSENTADORIA | 204 | 3 | 6 | 0 |
| 06211 | 200912 | TRAD-APOSENTADORIA | 0 | 0 | 0 | 0 |
| 05657 | 201011 | TRAD-APOSENTADORIA | 3 | 0 | 0 | 0 |

### `bronze.ses_quantprev_benef`

- Linhas: 98.789
- Colunas: `coenti` (VARCHAR), `damesano` (VARCHAR), `tipo` (VARCHAR), `estoque` (VARCHAR), `inclusoes` (VARCHAR), `exclusoes` (VARCHAR)
- Companhias distintas (`coenti`): 118
- Período (`damesano`): 199906 a 202609

Amostra:

| coenti | damesano | tipo | estoque | inclusoes | exclusoes |
|---|---|---|---|---|---|
| 10031 | 200212 | TRAD-APOSENTADORIA | 4 | 0 | 0 |
| 01007 | 201302 | TRAD-APOSENTADORIA | 39 | 0 | 0 |
| 10065 | 201306 | TRAD-APOSENTADORIA | 3796 | 312 | 1 |
| 10065 | 200805 | TRAD-APOSENTADORIA | 6134 | 413 | 387 |
| 10235 | 200112 | TRAD-APOSENTADORIA | 24766 | 214 | 2 |

## Resseguro

### `bronze.ses_cessoes_recebidas`

- Linhas: 230.120
- Colunas: `coenti` (VARCHAR), `damesano` (VARCHAR), `tipo_cessao` (VARCHAR), `gracodigo` (VARCHAR), `cessao` (VARCHAR), `recuperacao` (VARCHAR), `comissao` (VARCHAR), `corretagem` (VARCHAR)
- Companhias distintas (`coenti`): 364
- Período (`damesano`): 201501 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | cessao | recuperacao |
|---|---|---|---|
| 2026 | 202609 | 2,739 | 2,193 |
| 2025 | 202512 | 4,095 | 1,587 |
| 2024 | 202412 | 3,155 | 1,575 |
| 2023 | 202312 | 2,954 | 1,767 |
| 2022 | 202212 | 2,228 | 1,226 |
| 2021 | 202112 | 2,192 | 3,170 |

Soma de todos os meses de 2026 em `cessao`: R$ 32,314 bi

Valores de `tipo_cessao`: Resseguro (120469), Retrocessao (109651)

Amostra:

| coenti | damesano | tipo_cessao | gracodigo | cessao | recuperacao | comissao | corretagem |
|---|---|---|---|---|---|---|---|
| 06645 | 201501 | Retrocessao | 02 | 0 | -258 | 0 | 0 |
| 52795 | 201805 | Retrocessao | 06 | 15816 | 0 | 832 | 0 |
| 06661 | 201708 | Retrocessao | 07 | 0 | 0 | 0 | 0 |
| 53261 | 202310 | Retrocessao | 01 | 37205764 | 5374169 | 566446 | 0 |
| 51748 | 202303 | Retrocessao | 07 | 1883309 | 8044 | 1420126 | 0 |

### `bronze.ses_limite_ret`

- Linhas: 767.059
- Colunas: `coenti` (VARCHAR), `damesano` (VARCHAR), `coramo` (VARCHAR), `valor` (VARCHAR)
- Companhias distintas (`coenti`): 244
- Período (`damesano`): 200008 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | valor |
|---|---|---|
| 2026 | 202609 | 23,351 |
| 2025 | 202512 | 22,884 |
| 2024 | 202412 | 20,979 |
| 2023 | 202312 | 19,304 |
| 2022 | 202212 | 15,824 |
| 2021 | 202112 | 14,832 |

Soma de todos os meses de 2026 em `valor`: R$ 205,203 bi

Amostra:

| coenti | damesano | coramo | valor |
|---|---|---|---|
| 01007 | 201207 | 0977 | 1015000 |
| 05096 | 201111 | 0457 | 1262437,8964425 |
| 05436 | 200505 | 0739 | 905739,24 |
| 08737 | 200802 | 0523 | 691000 |
| 06190 | 201110 | 1061 | 2100000 |

### `bronze.limiteretproxvig`

- Linhas: 3.724
- Colunas: `coenti` (VARCHAR), `noenti` (VARCHAR), `coramo` (VARCHAR), `valor` (VARCHAR), `damesano` (VARCHAR)
- Companhias distintas (`coenti`): 141
- Período (`damesano`): 202609 a 202609

Totais no último mês de cada ano (R$ bi). Confira se a base é mensal ou acumulada:

| Ano | Mês | valor |
|---|---|---|
| 2026 | 202609 | 23,351 |

Soma de todos os meses de 2026 em `valor`: R$ 23,351 bi

Amostra:

| coenti | noenti | coramo | valor | damesano |
|---|---|---|---|---|
| 04383 | 180 SEGUROS S.A. | 0112 | 2046000 | 202609 |
| 04383 | 180 SEGUROS S.A. | 0114 | 2046000 | 202609 |
| 04383 | 180 SEGUROS S.A. | 0118 | 2046000 | 202609 |
| 04383 | 180 SEGUROS S.A. | 0141 | 2046000 | 202609 |
| 04383 | 180 SEGUROS S.A. | 0171 | 2046000 | 202609 |

## DRE (Quadro 23) por tipo de companhia

| Competência | Tipo | Companhias | Resultado técnico (R$ bi) | Lucro (R$ bi) |
|---|---|---|---|---|
| 2025-12 | INSURER_EAPC_CAP | 182 | 65,848 | 43,843 |
| 2025-12 | REINSURER | 15 | 2,210 | 1,416 |
| 2024-12 | INSURER_EAPC_CAP | 175 | 62,416 | 38,615 |
| 2024-12 | REINSURER | 14 | 1,345 | 1,116 |
| 2023-12 | INSURER_EAPC_CAP | 165 | 59,670 | 40,099 |
| 2023-12 | REINSURER | 13 | 1,153 | 0,697 |
| 2022-12 | INSURER_EAPC_CAP | 157 | 44,900 | 25,040 |
| 2022-12 | REINSURER | 13 | -1,339 | -0,713 |
