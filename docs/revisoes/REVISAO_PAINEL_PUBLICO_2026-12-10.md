# Revisão crítica do painel público, consolidada (10/12/2026)

Site revisado: https://gcsaviolli.github.io/Insurance-Analytics/ (gerado em 06/12, 26 competências). Telas de 1440 px nos 4 segmentos e em todas as abas, em PT e EN, tema escuro e claro, mais testes de links, filtros, exportação e consistência dos arquivos de dados. Celular e carrossel foram revistos na conversa do carrossel (pontos 1 a 12 vêm de lá). Nada foi alterado no site.

## O que conferi e está certo
- **Números internos fecham ao centavo.** Em set/2026 e dez/2025, nas 3 janelas, o prêmio do KPI = soma dos macro-ramos = soma dos ramos = soma dos grupos = soma das companhias.
- **Janelas coerentes.** Mês de set/2026 = acumulado de set − acumulado de ago (R$ 19,64 bi). 12 meses = acumulado set/26 + dez/25 − set/25 (R$ 233,07 bi). Top 5 e HHI recalculados batem.
- **SUSEP:** Danos + Pessoas de set/2026 a 0,08% do Painel de Inteligência (diferença de cosseguro já aceita). O placar de 06/12 tinha 556/556 itens; não refiz o placar inteiro.
- Nenhum erro de JavaScript e nenhum arquivo faltando. O link `#report/2026-09` abre o Summary em Set/2026. O CSV sai no formato brasileiro. Nenhum texto escuro sobre fundo escuro, e o tema claro também está legível. Carga inicial de ~2 MB.

## Achados por severidade

### Alta
1. **Vida individual distorce os índices** (ramo 1391: prêmio vira provisão; combinado de 141% no ramo e acima de 200% num grupo do ranking). *[carrossel]*
2. **Duas sinistralidades no Overview** (40,8% SES e 40,0% Quadro 23) e dois prêmios ganhos (193,97 e 201,46 bi). *[carrossel]*
3. **Três contagens de companhias** na mesma tela (151, 134 e 123). *[carrossel]*
4. **ROA subestimado**, porque o ativo das mistas inclui as reservas de VGBL. *[carrossel]*
5. **Sem prévia no LinkedIn.** O `index.html` não tem as tags `og:` e `twitter:` nem favicon. Quando o link vai no post, o LinkedIn monta o cartão sem imagem e sem um título bem definido. Para o objetivo do projeto, esse é o primeiro contato do leitor.
6. **Prêmio cedido diferente entre abas.** Em dez/2025, Seguros mostra "Cedido: R$ 29,21 bi" e Resseguro mostra "Prêmio cedido em resseguro: R$ 35,50 bi". Deve ser diferença de escopo (cessões de todas as cedentes no Resseguro e só Danos + Pessoas em Seguros), mas a tela não explica isso.
7. **Português no modo EN.** "Acquisition costs **brutos**: 28.1%" (KPI do Overview) e "134 insurers **na DRE**" (Summary). O resto do EN, inclusive os tooltips, está limpo.
8. **Nomes crus do cadastro da SUSEP.** Aparecem "BRASILPREV SEGUROS E PREVIDÊNCIA S/A(dados a partir de Junho/2002)", "(ANTIGA ...)", "(ATUAL DENOMINAÇÃO DE ...)", "XL RE LATIN AMERICA LTD. (CANCELADA)", o grupo "BANCO PACTUAL" para o BTG e sufixos misturados (S.A, S.A., S/A, S. A.). Proposta: manter o nome completo e tirar só as notas históricas, padronizando o sufixo.

### Média
9. **O mesmo grupo com nomes diferentes** (BRASIL/BBMAPFRE, ALLIANZ/ALLIANZ SE). *[carrossel]*
10. **Cores fora do roxo** (dourado e verde nos gráficos; em Mercado Geral também amarelo). *[carrossel]*
11. **O painel abre em Dez/2025**, embora o selo diga "Dados SUSEP até 09/2026". *[carrossel]*
12. **Mercado Geral x Seguros** (223,29 x 223,55 bi) sem explicação. *[carrossel]*
13. **Regiões x Mercado Geral:** o total por UF é R$ 413,58 bi e o Mercado Geral é R$ 415,08 bi, sem nota (prêmio direto por UF x receitas).
14. **Destaque automático aponta companhia.** A célula de 215,3% ganha borda de alerta numa linha com nome de grupo. Na prática, isso marca um outlier, o que contraria a regra conservadora.
15. **Previdência confusa no topo.** "PMBAC de VGBL e PGBL" e "Provisões técnicas" mostram o mesmo R$ 1,69 tri lado a lado. A linha "PMBC R$ 2,18 bi · outras R$ 1,96 bi" não deixa claro que é parte do total. Na ponte, o P3 "Rendimento, tradicional e outros" (R$ 206 bi) é a diferença que fecha o saldo e fica maior que todos os fluxos.
16. **Navegação:** clicar numa linha do ranking apaga o endereço, e o botão Voltar do navegador sai do site em vez de voltar à tabela. No meu teste, trocar para "Mês" no Summary não mudou o endereço (`#report/2026-09`). Falta conferir se o "Copiar link" guarda a janela.
17. **Jargão e mistura de idiomas para o leitor do LinkedIn.** Aparecem "n.s." sem legenda, PMBAC, PLA/CMR, HHI e "YTD 9m" no seletor em português. Em PT as abas se chamam "LoB Analytics" e "Entity Analytics", e em EN "Lines of business" e "Companies", ou seja, os nomes não se correspondem.

### Baixa
18. Summary em 1440 px: a tabela do ranking corta as últimas colunas e a cascata fica com rótulos sobrepostos. *[carrossel]*
19. O campo "Ramo SUSEP" corta o texto ("só na versão co..."). *[carrossel]*
20. Celular: a aba Summary fica escondida e o sinal de menos quebra a linha. *[carrossel]*
21. O botão "Lucro líquido" do Top 15 cai para a segunda linha. *[carrossel]*
22. "Set/2026 (mês) · ... · **1 meses**" no Summary (`report.js:226`).
23. 04 Cascos (R$ 0,00) e 08 Crédito (-R$ 118 mil) seguem na tabela de macro-ramos com N/D.
24. Nomes de ramo abreviados pela SUSEP ("Seg.Habit.Apól. Merc.", "Outras Cobert.", "R. C. Facult.") ficam em português também no EN.
25. O CSV se chama `ranking_susep_2026_gross_curated.csv`: está em inglês e não diz o mês.
26. A legenda do mapa por UF mostra só "Maior/Menor", sem valores.
27. Na ponte da previdência, um rótulo sai como "1" em vez de "1,0".

## Correções propostas (em lotes)
- **Lote A, rápido e sem decisão** (5, 7, 8, 9, 22, 23, 25, 27): tags de prévia e favicon, traduções, limpeza e unificação dos nomes, "1 mês", macro-ramos vazios fora, nome do CSV e rótulo.
- **Lote B, notas curtas nos tooltips** (1, 2, 3, 4, 6, 12, 13, 15): uma linha cada explicando a fonte (SES x Quadro 23, escopo do cedido, UF x receitas). Sem texto longo.
- **Lote C, visual e navegação** (10, 11, 14, 16, 17, 18 a 21, 26): paleta roxa nos gráficos, abrir na competência mais nova, tirar a borda de alerta das células, endereço que guarda companhia e janela, nomes das abas iguais em PT e EN e legenda para "n.s.".
