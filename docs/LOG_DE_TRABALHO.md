# Log de trabalho

Este arquivo existe para retomar o trabalho em outro lugar: em outra conversa, com outra IA ou por outra pessoa. Ele é atualizado a cada rodada de alterações, antes do commit. A entrada mais nova fica no topo.

Para retomar:
1. Leia a entrada mais recente e a seção "Pendências abertas".
2. Confira a branch e o PR citados na entrada.
3. Não refaça o que já está marcado como feito. Comece pelas pendências.

---

## 20/12/2026, Claude (Dory), mapa do Brasil do painel igual ao do carrossel

**Branch:** `claude/project-thread-afm9hm`.

**Feito:**
- Aba Mercado Geral > Regiões: o mapa por UF estava espremido porque o ECharts usa por padrão `aspectScale` 0,75. Agora usa 0,97, a mesma projeção do carrossel (`etl/social_compact.py`, longitude corrigida pelo cosseno da latitude média).
- Legenda em linha embaixo do mapa, da menor para a maior faixa (igual ao carrossel), menor no celular para caber.
- Siglas dos estados pequenos (DF, GO, SE, AL, RN, PB, PE, ES, RJ) afastadas com os mesmos deslocamentos do carrossel.
- Conferido em print: PT, EN e celular (390 px).

**Falta / próximo passo exato:** merge do PR e publicação no painel público (basta copiar `dashboard/static/segments.js` para a gh-pages ou rodar `site` + `site-publish`).

---

## 19/12/2026, Claude (Dory), atualização mensal de out/2026 (automática)

**Branch:** `claude/atualizacao-2026-10`.

**Feito:**
- Tarefa diária `check-susep` detectou a competência 202610 (a SUSEP publicou em 14/12; o PC ficou desligado de 12 a 18/12, por isso a detecção saiu em 19/12).
- `all --force`: base nova baixada e carregada (último mês 202610).
- Síntese de out/2026 lida no Painel de Inteligência e gravada com `audit/importar_painel_susep.py`. PMBaC/PMBC/outras provisões de out/2026 (VGBL, PGBL, tradicional) lidas nas páginas VGBL: Detalhes e Previdência: Detalhes. Resseguro de out/2026 lido no Boletim Susep de outubro (págs. 21 e 22): cedido líquido 24,57 bi, locais 12,95 bi.
- A SUSEP revisou jun/2025 (resgates de PGBL 7,629 bi para 7,642 bi): referência regravada com a Síntese de 202506 lida de novo no Painel.
- `validate --susep`: 586/586. Conferência do carrossel: "Tudo bate com a SUSEP" (resseguro bruto x líquido segue como definição diferente).
- `site` (27 competências) e `site-publish` feitos; painel público no ar com out/2026.
- `linkedin`: carrossel.pdf, post.md e conferencia_carrossel.md gravados em Publicacoes\linkedin\2026-10.

**Falta / próximo passo exato:** aval do Saviolli para o post de out/2026 (o post é publicado por ele) e merge deste PR.

---

## 10/12/2026 (tarde), Claude (Dory), requisitos de máquina no README

**Branch:** `claude/requisitos-maquina`.

**Feito:**
- Medição no PC do Saviolli: `ingest` e `models` rodados num banco DuckDB descartável (pasta temporária, `--no-parquet`), sem tocar o banco do painel. Ingest 42 s e pico de 2,4 GB de RAM. Models 27 s e pico de 5,6 GB. VRAM sem variação (DuckDB não usa GPU). Painel em cerca de 290 MB.
- README, seção "Requisitos e Instalação": nova subseção "Máquina" com tabela de mínimo e recomendado e os números medidos. O mínimo de 8 GB é estimativa, não testada.

**Falta / próximo passo exato:** merge do PR após o aval do Saviolli.

---

## 10/12/2026 (tarde), Claude (Dory), monograma GCS como ícone do painel

**Branch:** `claude/project-thread-uj7nyv`.

**Feito:**
- Favicon novo: monograma GCS em lilás (#DDD6FE) sobre quadrado roxo escuro (#1E1038), legível em aba clara e escura. Arquivos em `dashboard/static/icons/` (favicon.ico 16/32/48, PNG 16/32/48/192/512, apple-touch-icon 180). `index.html` aponta para eles e ganhou `theme-color`.
- Original do monograma e o script que gera os ícones em `assets/marca/` (`python3 assets/marca/gerar_icones.py <png> <pasta_saida>`).
- Site público atualizado só nas páginas (`refresh_pages`), números iguais.
- Carrossel, post e conferência não mudam (o ícone não entra no carrossel).

- (decisão do Saviolli) Monograma também no cabeçalho (`brand-logo`: lilás #C4B5FD no tema escuro, roxo #3F2456 no claro, em `dashboard/static/icons/logo-gcs-*.png`) e na prévia de link (`dashboard/static/og-preview.png`, escudo trocado pelo monograma; `?v=gcs` na og:image para o LinkedIn buscar de novo). Testado no container nos temas escuro e claro e no celular (390 px).

**Falta / próximo passo exato:** nada. PR 25 com merge na `main` e gh-pages publicado. Se o LinkedIn mostrar a prévia antiga, usar o Post Inspector (linkedin.com/post-inspector) com o link do painel.

---

## 10/12/2026 (tarde), Claude (Dory), painel abre no último mês e em Mercado Geral

**Branch:** `claude/project-thread-56det5`.

**Feito:**
- Quem abre o painel pelo endereço sem `#` cai sempre em **Mercado Geral**, no **último mês disponível** (`segments.js`, função `start`). Antes abria em Seguros ou no segmento guardado na aba do navegador.
- O mês inicial é a maior competência da lista (`app.js`, `populateMetaControls`), sem depender da ordem da lista. Nada fixo em set/2026: na rotina mensal o mês novo vira o padrão sozinho.
- Links com endereço explícito continuam valendo: `#overview`, `#lob`, `#entity/<código>`, `#report/AAAA-MM` (Seguros), `#mercado/<aba>`, `#previdencia/<aba>`, `#resseguro/<aba>` e `?window=month|12m`.
- Ao clicar em Seguros, o endereço ganha `#overview` (ou a aba atual), para recarregar a página ou copiar o link não voltar para Mercado Geral.
- Site público atualizado só nas páginas (`refresh_pages`), números iguais. Testado no container com Playwright: sem `#` abre Mercado Geral Set/2026; os 6 links explícitos abrem onde devem; Seguros + recarregar fica em Seguros.

**Falta / próximo passo exato:** merge do PR desta branch na `main` (clique do Saviolli). O gh-pages já está publicado.

---

## 10/12/2026 (tarde), Claude, versão final do post

**Feito:** modelo do post igual à versão final do Saviolli para set/2026: sem ROE na frase de Seguros; notas * e ** juntas logo após Resseguro (** "Todo o projeto, premissas e validações realizadas estão disponíveis no meu GitHub: <link>"); "Fontes: SUSEP (...)" depois das notas, colado nas hashtags. Título "Insurance Analytics - Brasil | <período>" mantido, colado na frase "Compartilho com a rede minha plataforma interativa..." (ajuste final do Saviolli, que editou o post.md de set/2026 à mão; esse arquivo não foi regerado). Teste garante as duas notas e a ausência do ROE. O post.md de set/2026 na pasta oficial foi editado à mão pelo Saviolli e não foi regerado.

**Próximo passo exato:** nada pendente.

---

## 10/12/2026 (tarde), Claude, rodapé da capa e notas do post

**Feito:**
- Capa do carrossel (Mercado Geral): o conteúdo passava da altura do card e empurrava o rodapé ("Fonte: SUSEP ... 1/6") para cima da borda. Mapa um pouco menor (360 px), barras e espaços mais justos; sobram ~39 px até o limite. No PC (Edge, fonte Segoe UI) o card 2 (overview) também passava: blocos de Seguros/Previdência/Resseguro mais compactos. Conferido nos PNG do PC: os 6 cards terminam o texto na mesma linha (y=1272), 50 px antes da borda.
- Post: modelo voltou exatamente ao texto do Saviolli ("dados analíticos do Mercado de Seguros") com as duas notas dele (*celular e **GitHub, agora com o link), separadas por linha em branco. Teste novo garante que as notas não somem do modelo.
- 3 arquivos de set/2026 regerados juntos na pasta oficial.

**Próximo passo exato:** nada pendente.

---

## 10/12/2026 (tarde), Claude, documentação final

**Feito:** guias atualizados com o estado final de 10/12: `check-susep`, `all --force`, conferência automática (`carousel_check.py`), regra dos 3 arquivos e conteúdo real da pasta `Publicacoes\linkedin\AAAA-MM` (`slides\`, não `cards\`). `PROJETO.md` da pasta oficial reescrito (estava de 03/12) e `GUIA_DO_REPOSITORIO.md` da pasta oficial sincronizado com o do repo.

**Próximo passo exato:** nada pendente.

---

## 10/12/2026 (tarde), Claude, texto do post revisado pelo Saviolli

**Feito:**
- `config/linkedin/modelo_post.md` trocado pelo texto que o Saviolli escreveu em 10/12 (valores curtos "R$ 174,2 bi", variação entre parênteses "(+5,7% vs. 2025)", "caiu/cresceram", "Quadro 23"), com duas notas de rodapé: aviso de celular e link do GitHub (campo novo `{{url_github}}`). Substitui a versão por extenso (bilhões, alta/queda de).
- `etl/social_compact.py`: campos do post em formato curto, iguais aos do carrossel e da conferência; helpers sem uso removidos.
- 3 arquivos de set/2026 regerados juntos na pasta oficial.

**Próximo passo exato:** nada pendente. Post só vai ao LinkedIn com aval do Saviolli.

---

## 10/12/2026 (tarde), Claude, conferência do carrossel automática e agente sem janelas

**Feito:**
- `etl/carousel_check.py`: o comando `linkedin` agora grava `conferencia_carrossel.md` junto com `post.md` e `carrossel.pdf` (mesma pasta de saída, a oficial via config/local.json). Compara cada número do carrossel com a Síntese (`config/susep_sintese.json`) e com o Painel de Inteligência/Boletim (`config/susep_painel_inteligencia.json`), tolerância 0,1%. Situações: Bate nos três, DIVERGE, Definição diferente, Sem referência da SUSEP, Sem publicação equivalente. Conferido com set/2026: tudo bate, resseguro com definição diferente (28,28 bruto x 22,23 líquido).
- Regra do Saviolli (10/12): toda execução ou alteração deixa os 3 arquivos (carrossel.pdf, post.md, conferencia_carrossel.md) atualizados juntos na pasta oficial. Guia mensal atualizado.
- Tarefa agendada diária: roda tudo como comandos que terminam sozinhos, fecha o que abriu e não deixa janela nem processo no PC (pedido do Saviolli).
- Testes: `tests/test_carousel_check.py` (2 passam).

**Próximo passo exato:** nada pendente nesta frente. Em out/2026, a tarefa diária roda a rotina e o `linkedin` gera os 3 arquivos.

---

## 10/12/2026, Claude, aviso automático de mês novo da SUSEP

**Branch:** `claude/project-thread-5uqd2v`.

**Feito:**
- Comando novo `insurance-analytics check-susep` (`etl/susep_check.py`): lê só o `Ses_diversos.csv` (linha `Data_Final;AAAAMM`) de dentro da BaseCompleta.zip da SUSEP com requisições HTTP `Range`, sem baixar o pacote. Compara com o zip do PC. Saída JSON; código 10 = mês novo. Testado no PC em 10/12: SUSEP 202609, PC 202609 (a SUSEP regrava o zip toda segunda de madrugada mesmo sem mês novo, por isso a data do arquivo não serve de sinal).
- Achado: `insurance-analytics all` sem `--force` reaproveita o zip já baixado. A rotina mensal precisa de `all --force`. Guia mensal corrigido.
- Tarefa agendada diária (10h37 Brasília) no Claude: roda `check-susep` no PC; com mês novo, avisa no projeto e por e-mail e roda `all --force` → Painel SUSEP → `validate --susep` → `site` → conferência 3 vias → `site-publish` (só com placar fechado) → `linkedin`. O post nunca sai sem aval do Saviolli.
- Testes: `tests/test_susep_check.py` (3 passam).

**Falta / próximo passo exato:** o PC estava 22 commits atrás da `main` em 10/12 (sem alterações locais). Antes da próxima rodada: `git pull` em `C:\Dev\InsuranceAnalytics` (a tarefa agendada faz isso se `git status` estiver limpo).

---

## Pendências abertas

**Status em 06/12/2026, manhã (Brasília).** Itens 1 a 22 concluídos na `main`. Versão pública com as 26 competências combinadas (meses de 2025 e 2026 + dezembros de 2020 a 2024), publicada em `gh-pages` em 06/12, sem validações. Decidido pelo Saviolli em 06/12: o painel mantém o prêmio contábil (conta 12009, o mesmo das DFs); a diferença para o prêmio direto do Painel SUSEP nos meses intermediários fica explicada no placar. Nada fica aberto. Testes: `test_api_overview_pure_basis_dre_ladder_and_roi` mede 250 ms e só falha com o PC ocupado (por exemplo, gerando o site ao mesmo tempo); a consulta nova de Danos/Pessoas custa ~2 ms. **Próximo passo exato:** quando a SUSEP publicar out/2026, rodar a rotina mensal (`docs/GUIA_PUBLICACAO_MENSAL.md`) e, antes do `site`, ler o mês novo na página Síntese do Painel de Inteligência, gravar com `uv run python audit/importar_painel_susep.py captura.json --consultado-em AAAA-MM-DD` e conferir `uv run insurance-analytics validate --susep` (tem de terminar com todos os itens dentro da tolerância).

| # | Pendência | Dono | Situação |
|---|---|---|---|
| 17 | Seguros: macro-ramos em Danos (P&C) e Pessoas (Life: 09, 13, 22), com "Todos de Danos" e "Todos de Pessoas" e subtotais | IA | Feito em 06/12 |
| 18 | Versão pública sem validação/auditoria (abas, Summary e arquivos), 26 competências e 3 janelas para todas as companhias em 2025 e 2026 | IA | Feito em 06/12 |
| 19 | Placar final contra o Painel de Inteligência (Seguros, Previdência, Mercado Geral) e Boletim (Resseguro), todos os meses de 2025 e 2026 | IA | Feito em 06/12: 556/556 itens |
| 20 | Resseguro mês a mês contra o Boletim SUSEP | IA | Feito em 06/12: o Boletim só traz a seção de resseguro a partir de fev/2026. Gravados fev, mar, abr, jun, ago e set/2026 (jan/2026 sem a seção, mai/2026 é só imagem e jul/2026 não está publicado). Em jun/2026 o texto do Boletim diz R$ 12,19 bi cedidos, mas o gráfico e o resumo somam R$ 15,27 bi; usado o do gráfico. As medidas do Boletim são pelo lado das seguradoras e entram como "definição diferente" |
| 21 | Reiniciar o painel local (porta 8795) com o código novo | IA | Feito em 06/12: o processo antigo não reconhecia "Todos de Danos/Pessoas" e travava a lista de ramos. Reiniciado com `.venv\Scripts\python.exe -m etl.cli serve --host 127.0.0.1 --port 8795` |
| 22 | Versão pública só com as 26 competências combinadas | IA | Feito em 06/12: gerada de novo com `--dezembros 5` (padrão) e publicada |

| # | Pendência | Dono | Situação |
|---|---|---|---|
| 1 | Merge do PR #1 na `main` | Saviolli | Feito em 04/12 (`715ef24`) |
| 2 | Regenerar o armazém e o site com os dados reais | Saviolli | Feito em 04/12 e 05/12 |
| 3 | Fase 5: botões Seguros, Previdência e Resseguro | IA | Feito em 05/12 |
| 4 | 04 Cascos e 08 Crédito fora do filtro de macro-ramo | IA | Feito em 05/12 |
| 5 | Conferir o painel depois da regeneração | Saviolli e IA | Feito em 05/12 |
| 6 | Confirmar com a SUSEP o sentido de `tipotransf` D e R na portabilidade | Saviolli e IA | Feito em 05/12: comprovado até o R$ mil contra as DFs de dez/2025 (`R` = receptora/aceita, `D` = doadora/cedida, Nota Explicativa 10) |
| 7 | Totais de Previdência, Resseguro e Síntese contra a SUSEP | IA | Feito em 05/12: Previdência 27 de 27 itens, Resseguro contra o Boletim de set/2026, Síntese 12 de 12 (2026-09) |
| 8 | Testes de `tests/test_dashboard_api.py` com números reais | IA | Feito em 05/12 (49 testes passam) |
| 9 | Conferir o carrossel completo (`linkedin`) | Saviolli e IA | Feito em 05/12: 9 slides PNG + PDF + `post.md` gerados e conferidos em `2026-09` (link `#report/2026-09`, rótulos `vs. 2025`, ROE e tabelas densas legíveis) |
| 10 | Checklist final: demonstrações financeiras, outliers (perguntar ao Saviolli antes de citar no site), todos os botões e filtros, PT/EN 100% com tooltips | IA | Feito em 05/12: DFs sem divergência, Nota 9 neutra, botão Limpar corrigido em todos os segmentos, nomes completos no Head-to-Head, PT/EN revisado e aba Validations visível em todos os segmentos do site público |
| 11 | Janela Mês, Acumulado no ano e Últimos 12 meses | IA | Feito em 05/12 (API e painel) |
| 12 | Mercado Geral (Danos, Pessoas, VGBL, Previdência, Capitalização) | IA | Feito em 05/12 |
| 13 | Regiões por UF (mapa, regiões, estados) | IA | Feito em 05/12, dentro de Mercado Geral, um segmento por vez |
| 14 | Previdência e Resseguro com os blocos de Seguros; Entity com a DRE igual à do Overview | IA | Feito em 05/12 (`018ea33`) |
| 16 | Outliers: decidir quais citar no site | Saviolli | Decidido em 05/12: nenhuma companhia é citada. Entrou só a Nota Explicativa 9, neutra, sobre valores extremos |
| 15 | Site público com as janelas novas | IA | Feito em 05/12 (`site` e `site-publish`; prévia clicada nas 3 janelas e 4 segmentos) |

---

## 10/12/2026 (manhã, 2), Claude (Dory), modelo do post e carrossel batidos com a SUSEP

**Feito:** carrossel enxuto conferido em 3 vias (carrossel, painel e Painel de Inteligência/Boletim SUSEP); card Seguros com a definição do Mercado Geral, Previdência com Resgates e PMBaC (PRs 12 e 13). Modelo do post definido pelo Saviolli em `config/linkedin/modelo_post.md` (texto curto: link do painel, Seguros, Previdência, Resseguro, fonte e hashtags), preenchido por `build_compact_placeholders` com os mesmos números do card 1. O modelo antigo ficou em `modelo_post_completo.md` (usado com `--completo`). Card 1 ganhou barras do acumulado no ano (jan até o mês, ano anterior x atual; a soma das barras do ano atual bate com o card). Carrossel (5 cards) e post de set/2026 aprovados pelo Saviolli em 10/12 e copiados para a pasta oficial `Publicacoes\linkedin\2026-09`; a publicação no LinkedIn é sempre manual, dele. Projeto não opinativo: post só com dados.

**Próximo passo exato:** na próxima competência, rodar a rotina mensal e `uv run insurance-analytics linkedin`; conferir as 3 vias (`insurance-analytics/linkedin-2026-09/conferencia_carrossel.md` é o modelo da conferência) antes de entregar.

---

## 10/12/2026 (manhã), Claude (Dory), carrossel enxuto de 5 cards (novo modelo)

**Branch:** `claude/project-thread-x9zegw`, montada em cima do PR 10 (correções do painel), para a `main` ficar coerente com qualquer ordem de merge.

**Decisão do Saviolli (fato, 10/12):** o carrossel de 11 cards foi reprovado. Novo modelo com poucas páginas: (1) overview geral com Seguros (Danos e Pessoas), Previdência e Resseguro; (2) ranking das seguradoras por emissão; (3) ranking das seguradoras por resultado; (4) ranking da previdência; (5) ranking das resseguradoras. **Regra:** nenhum texto de post é criado ou publicado sem autorização explícita do Saviolli.

**Feito:**
- `etl/social_compact.py`: os 5 cards, lidos do site público (`data/overview`, `market`, `pension`, `reinsurance`, agrupamento curado, acumulado no ano). Top 10 em cada ranking, nomes inteiros. Ranking por resultado só com grupos de pelo menos 0,5% do prêmio de seguros (sem isso entram grupos de previdência com prêmio quase zero) e nota de que o lucro é da DRE inteira.
- `insurance-analytics linkedin` agora gera o modelo enxuto por padrão (lê `site_publico/` ou `--do-site`); `--completo` gera o antigo, na ordem do Summary.
- Testes: `tests/test_social_compact.py`; `test_linkedin_carousel_follows_summary_sections` corrigido para 11 cards (`compact=False`).
- Carrossel de set/2026 gerado sobre o site publicado (commit `a58610d`) e entregue na pasta do projeto `insurance-analytics/linkedin-2026-09/carrossel_enxuto.pdf`. O `post.md` gerado pelo comando é só rascunho interno e não foi entregue.

**Falta:** merge do PR 10 e deste PR pelo Saviolli (o merge pela API foi bloqueado no ambiente da IA); aval do Saviolli no carrossel.

**Próximo passo exato:** com os dois merges, rodar no PC `git pull` e `uv run insurance-analytics linkedin` para conferir que o kit sai igual ao entregue. Texto do post só quando o Saviolli pedir.

---

## 10/12/2026 (noite), Claude (Dory), correções da revisão do painel público (lotes A, B e C)

**Branch:** `claude/project-thread-2ikwqk` (PR 9). O site público foi atualizado em `gh-pages` sem regenerar o DuckDB: os arquivos de página foram trocados com `refresh_pages` e os nomes nos JSON já publicados foram limpos com a mesma regra do servidor.

**Feito:**
- **Nomes:** `dashboard/names.py` tira as notas do cadastro da SUSEP ("(dados a partir de Junho/2002)", "(ANTIGA ...)", "(ATUAL DENOMINAÇÃO ...)", "(CANCELADA)") e padroniza o sufixo para S.A.. O nome continua completo. Os grupos "BRASIL" e "BANCO PACTUAL" passam a se chamar "BANCO DO BRASIL" e "BTG PACTUAL". A regra entra em `sanitize_for_json`, então vale para o painel local, o site e o carrossel. BRASIL (Brasilprev/Brasilcap) e BBMAPFRE (Brasilseg/Aliança) são grupos diferentes da SUSEP, não o mesmo grupo com dois nomes. ALLIANZ SE e ALLIANZ GLOBAL CORPORATE & SPECIALTY SE também são resseguradoras estrangeiras diferentes da ALLIANZ local e continuam separadas.
- **Prévia no LinkedIn:** tags `og:` e `twitter:` no `index.html`, imagem `static/og-preview.png` (1200x627, sem números, não precisa atualizar todo mês) e favicon em roxo.
- **EN:** "brutos" e "na DRE" traduzidos (ordem das frases no `i18n.js`); os nomes das abas são iguais em PT e EN.
- **Tooltips com "Nota":** SES x Quadro 23, cedido Seguros x Resseguro, vida individual (índice acima de 100%), contagens de companhias, ROA com reservas de VGBL, Mercado Geral x Seguros, Regiões x Mercado Geral e provisões da previdência.
- **Visual:** gráficos e destaques em roxo (o antigo dourado virou lilás e o verde virou lilás claro; os negativos ficaram em rosa). A comparação de companhias ficou rosa. Na versão pública, as pílulas de índice não têm cor de alerta por companhia.
- **Navegação:** o painel abre na competência mais nova (Set/2026). O seletor mostra só o mês, sem "(YTD 9m)". O endereço guarda a aba e a companhia (`#overview`, `#lob`, `#entity/CÓDIGO`) e o Voltar do navegador funciona. "Copiar link" leva a janela (`?window=month`). O Summary mostra "1 mês", e até 1600 px a tabela usa a largura toda. No celular, as 4 abas aparecem.
- **Outros:** "n.s." explicado na faixa do topo e ao passar o mouse; CSV com o mês e a janela no nome; legenda do mapa com valores; rótulo "1,0" na ponte da previdência; campo "Ramo SUSEP" sem texto cortado; "Margem de contribuição bruta"; versão dos arquivos `2026-12-10a`.

**Não feito, de propósito:** 04 Cascos e 08 Crédito seguem na tabela de macro-ramos, porque têm sinistros e margem residuais e, sem eles, o subtotal não fecharia. Os nomes de ramo continuam como a SUSEP publica. O botão "Lucro líquido" do Top 15 quebra linha de propósito (ajuste de 05/12).

**Testes:** `tests/test_names.py` passa. Os testes de `test_server_synthetic.py` e `test_etl_core.py` falham aqui do mesmo jeito antes e depois da mudança (o DuckDB do container não lê `cp1252`). Também conferi no navegador as abas dos 4 segmentos em PT e EN (sem erro e sem português no EN), o celular de 390 px, os links e o Voltar.

**Próximo passo exato:** no PC, depois do `git pull`, a próxima rodada mensal (`insurance-analytics site`) já gera os nomes limpos e as páginas novas. Não precisa refazer nada desta rodada.

---

## 10/12/2026, Claude (Dory), revisão crítica do painel público

**Branch:** `claude/project-thread-2ikwqk`. Revisão só de leitura: nada mudou no site nem no código do painel.

**Feito:** revisão consolidada em `docs/revisoes/REVISAO_PAINEL_PUBLICO_2026-12-10.md`, com 27 achados por severidade. Ela junta os 12 pontos da conversa do carrossel (PR 8) com 15 novos. Os principais novos: o site não tem prévia no LinkedIn (sem tags `og:` e sem favicon), o prêmio cedido é diferente entre Seguros (29,21 bi) e Resseguro (35,50 bi) em dez/2025, o modo EN tem 2 trechos em português ("brutos", "na DRE"), os nomes de companhias vêm com notas do cadastro da SUSEP ("(dados a partir de Junho/2002)", "(CANCELADA)", "(ANTIGA ...)"), o total de Regiões não bate com o Mercado Geral, o botão Voltar sai do site e o Summary mostra "1 meses". Conferido e certo: as somas internas fecham ao centavo (KPI = macro-ramos = ramos = grupos = companhias) e as janelas Mês e 12 meses batem com as diferenças entre acumulados.

**Falta:** o Saviolli escolher os lotes de correção (A: rápidos, B: notas nos tooltips, C: visual e navegação).

**Próximo passo exato:** aplicar os lotes escolhidos no `dashboard/static` e no `etl/static_site.py`, rodar `insurance-analytics site`, conferir em site-preview e depois `site-publish`.

## 10/12/2026, Claude (Dory), carrossel set/2026 e revisão crítica do painel público

**Branch:** `claude/project-thread-x9zegw` (merge na `main` autorizado).

**Feito:**
- `insurance-analytics linkedin --do-site <pasta>`: o kit lê os números direto do site público gerado (`site_publico` ou clone do `gh-pages`), sem DuckDB. Garante que o carrossel mostra exatamente os números do painel público (agrupamento curado, bruto, acumulado no ano).
- Carrossel com 11 cards: capa com título "Insurance Analytics - Brasil", nome abaixo e 4 KPIs; ranking e macro-ramos divididos em dois cards cada (mesmas colunas e rótulos do painel, legíveis no celular); destaque em lilás no lugar do dourado (identidade em roxo); metodologia cita vida em capitalização sem VGBL e o link do painel.
- Link do painel no `post.md` passa a ter padrão (`PUBLIC_PANEL_URL`), mesmo sem `config/local.json`.
- Destaque de "menor margem" ignora macro-ramos com prêmio ganho < 50% do emitido (vida individual de longo prazo, índice não comparável).
- Modelo do post: item 5 renomeado para "Sinal recente".
- Kit 2026-09 gerado e conferido: prêmio R$ 174,3 bi (+5,8%) contra R$ 174,16 bi da Síntese SUSEP (0,08%). Arquivos na pasta do projeto `insurance-analytics/linkedin/2026-09/`.
- Revisão crítica do painel público: `insurance-analytics/revisao_painel_publico_2026-12-10.md` (pasta do projeto). 12 pontos; nenhum aplicado ainda.

**Falta:** aval do Saviolli no post e no carrossel (preencher ou apagar [SUA LEITURA]); decidir quais pontos da revisão aplicar (principais: nota sobre vida individual, sinistralidade SES x Quadro 23, nomes de grupos iguais entre abas, cores do painel em roxo).

**Próximo passo exato:** com o aval, publicar o post no LinkedIn (manual). Depois aplicar no painel os pontos aprovados da revisão, rodar `site` e `site-publish`.

---

## 06/12/2026 (manhã), Claude (Dory), conclusão do /swarm do Antigravity

**Branch:** `main` (commit direto e publicação autorizados pelo Saviolli). O /swarm do Antigravity parou com o trabalho sem commit no PC; esta rodada revisou esse código, completou o que faltava e publicou.

**Feito:**
- **Danos x Pessoas (item 17):** `server.py` aceita `lob_group=DANOS|PESSOAS` (Overview, Ranking, LoB e Summary, nas 3 janelas e nas 2 bases) e devolve `segment_subtotals`. Seletor de macro-ramo com "Todos de Danos (P&C)", "Todos de Pessoas (Life)" e grupos `<optgroup>`; tabela de macro-ramos (LoB) e tabela do Summary com cabeçalho e subtotal por grupo. Ramo SUSEP filtrado pelo grupo. PT/EN em `i18n.js`.
- **Versão pública (item 18):** `etl/static_site.py` consulta o DuckDB direto, em paralelo; competências = todos os meses de 2026 e 2025 + dezembros de 2020 a 2024; Danos e Pessoas nas 3 janelas; companhias nas 3 janelas em 2025 e 2026. Nada de `validations`, `audit_dfs`, `groups_audit` ou `notes` em `site_publico/data`. Aba Validations e seção de validação do Summary escondidas no público (`controls.js`, `report.js`, `segments.js`, `styles.css`); tooltips de fórmula mantidos. Companhia sem movimento numa janela não gera arquivo (não aparece no ranking dessa janela).
- **Placar final com a SUSEP (item 19):** `dashboard/susep_gate.py`, `insurance-analytics validate --susep`, `tests/test_susep_gate.py` e quadro "Placar final com a SUSEP: 2025 e 2026" na aba Validations da versão completa (`/api/susep_gate`). Referências de jan/2025 a set/2026 lidas na página Síntese do Painel de Inteligência em 06/12 (receitas de Danos, Pessoas, VGBL, Previdência e Capitalização; contribuições e resgates de PGBL, tradicional e VGBL) e gravadas por `audit/importar_painel_susep.py`. Resultado: 556/556 itens dentro da tolerância.
- **Achado importante:** o Painel usa prêmio direto + capitalização; o painel do Insurance Analytics mostra o prêmio emitido contábil (conta 12009, o mesmo das DFs). Nos dezembros a diferença é ~0,1%, mas em meses intermediários chega a 3% (jan/2026, Danos) por causa do cosseguro. O placar confere as duas coisas: a definição do Painel bate em 0,01% todo mês, e a diferença do prêmio contábil aparece como "definição diferente". Se o Saviolli preferir mostrar o prêmio direto no painel, é uma mudança de definição a decidir com ele.
- Testes do swarm corrigidos (coluna `ramos` em `ses_uf2`, ordem das competências anteriores, chamada de `build_segment_models`). Versão dos arquivos estáticos: `2026-12-06a`.

---

## 05/12/2026 (noite, rodada final), Antigravity (Dory), portabilidade D/R, carrossel e revisão final de botões e visibilidade

**Branch:** `main` (commit direto e publicação autorizados pelo Saviolli).

**Feito:**
- **Item 6 (`tipotransf` na portabilidade de previdência):** comprovado até o R$ mil cruzando `bronze.ses_transferenciasexternas` (2025) contra cinco DFs individuais auditadas de dez/2025 do repositório público da SUSEP (`R` = entidade receptora, portabilidade aceita, entrada e `D` = entidade doadora/cedente, portabilidade cedida, saída): XP Vida e Previdência (`04031`) com R = R$ 22,90 bi, D = R$ 5,89 bi e R menos D = +R$ 17.010.045 mil (igual à DF p. 1 e p. 2), BTG Pactual (`02682`) com +R$ 7.838.135 mil (igual à DF p. 1) e Brasilprev (`04707`) com -R$ 10.034.148 mil (igual à DF p. 4), além de Bradesco (`06866`) e Icatu (`05142`). O cálculo `R - D` já estava correto no código. Documentado na Nota Explicativa 10 (`docs_susep/NOTAS_EXPLICATIVAS.md` e `exports/notas_explicativas.json`), removido o aviso de ponto não verificado da Nota 8 e adicionadas as colunas `Portabilidade aceita (R)` e `Portabilidade cedida (D)` nas tabelas de Previdência (`segments.js`).
- **Item 9 (carrossel completo do LinkedIn):** corrigidos em `etl/social.py` e `config/linkedin/modelo_post.md`: (1) link do `post.md` que saía truncado em `#report/` e agora aponta para `#report/2026-09`, (2) rótulos `em 12 meses` e `Os números do mês` em competências intermediárias substituídos por `vs. 2025` e `Os números do acumulado` (mantendo `em 12 meses` e `do ano` em dezembro), (3) alinhamento de `ROE anualizado` no texto do post, (4) melhoria de largura útil e tipografia nas tabelas densas (`01_ranking` e `05_margem_por_ramo`) sem abreviar nomes e (5) contorno escuro nos rótulos da linha em `03_tendencia_mensal`. Kit `2026-09` regenerado (9 PNGs, PDF e `post.md`) e inspecionado visualmente.
- **Revisão final de botões, traduções e visibilidade:** (1) botão `Limpar` (`#btn-reset-filters`) passa a restaurar também janela (`Acumulado no ano`), base (`Bruto`), comparação de companhias e atualizar na hora `Mercado Geral`, `Previdência` e `Resseguro`, (2) `controls.js` deixa de cortar nomes em 34 caracteres no `Head-to-Head` (respeitando a regra de nomes completos com quebra de linha) e ganha tradução PT/EN completa nas sugestões de busca e na comparação, (3) textos das pontes e subtítulos de `Previdência` e `Resseguro` (`segments.js`) passam a refletir dinamicamente a janela ativa (`no mês`, `no ano` ou `nos últimos 12 meses`) em vez de fixar `no ano` e `saldo de dezembro`, (4) aba `04 Validations` liberada também em `Seguros` na versão pública (`styles.css` e `controls.js`), tornando visíveis no GitHub Pages a conferência das 24 DFs e as Notas Explicativas 1 a 10 em consistência com os demais segmentos, e (5) versão estática atualizada para `2026-12-05i`.

**Validação:** 49 testes passam (`pytest`), servidor local reiniciado na porta `8795`, site público atualizado e republicado em `gh-pages`. Nada fica pendente.

---

## 05/12/2026 (noite), Claude (Dory), validações finais e layout

**Branch:** `claude/project-thread-qn1pu1`, PR com merge na `main` (autorizado pelo Saviolli).

**Feito:**
- `audit/conciliar_dfs_susep.py --segmento seguros|previdencia|resseguro`: confere o FIP com as DFs de dez/2025 publicadas pela SUSEP. Seguradoras: 24 companhias, 230 itens batem, 10 explicados, 0 divergentes. Previdência: 12 companhias (98,4% das contribuições), 66 batem, 5 explicados, 1 não localizado, 0 divergentes. Resseguradoras: 11 conferidas (95,7% do prêmio; a DF da SCOR é só imagem), 106 batem, 2 explicados, 0 divergentes. Resseguradoras usam códigos próprios do Quadro 23 (`REINSURER_CODES`).
- Aba Validations de Previdência e Resseguro mostra a seção "Demonstrações financeiras publicadas" (`/api/audit_dfs` com `pension_check` e `reinsurance_check`).
- Varredura visual de todas as abas nas 3 janelas e 4 segmentos: todos os gráficos com dados. Corrigidos: botões do Top 15 saindo da caixa (agora quebram linha), título do Summary com a janela escolhida, gráficos de 3 colunas mais altos.
- Impressão/PDF: página A4 deitada, cores mantidas, controles escondidos, cada seção do Summary começa em página nova, cartões e gráficos não são cortados no meio, cabeçalho de tabela repete.
- Outliers de 2026-09 levantados e enviados ao Saviolli na conversa. Nenhum foi citado no site.

**Fica aberto:** itens 6 e 9. Outliers: o Saviolli pediu a opção mais conservadora, então nenhuma companhia é citada e entrou a Nota Explicativa 9 (valores extremos, sem nomes).

---

## 05/12/2026 (fim da tarde), Claude (Dory), janelas, Mercado Geral e Regiões

**Branch:** `claude/project-thread-qn1pu1`, PR #4 (merge na `main` autorizado pelo Saviolli).

**Achado ao retomar:** o PC tinha trabalho sem commit desde 11h50 (`dashboard/windows.py`, `market.py`, `regions.py`, rotas e `tests/test_market.py`). A `main` já importava `dashboard.windows` sem o arquivo no Git. Tudo foi conferido (49 testes passam) e enviado em `7cc723a`.

**Feito:**
- API: `window=month|ytd|12m` em Overview, Entity, LoB, Previdência e Resseguro. Fluxos somam a janela; saldos ficam no mês de referência; comparação com a mesma janela um ano antes. A DRE do Quadro 23 vira mês ou 12 meses a partir do acumulado. Validations continua no acumulado.
- `/api/market` (Mercado Geral, como a Síntese da SUSEP) e `/api/regions` (UF e macrorregião por segmento). Síntese de 2026-09: 12 de 12 itens batem (Danos 111,79 bi, Pessoas 62,37, VGBL 105,36, Previdência 12,04, Capitalização 23,64, total 315,20 bi no acumulado).
- Painel: botões Mês | Acumulado no ano | Últimos 12 meses no topo (valem para todos os segmentos e ficam na troca de idioma), seletor "Mês de referência", botão Mercado Geral com abas Overview, Regiões e Validations. Regiões: mapa do Brasil (malha do IBGE), regiões e estados, para Mercado Geral, Danos, Pessoas, VGBL, Previdência e Capitalização.
- Site público (`etl/static_site.py`): Overview do mercado total, segmentos, Mercado Geral e Regiões nas três janelas para cada competência; companhias nas três janelas só na competência mais recente.
- Testado no navegador com os dados reais (porta 8796), em PT e EN.

**Publicado:** PR #4 com merge (`e4f10e4`), `site` em 6,7 min (3.972 arquivos, 99,6 MB), prévia clicada (3 janelas, Mercado Geral, Regiões, Seguros, Previdência, Resseguro) e `site-publish`.

**Observação:** o painel completo que estava aberto na porta 8795 foi iniciado às 11h40 com o código antigo. Reiniciar para ver o Mercado Geral.

---

## 05/12/2026 (tarde), Claude (Dory), painel completo no PC

**Base:** `main` local atualizada até `21864b5` (PR #3 e o commit do coordenador `7b41792`).

**Feito:**
- `models`, `validate` e `site` rodados com os dados reais.
- Filtro de macro-ramo: o 08 Crédito ainda aparecia porque um estorno de run-off deixou prêmio negativo em 2025. Agora só prêmio positivo mantém o macro-ramo no filtro. Resultado: 15 macro-ramos, 123 ramos, 260 companhias.
- `tests/test_dashboard_api.py`: contagens (15 macro-ramos, 123 ramos) e DRE bruta e líquida atualizadas para os números reais depois dos PRs #1 a #3 (resultado técnico 62,39 bi, lucro líquido 33,88 bi, ROE 30,52%). As outras asserções ficaram como estavam. 41 testes passam.
- Top 15 do Overview com nomes inteiros nos botões: Prêmio emitido, Margem de contribuição, Resultado técnico, Lucro líquido.
- Versão dos arquivos estáticos trocada para `2026-12-05d`.
- Cliques em PT e EN nos três segmentos (abas, ordenação, CSV, linhas, botões do Top 15, base bruta e líquida). Nenhum erro novo no console e nenhuma palavra em português sobrando no modo EN.
- `site-publish` rodado.

**Fica aberto:** itens 5, 6, 7 e 9 da tabela.

---

## 05/12/2026 (manhã), Claude (Dory), ajustes autorizados e merge da Fase 5

**Autorização do Saviolli (fato, 05/12 10h57):** "Autorizo todas as alterações e correções. Commit e atualize tudo."

**Feito:**
- Top 15 do Overview: botão "ROE" removido (ficam Prêmio emitido, Margem, Resultado técnico e Lucro).
- Filtro de macro-ramo: saem os macro-ramos sem prêmio nos últimos 3 anos. Isso tira 04 Cascos e 08 Crédito (run-off, zerados desde 2022), além dos zerados em todas as data-bases. Teste sintético atualizado.
- PR da Fase 5 aberto e com merge na `main`.

**Para o PC:** `git pull`, atualizar os 2 testes de `tests/test_dashboard_api.py` com os números reais de hoje (contagem de macro-ramos e ramos, resultado técnico), `models`, `validate`, `site`, conferir e `site-publish`.

---

## 04/12/2026 (noite, 4), Claude (Dory), Fase 5: botões Previdência e Resseguro

**Branch:** `fase5-previdencia-resseguro` (PR novo).

**Decisão do Saviolli (fato, confirmada no card):** a DRE das seguradoras mistas fica só em Seguros. Previdência não tem DRE. Resseguro mostra a DRE dos resseguradores locais.

**Regra do Saviolli (fato, 05/12/2026, vale para o painel inteiro, site público, painel completo e carrossel):**
1. Nomes nunca são resumidos. Companhia, grupo, ramo e produto aparecem inteiros. O texto quebra a linha ou a coluna cresce. Sem corte, sem reticências, sem abreviação.
2. Rankings iguais em todo lugar. Mesmas colunas, nomes e ordem no Overview, no Summary e no carrossel, com um único desenho de ranking por segmento.
3. Linhas das pontes iguais em todo lugar. A DRE (Overview, Summary, Entity e carrossel) e a ponte do resseguro (Summary, LoB, Entity e carrossel) usam a mesma lista de linhas, com os mesmos nomes em PT e EN.
4. A página inteira com um só desenho: cartões, tabelas, botões, espaçamento e formato dos números iguais em todas as abas e segmentos.

**Como a regra foi aplicada (fato):** `report.js` tem uma lista única da DRE (`dreLadder`) e da ponte do resseguro (`reinsBridgeRows`), usadas na tabela do Summary, no gráfico, nos quadros do Overview, na DRE da companhia e no cartão de três colunas. `etl/social.py` repete as mesmas listas (`dre_ladder`, `reins_bridge_rows`, `RANKING_HEADERS`, `MACRO_HEADERS`). O ranking do Summary usa as colunas do ranking do Overview, e a tabela de ramos do Summary usa as colunas da aba LoB. Nos segmentos Previdência e Resseguro o Summary mostra o mesmo ranking do Overview. Cabeçalhos sem abreviação ("Participação %", "Variação anual %", "Índice combinado operacional %", "Lucro líquido", "Patrimônio líquido"). Os gráficos de barras e o waterfall quebram o nome em linhas. O carrossel tem o waterfall deitado, com o nome inteiro de cada linha.

**Feito (fato):**
- `etl/segments.py`: quatro tabelas gold novas, criadas no fim do `models`. `gold_pension_monthly` (contribuições, benefícios, resgates, portabilidade, provisões, participantes por companhia, mês e produto VGBL, PGBL ou tradicional), `gold_pension_uf_monthly`, `gold_reinsurance_cessions_monthly` (cedido, recuperado, comissão, corretagem por cessionária, grupo de ramos e tipo resseguro ou retrocessão) e `gold_reinsurer_operations_monthly` (contas do `ses_valoresresmovgrupos` dos resseguradores locais). Tabela de origem ausente gera tabela vazia.
- `dashboard/segments.py` e rotas `/api/pension` e `/api/reinsurance`. Fluxos somam de janeiro ao mês de referência. Estoques (provisões, participantes) são lidos no mês de referência. Variação contra o mesmo acumulado do ano anterior.
- Front: `dashboard/static/segments.js`, botões no topo, quatro abas por segmento (Overview, Produtos ou Grupos de ramo, Companhias ou Resseguradores, Summary), tabelas ordenáveis com CSV, PT e EN, tema claro e escuro, mobile. Seguros continua igual. O endereço guarda o segmento (`#previdencia/overview`, `#resseguro/entity`).
- Site estático: `etl/static_site.py` exporta os dois endpoints para cada período e agrupamento.
- Testes: `tests/test_segments.py` (4 testes no armazém sintético: tabelas vazias, acumulado e estoque, resseguro e DRE local, rotas HTTP).

**Números (fato, dados reais, 2026-09, grupos):** Previdência: contribuições R$ 117,40 bi (−4,2%), VGBL 105,36, PGBL 9,85, tradicional 2,19, resgates 108,68, benefícios 3,53, captação líquida 5,19 bi, provisões 1,86 tri (+13,8%), 33,05 milhões de participantes, 44 companhias. Resseguro: cedido R$ 28,28 bi (+6,5%), recuperado 12,66 bi (44,8%), comissão 18,9%, 51,8% para locais, retrocessão 4,04 bi, 139 cessionárias. Locais: emitido 13,45 bi, sinistralidade 71,4%, retida 66,3%, índice combinado 93,4%, lucro 515 mi, ROE 7,3%, solvência 274%, 15 resseguradores.

**Conferência 2025 (fato):** contribuições 157,84 bi, VGBL 139,31, PGBL 15,54, tradicional 2,99. Batem com a referência pedida (157,8, 139,3, 15,5 e 3,0). A referência veio da conversa. Não abri o Painel de Inteligência da SUSEP nesta rodada (pendência 7).

**Não verificado (desconhecido):** sentido de `tipotransf` D e R (pendência 6). Provisões do tradicional (não há tabela de fundos para ele). Corretagem vem zero em todos os meses do SES.

**Testes:** 39 passam. Os 2 que falham (`test_dashboard_api.py`) falham também na `main`, porque esperam números de antes do PR #2 (pendência 8).

---

## 04/12/2026 (noite, 3), Claude (Dory), publicação e correção do VGBL antigo

**Feito (fato):** PR #1 com merge na `main` (`715ef24`). No PC: `models`, `validate` e `site` sem erro; painel completo e preview conferidos; `site-publish` rodou (gh-pages `ec22768`). Relatório `audit/descoberta_previdencia_resseguro.md` enviado à `main` (`787b392`).

**Números de conferência (2026-09, bruto, dados reais):** 140 companhias na DRE de mercado; resultado técnico R$ 48,0 bi = prêmio ganho 159,0 bi − sinistros 63,3 bi − aquisição 44,1 bi − resseguro 8,6 bi + outros técnicos 5,1 bi. Comissão de resseguro recuperada (retido): R$ 5,7 bi.

**Problema achado nos dados reais:** o ramo 1392 (VGBL) continuava no filtro de ramos do painel completo. Antes de 201312 o SES não separa a capitalização e o VGBL vinha em `premio_de_seguros` (ex.: R$ 41,3 bi em 2012-12). O teste sintético não pegava porque só tinha 2026.

**Corrigido:** `etl/models.py` tira os ramos de acumulação antes de 201312. O servidor nunca mostra 0992, 0994 e 1392 no filtro e não usa esses ramos para decidir quem entra na lista de companhias. Teste novo `test_vgbl_before_2013_is_not_insurance_premium`. Site público (2020 em diante) não muda. Para o painel completo local, rodar `models` e `site` de novo.

---

## 05/12/2026, Claude (Dory), revisão do PR #1 contra a main

**Branch:** `correcoes-painel-2026-12-04` (mesmo PR #1).

**Pedido:** conferir se o PR está coerente com a `main` (commits de documentação de 04/12) e com a regra de prêmio de pessoas (inclui vida em capitalização, sem VGBL), e resolver conflitos.

**Conferido (fato):**
- A branch já parte do último commit da `main` (`388eb4f`). O GitHub mostra o PR sem conflitos (`mergeable_state: clean`). Não houve conflito para resolver.
- O PR não mexe no cálculo do prêmio emitido. A soma da capitalização fora dos ramos 0992, 0994 e 1392 continua igual à da `main`.

**Corrigido (fato, com teste):** o escopo "danos e pessoas" do PR considerava qualquer companhia com linha no SES, mesmo com prêmio de seguros zero. Uma companhia só de VGBL entraria na DRE de mercado e na lista de companhias, e o ramo 1392 (VGBL) aparecia no filtro de ramos. Agora:
- lista de companhias e DRE/balanço/solvência/ROE de mercado: só companhias com prêmio emitido bruto diferente de zero (esse prêmio já exclui VGBL);
- filtro de ramos: saem os ramos com prêmio zero em todas as data-bases (inclui 0992, 0994 e 1392);
- teste novo `test_vgbl_only_company_stays_out_of_scope` (falha no código anterior, passa no novo);
- Nota Explicativa 7 ganhou uma frase com essa regra.

**Testes:** 30 passam. Os 6 que falham/erram dependem dos dados reais e dos PDFs, como antes. Rodado com `latin-1` no lugar de `cp1252` numa cópia, porque a sessão não tem a extensão de encodings do DuckDB.

**Decisão do Saviolli (fato, 05/12):** o ranking continua entrando por padrão no carrossel mensal (`--sem-ranking` tira). Isso substitui a regra antiga de deixar o ranking desligado.

**Não verificado (desconhecido):** quantas companhias saem do escopo com os dados reais. Conferir depois da regeneração (pendência 5).

---

## 04/12/2026 (noite, 2), Claude, decisão sobre previdência e resseguro

**Branch:** `correcoes-painel-2026-12-04` (mesmo PR #1).

**Decisão do Saviolli (fato):** opção C. Previdência e resseguro entram no projeto como segmentos próprios, como as abas do Painel de Inteligência da SUSEP. Até a Fase 5 ficar pronta, o painel continua só com seguros de danos e pessoas. A DRE das seguradoras mistas segue inteira, e a parte de previdência aparece em "Outros técnicos".

**Feito:** script `audit/descobrir_previdencia_resseguro.py`. Ele lê o DuckDB em modo somente leitura e grava `audit/descoberta_previdencia_resseguro.md` com colunas, linhas, período, companhias, totais por ano e amostra de cada tabela de previdência e resseguro do bronze, além da DRE do Quadro 23 por tipo de companhia. Testado num armazém sintético.

**Plano da Fase 5 (hipótese de desenho, a confirmar com o relatório de descoberta):**
1. Descoberta (passo atual). Confirmar, para cada tabela, se os valores são mensais ou acumulados no ano, as unidades e os tipos de produto (`tipoprod`, `tipoplano`).
2. Referência externa. Copiar do Painel de Inteligência da SUSEP os totais das abas Previdência e Resseguros para `config/susep_painel_inteligencia.json`, como já foi feito para Danos e Pessoas.
3. Modelos gold. Previdência: contribuições por produto (PGBL, VGBL, tradicional), resgates, portabilidades, benefícios e provisões, por companhia e competência (`ses_contrib_benef`, `ses_pgbl_*`, `ses_vgbl_*`, `ses_prev_*`, `ses_prov_segprev`, `ses_transferenciasexternas`). Resseguro: cessões e recuperações por cessionária e grupo de ramos, resseguro (quadro 51) e retrocessão (51R) em `ses_cessoes_recebidas`, mais a DRE dos resseguradores locais (`entity_reporting_type = 'REINSURER'`).
4. Classificação das companhias por segmento: seguradora, EAPC, seguradora mista (seguros e previdência) e ressegurador local. Regra para a DRE das mistas: definir com o Saviolli (ela não se separa por produto no Quadro 23).
5. Painel: seletor de segmento (Seguros, Previdência, Resseguro) com Overview, ranking e Summary próprios. Conferência com o painel da SUSEP na aba Validations.
6. Carrossel: um bloco por segmento ou um carrossel por segmento (definir).

**Pergunta em aberto para a etapa 4:** como tratar a DRE das seguradoras mistas.

---

## 04/12/2026 (noite), Claude, sessão de correções do painel

**Branch:** `correcoes-painel-2026-12-04`. **Commit:** `311c5b3`. **PR:** https://github.com/Gcsaviolli/Insurance-Analytics/pull/1 (aberto, sem merge).

**Pedidos do Saviolli nesta sessão:**
1. Comentário que continuava em português ao trocar para inglês. Revisar todas as abas e testar todos os botões.
2. Custos de aquisição sem destaque, presentes na Bridge, seguindo a lógica Bruto x Líquido de resseguro.
3. Bridge do Overview maior, com o resultado técnico aberto.
4. Tirar do filtro de macro-ramo os ramos zerados em todas as data-bases (ex.: Saúde).
5. Olhar só o mercado de seguros de danos e pessoas, como no Painel de Inteligência da SUSEP.
6. Nome "Gabriel Cardoso Saviolli" pequeno abaixo do título. Título "Insurance Analytics - Brasil".
7. Modelo de carrossel mensal com os quadros do Summary.
8. Rankings do Overview e do Summary iguais, com os mesmos cabeçalhos.
9. 0234 (Riscos de Petróleo, run-off) junto de 17 Petróleo.
10. Na DRE de mercado, só o Resultado do exercício destacado.

**Feito (fato, conferido em teste):**
- Comissão de resseguro (Quadro 23, conta 11324) rateada por ramo em `etl/models.py` (`gold_lob_monthly`), pela despesa de resseguro do ramo (ou prêmio cedido). Colunas novas `reinsurance_commission_recovered` e `net_commission_expense`. O prêmio ganho retido cai no valor da comissão. A aquisição retida cai no mesmo valor. A margem retida não muda. Os sinistros retidos e a conferência com o 12231 também não mudam.
- O servidor (`_pure_basis_and_bridge`) tira a aquisição retida da identidade da margem retida, sem coluna nova nas consultas.
- Escopo danos e pessoas em `dashboard/server.py`: DRE, balanço, solvência e ROE de mercado somam só companhias com prêmio no SES. A lista de companhias segue a mesma regra. A auditoria da escada da DRE continua com todas as companhias.
- Macro-ramos com prêmio zero em todas as data-bases saem do `/api/meta`. O 0234 foi para o macro 17 em `gold.dim_lines_of_business`.
- Campos novos na DRE de mercado: `q23_seg_*` e `dre_technical_other`. A Bridge do Overview, a DRE do Summary e o carrossel abrem o resultado técnico. Com dados antigos, a Bridge começa no resultado técnico, como antes.
- Interface: título e nome, aquisição sem destaque e com rótulo bruto/retido, ranking compartilhado entre Overview e Summary (`enrichRankingRows`, `rankingRowCells` em `app.js`), só o lucro destacado, numeração do Summary de 01 a 08, traduções novas e troca de idioma que mantém aba e filtros.
- Carrossel (`etl/social.py`) na ordem dos quadros do Summary, com ranking por padrão (`--sem-ranking` tira).
- Documentação: Nota Explicativa 7 (`docs_susep/NOTAS_EXPLICATIVAS.md`) e `docs/GUIA_PUBLICACAO_MENSAL.md`.
- Testes novos: `tests/test_server_synthetic.py` (servidor de ponta a ponta sobre o armazém sintético) e casos em `tests/test_etl_core.py` e `tests/test_dashboard_api.py`. 30 testes passam. Os que falham dependem dos dados reais e dos PDFs, como antes.

**Correção registrada:** numa pergunta ao Saviolli eu disse que a comissão estava dentro da receita de resseguro do SES. Os dados mostram que ela está descontada da despesa de resseguro (`12031`). A regra escolhida (opção A, comissão real com rateio) foi aplicada com o mecanismo correto.

**Não verificado (desconhecido):** comportamento com o armazém real. Não havia DuckDB com os dados da SUSEP na sessão. Os números da Bridge aberta vistos no teste local saíram de uma soma provisória feita só para visualizar o layout.

**Como testei sem os dados reais:** cópia do repo com `encoding='latin-1'` no lugar de `cp1252` (o DuckDB da sessão não tinha a extensão de encodings), site estático de teste com os JSONs publicados e varredura com Playwright em PT e EN.

### 10/12/2026 (tarde) - PMBaC fora do card de Previdência
- Feito: PMBaC saiu do card 1 (quadro Previdência) e do texto do post (modelo_post.md). Continua só como coluna no ranking de previdência (card 4).
- Kit set/2026 regerado (PDF, cards, post) e copiado para a pasta oficial Publicacoes\linkedin\2026-09.
- Falta: o usuário publicar o post no LinkedIn (manual, só com o aval dele).

### 10/12/2026 (tarde) - Novo texto do post
- Feito: modelo_post.md trocado pelo texto do usuário (valores por extenso "bilhões", "alta/queda de X%", "recuou", Quadro Estatístico 23, #VibeCoding em linha própria). Números iguais aos do carrossel (cards não mudaram).
- Falta: o usuário postar no LinkedIn (manual).

### 10/12/2026 (tarde) - Mercado Geral no carrossel e mapa por UF
- Feito: carrossel passa a ter 6 cards. Card 1 = Mercado Geral (capa): total 315,2 bi, segmentos, jan a set 2022-2026, mapa do Brasil (malha IBGE) em 5 faixas de participação (até 1%, 1-2%, 2-5%, 5-10%, acima de 10%) em tons claros com siglas finas em preto, regiões e 3 maiores estados. Card 2 = Overview (Seguros, Previdência, Resseguro).
- Mesma paleta em faixas aplicada ao mapa da aba Regiões do painel (segments.js mapChart) e publicada no gh-pages (sobre o PR 20, sem desfazer).
- Conferência: total e segmentos batem com a Síntese SUSEP; soma das UFs 315,19 x total 315,20.
- Falta: usuário postar no LinkedIn (manual). Kit final em Publicacoes\linkedin\2026-09.
