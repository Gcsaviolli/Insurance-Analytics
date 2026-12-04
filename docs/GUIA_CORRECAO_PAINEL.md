# Guia de correção do Insurance Analytics

**Data:** 04/12/2026
**Painel:** https://gcsaviolli.github.io/Insurance-Analytics/
**Repositório:** gcsaviolli/Insurance-Analytics (branch `main` para o código, `gh-pages` para o site publicado)
**Referência oficial:** Painel de Inteligência do Mercado de Seguros da SUSEP (www2.susep.gov.br/safe/menuestatistica/pims.html)
**Situação:** executado em 04/12/2026. O prêmio com capitalização, a conferência com o painel da SUSEP e a conferência das
25 maiores do ranking com a DF oficial estão no ar. O resultado está em `docs/VALIDACAO_BOLETIM_SUSEP.md` e na seção 6 do dossiê.

Legenda usada no guia:

| Marca | Significado |
|---|---|
| **[FATO]** | Conferido em fonte ou no código |
| **[INFERÊNCIA]** | Conclusão tirada dos fatos, com boa evidência |
| **[HIPÓTESE]** | Ainda precisa de teste |
| **[DECISÃO]** | Escolha do Saviolli |
| **[FEITO]** | Já alterado no código, mas não publicado |
| **[A FAZER]** | Próximo passo |

---

## 0. Situação em 04/12/2026 (executado)

- **Fase 1:** script rodado. Pessoas com `premio_emitido_cap` sem VGBL ficou em +0,39% (dez/2025) e +0,44% (set/2026), dentro do limite de 0,5%. Decisão 2A aplicada. Dotais ficam dentro (somam menos de R$ 0,5 bi).
- **Fase 2:** `etl/models.py` soma a parcela (coluna nova `issued_premium_cap_included`). O retido passou a ser `12045 + parcela`, porque o VMR não traz a capitalização. O prêmio ganho da SUSEP também não traz a parcela, então sinistralidade não muda.
- **Fase 3:** conciliação com o VMR 12009 desconta a parcela e segue 181/181. Testes novos para vida individual e VGBL. Suíte completa passando.
- **Fase 4:** Nota 6 em `docs_susep/NOTAS_EXPLICATIVAS.md` (quebra de série), `docs/VALIDACAO_BOLETIM_SUSEP.md` e `README.md` atualizados.
- **Fase 5:** publicado na `main` e na `gh-pages`. Set/2026: R$ 174,29 bi (SUSEP 174,16 bi, +0,1%).

---

## 1. Resumo executivo

1. **Sinistros batem com a SUSEP.** [FATO] Sinistros ocorridos de danos e de pessoas batem até o real em dez/2025 e em set/2026.
2. **Prêmio de danos bate.** [FATO] A diferença é de no máximo 0,1%.
3. **Prêmio de pessoas está 23,5% abaixo.** [FATO] Isso deixa o prêmio total do mercado cerca de 8% abaixo do da SUSEP.
4. **Causa provável.** [INFERÊNCIA] O painel soma só a coluna `premio_emitido2` da Ses_seguros e ignora `premio_emitido_cap`, que é o prêmio emitido em regime de capitalização. Nas seguradoras de vida e previdência, uma parte grande do seguro de vida individual (ramo 1391) é registrada nessa segunda coluna.
5. **Rótulos.** [FEITO] Todo prêmio e todo sinistro do painel agora diz qual medida é (emitido, ganho ou ocorrido) e em qual base (bruto ou retido).
6. **Botão PT/EN.** [FEITO] O botão não funcionava no Summary. A causa foi encontrada e corrigida.
7. **Publicação.** [A FAZER] Nada foi publicado. As alterações estão no arquivo `insurance-analytics-correcoes.patch`.

---

## 2. Histórico da conversa

| # | Pedido | O que foi feito | Situação |
|---|---|---|---|
| 1 | Confirmar se os dados batem com o painel da SUSEP | O painel da SUSEP foi aberto e os totais foram lidos nos tooltips. A comparação foi feita por segmento (danos e pessoas) | Sinistros e danos batem. Pessoas, não |
| 2 | Prêmios e sinistros sempre com o tipo descrito | Rótulos padronizados em 6 arquivos do painel, com tradução em inglês | [FEITO], não publicado |
| 3 | Botão de idioma quebrado no Summary | Causa encontrada no `i18n.js` e corrigida. Testado numa cópia local do site | [FEITO], não publicado |
| 4 | "Existe alguma base para complementar o saldo" | Foi achada a coluna `premio_emitido_cap` no dicionário oficial. Foi criado um script para testar a hipótese | [HIPÓTESE], falta rodar o script |
| 5 | Guia estruturado para a correção completa | Este documento | Entregue |

---

## 3. Conferência contra o Painel de Inteligência da SUSEP

**Como foi feita:** aba "Danos e Pessoas" do painel da SUSEP, dados de jan/2021 a set/2026, atualizado em 30/11/2026. Os valores foram lidos nos tooltips do gráfico "Prêmios e Sinistros - Evolução", primeiro com o filtro "Danos" e depois sem filtro. Pessoas é o total menos danos. A base é sem VGBL.

**Equivalência de conceitos:** [FATO]
- "Prêmios" no painel da SUSEP é o mesmo que "Prêmio emitido bruto" no Insurance Analytics.
- "Sinistros" no painel da SUSEP é o mesmo que "Sinistros ocorridos brutos" no Insurance Analytics.
- No Insurance Analytics, pessoas são os macro-ramos 09 (Pessoas Coletivo), 13 (Pessoas Individual) e 22 (Pessoas EFPC). Danos são o restante.

Valores em R$ bilhões, acumulados no ano:

| Período | Medida | Segmento | SUSEP | Insurance Analytics | Diferença |
|---|---|---|---:|---:|---:|
| Dez/2025 | Prêmio emitido | Danos | 145,700 | 145,660 | 0,0% |
| Dez/2025 | Prêmio emitido | **Pessoas** | **77,587** | **59,324** | **-23,5%** |
| Dez/2025 | Prêmio emitido | Total | 223,287 | 204,984 | -8,2% |
| Dez/2025 | Sinistros ocorridos | Danos | 62,732 | 62,732 | 0,0% |
| Dez/2025 | Sinistros ocorridos | Pessoas | 16,450 | 16,450 | 0,0% |
| Set/2026 | Prêmio emitido | Danos | 111,789 | 111,649 | -0,1% |
| Set/2026 | Prêmio emitido | **Pessoas** | **62,373** | **47,691** | **-23,5%** |
| Set/2026 | Prêmio emitido | Total | 174,161 | 159,340 | -8,5% |
| Set/2026 | Sinistros ocorridos | Danos | 49,166 | 49,165 | 0,0% |
| Set/2026 | Sinistros ocorridos | Pessoas | 12,974 | 12,974 | 0,0% |

**Consistência com a validação anterior:** [FATO] O documento `docs/VALIDACAO_BOLETIM_SUSEP.md`, de 03/12/2026, já registrava a mesma lacuna contra o Boletim Susep (pessoas -23,5%, vida cerca de -44%). Lá também estava registrado que o total pela DRE (Quadro 23) bate com o Boletim (+0,1%). Ou seja, o dinheiro existe na base. Só não entra no cálculo por ramo.

---

## 4. Diagnóstico da lacuna de prêmio em pessoas

### 4.1 Evidências

1. **[FATO] Dicionário oficial (`docs_susep/Documentacao_das_tabelas.rtf`), tabela Ses_seguros:**
   - `premio_emitido2`: "Prêmios Emitidos (bruto de Resseguro) = Prêmio Seguros + Retrocessões Aceitas + Recuperação de Custo Inicial de Contratação - Prêmio Cedido a Consórcios e Fundos"
   - `premio_emitido_cap`: "Prêmios Emitidos em regime de capitalização (VGBL, dotais, etc)"
   - `sinistros_ocorridos_cap`: sinistros ocorridos em regime de capitalização ou de repartição de capitais de cobertura
2. **[FATO] Código (`etl/models.py`, modelo `gold_lob_monthly`):**
   - O prêmio emitido usa só `COALESCE(s.premio_emitido2, s.premio_de_seguros, s.premio_direto, 0.0)`.
   - `premio_emitido_cap` é carregado como `issued_premium_cap`, mas não entra em nenhum total.
   - `sinistros_ocorridos_cap` entra em "outras despesas" (`gross_other_cap_net`), não em sinistros.
3. **[FATO] Export `exports/ranking_premio_lob_anual.csv`, ramo 1391 (Vida), 2025:**

   | Companhia | Prêmio emitido (R$ bi) | Outras despesas, ou seja, sinistro de capitalização (R$ bi) |
   |---|---:|---:|
   | Prudential | 0,000 | 0,202 |
   | Bradesco Vida e Previdência | 0,593 | 0,138 |
   | MetLife | 0,024 | 0,044 |
   | Mongeral Aegon | 0,313 | 0,032 |

   A Prudential tem sinistro em regime de capitalização no ramo de vida e prêmio zero. Ou seja, o prêmio dela está na coluna `_cap`.
4. **[FATO] Validação anterior:** no SES_UF2, a Prudential tem R$ 5,43 bi de prêmio em 2025.

### 4.2 Conclusão

- **[INFERÊNCIA]** O painel da SUSEP considera `premio_emitido2 + premio_emitido_cap`, excluindo os ramos de VGBL. O Insurance Analytics usa só `premio_emitido2`.
- **[INFERÊNCIA]** Os sinistros batem porque a SUSEP também usa só `sinistro_ocorrido`, sem a parcela `_cap`.
- **[HIPÓTESE]** Não se sabe ainda se os dotais (0983, 0986, 1383, 1386) entram no "pessoas" da SUSEP. O script do passo 5.1 mostra isso.
- **[HIPÓTESE]** Não se sabe se `premio_ganho` já inclui a parcela de capitalização. Se não incluir, a sinistralidade dessas companhias também muda.

---

## 5. Plano de correção completa

### Fase 1: Confirmar a hipótese (antes de mexer no modelo)

**5.1** Rodar o script de conferência (somente leitura, não altera o DuckDB):

```powershell
.venv\Scripts\python.exe audit\conferir_painel_susep.py
```

O que ele mostra, para dez/2025 e set/2026, separando danos e pessoas:
- o valor atual e o valor com `premio_emitido_cap` sem VGBL, contra o painel da SUSEP.
- o mesmo para sinistros, com e sem a parcela `_cap`.
- os ramos de pessoas com prêmio em capitalização, com os ramos de VGBL marcados.
- as 10 companhias com mais prêmio em capitalização fora do VGBL.

**Critério de aceite:**

| Linha do script | Resultado esperado |
|---|---|
| Pessoas, "+ premio_emitido_cap sem VGBL" | Diferença de no máximo 0,5% |
| Danos, "premio_emitido2" | Continua em no máximo 0,1% |
| Sinistros, sem `_cap` | Continua em 0,0% |

**Se não bater:**
- Se sobrar diferença do tamanho dos dotais, ajustar a lista de exclusão (5.2).
- Se a diferença continuar perto de 23%, a hipótese cai e a alternativa é usar o SES_UF2 (decisão C da seção 7).

**5.2** Definir a lista de ramos fora do painel da SUSEP:
- Ponto de partida, constante `VGBL` do script: `0992`, `0994`, `1392`.
- Conferir no catálogo de ramos se existem outros códigos de VGBL, VAGP, VRGP, VRSA, VRID ou VDR, inclusive ramos em run-off.

### Fase 2: Corrigir o modelo (`etl/models.py`)

**5.3** Em `gold_lob_monthly`, dentro do CTE `seg_base`, criar a constante e mudar a regra do prêmio emitido:

```python
# Ramos de acumulação (VGBL e afins). Ficam fora do prêmio de seguros, como no painel da SUSEP.
ACCUMULATION_RAMOS = ("0992", "0994", "1392")
```

```sql
SUM(
    CASE
        WHEN s.damesano >= '201312'
        THEN COALESCE(s.premio_emitido2, s.premio_de_seguros, s.premio_direto, 0.0)
             + CASE WHEN TRIM(s.coramo) NOT IN ({accumulation_ramos_sql})
                    THEN COALESCE(s.premio_emitido_cap, 0.0) ELSE 0.0 END
        ELSE COALESCE(NULLIF(s.premio_de_seguros, 0.0), s.premio_direto, 0.0)
    END
) AS issued_premium,
```

Manter `issued_premium_cap` como coluna separada, para mostrar a parcela no painel e na auditoria.

**5.4** Revisar o que depende do prêmio emitido:

| Item | Onde | O que conferir |
|---|---|---|
| Prêmio cedido e retido | CTE `vmr` (cmpid 12032 e 12045) | Se o 12045 já inclui a parcela de capitalização. Se não incluir, o fallback `issued_premium - ceded` passa a ser o retido correto para esses ramos |
| Taxa de retenção | `retention_ratio_pct` | Não pode passar de 100% nos ramos 1391 e 1383 |
| Participação de mercado | `market_issued_total`, `lob_issued_total` | Recalculadas automaticamente |
| Prêmio ganho | `premio_ganho` | Rodar no DuckDB a consulta abaixo para ver se o ganho acompanha o emitido |
| Sinistralidade | `loss_ratio_pct` | Só muda se o prêmio ganho mudar |

Consulta para o prêmio ganho:

```sql
SELECT coenti, SUM(premio_emitido2), SUM(premio_emitido_cap), SUM(premio_ganho)
FROM bronze.ses_seguros
WHERE TRIM(coramo) = '1391' AND damesano BETWEEN '202501' AND '202512'
GROUP BY 1
ORDER BY 3 DESC
LIMIT 10;
```

**5.5** Rodar de novo, na ordem:

```powershell
.venv\Scripts\insurance-analytics models
.venv\Scripts\insurance-analytics validate
.venv\Scripts\insurance-analytics groups
.venv\Scripts\insurance-analytics export
```

### Fase 3: Validações e testes

**5.6** Rodar `audit\conferir_painel_susep.py` de novo. As linhas "premio_emitido2 (painel atual)" de pessoas agora devem bater, porque o modelo já soma a parcela.

**5.7** Conferir a validação interna Ses_seguros x VMR 12009 (cartão "Prêmio emitido bruto" da aba Validations).
- [HIPÓTESE] O 12009 pode não incluir a parcela de capitalização. Nesse caso surge uma diferença nova, que deve ser tratada como "diferença explicada", com uma Nota Explicativa nova em `docs_susep/NOTAS_EXPLICATIVAS.md`.

**5.8** Testes automáticos:
- Criar um teste em `tests/test_etl_core.py` com uma linha sintética de ramo 1391 com `premio_emitido2 = 0` e `premio_emitido_cap > 0`. O prêmio emitido tem que ser igual ao `_cap`.
- Criar uma linha de ramo 1392 (VGBL) para garantir que o VGBL fica fora.
- Rodar `.venv\Scripts\python.exe -m pytest -v` e `.venv\Scripts\python.exe -m ruff check .`

**5.9** Conferir o ranking. Prudential, Bradesco Vida, MetLife, Mongeral, Icatu e XP devem subir no ranking de grupos.

### Fase 4: Documentação

**5.10** Atualizar `docs/VALIDACAO_BOLETIM_SUSEP.md`:
- Nova tabela "depois da correção", contra o Boletim e contra o painel da SUSEP.
- Mudar a conclusão de "lacuna conhecida" para "corrigido".

**5.11** Atualizar o `README.md`, seção Bruto, com a definição: "prêmio emitido bruto = `premio_emitido2` + `premio_emitido_cap`, exceto VGBL".

**5.12** Atualizar `docs/DOSSIE_DO_PROJETO.md`, se ele citar a lacuna.

### Fase 5: Publicação

**5.13** Aplicar as alterações de interface já feitas (seção 6):

```powershell
git checkout -b correcao-painel-susep
git apply insurance-analytics-correcoes.patch
```

**5.14** Gerar e publicar o site:

```powershell
.venv\Scripts\insurance-analytics site
```

Depois, publicar o site na `gh-pages`, conforme a seção 7 de `docs/GUIA_PUBLICACAO_MENSAL.md`.

**5.15** Conferência final no ar:
- Prêmio emitido bruto de set/2026 perto de R$ 174,16 bi (SUSEP).
- Botão PT/EN funcionando no Summary.
- Base "Retido" mostrando os rótulos "retido".

---

## 6. Alterações já feitas (no patch, sem publicar)

### 6.1 Padrão de rótulos [FEITO]

| Medida | Base bruta | Base retida |
|---|---|---|
| Prêmio emitido | Prêmio emitido bruto | Prêmio emitido retido |
| Prêmio ganho | Prêmio ganho bruto | Prêmio ganho retido |
| Sinistros | Sinistros ocorridos brutos | Sinistros ocorridos retidos |
| Sinistralidade | Sinistralidade bruta | Sinistralidade retida |

O rótulo muda junto com o botão Bruto/Retido. Isso vale para cartões, colunas das tabelas (LoB, ramo, carteira da companhia, vitrine), legendas e tooltips dos gráficos, ponte de resseguro, comparação lado a lado e validações. Em inglês: Gross/Net written premium, Gross/Net earned premium e Gross/Net incurred claims.

O que mudou em cada arquivo:

| Arquivo | Mudança |
|---|---|
| `dashboard/static/app.js` | Novo objeto `LBL` com os rótulos que dependem da base, aplicado nas abas Overview, LoB, Entity e Vitrine |
| `dashboard/static/report.js` | Summary: cartões, ranking, tabela de ramos, tendência, ponte de resseguro e DRE ("Sinistros" passa a ser "Sinistros ocorridos") |
| `dashboard/static/controls.js` | Comparação lado a lado, com a linha nova "Sinistros ocorridos" |
| `dashboard/static/validations.js` | Cartões de reconciliação |
| `dashboard/static/index.html` | Títulos fixos e versão dos arquivos (`?v=2026-12-04k`) |
| `dashboard/static/i18n.js` | Traduções novas e correção do botão de idioma |

### 6.2 Botão PT/EN no Summary [FEITO]

- **Causa:** o Summary deixa `#report/AAAA-MM` no endereço. Quando o botão mandava o navegador para o mesmo endereço com o mesmo `#`, o navegador tratava a ação como um salto dentro da página e não recarregava. O idioma salvo nunca era aplicado.
- **Correção:** o idioma passa a ir no endereço (`?lang=en` ou `?lang=pt`), seguido de um recarregamento explícito. O endereço `#report/AAAA-MM` é mantido.
- **Teste:** feito numa cópia local do site publicado. PT para EN e EN para PT funcionam dentro do Summary, sem erros no console.

### 6.3 Arquivos novos [FEITO]

- `audit/conferir_painel_susep.py`: script de conferência da Fase 1.
- `docs/VALIDACAO_BOLETIM_SUSEP.md`: nova seção com a conferência contra o painel da SUSEP.
- `docs/GUIA_CORRECAO_PAINEL.md`: este guia.

### 6.4 Testes

A suíte dá o mesmo resultado antes e depois das alterações: 19 testes passam. Os outros 8 dependem do DuckDB com os dados, que não estava disponível no ambiente de trabalho.

---

## 7. Decisões pendentes [DECISÃO]

| # | Decisão | Opções | Recomendação |
|---|---|---|---|
| 1 | Publicar as alterações de interface | A) Commit na `main` e atualização da `gh-pages` agora. B) Só commit, e o site é gerado depois. C) Esperar a correção do prêmio | **A**, porque a interface não muda nenhum número |
| 2 | Como tratar o prêmio em capitalização | A) Somar ao prêmio emitido (sem VGBL). B) Mostrar em linha separada, sem somar. C) Trocar a fonte de pessoas para o SES_UF2 | **A** se o script bater, porque é o que torna o painel comparável com a SUSEP. **C** se não bater |
| 3 | Dotais (0983, 0986, 1383, 1386) | Dentro ou fora do prêmio de seguros | Seguir o resultado do script |

---

## 8. Riscos e cuidados

1. **Quebra de série.** O prêmio de pessoas sobe cerca de 30% em todos os anos desde 2013. Comparações com posts e prints antigos do LinkedIn deixam de bater. Vale registrar a mudança numa Nota Explicativa com data.
2. **Retenção e resseguro.** Se o VMR 12045 não incluir a parcela de capitalização, a taxa de retenção desses ramos pode ficar distorcida. Isso deve ser conferido no passo 5.4 antes de publicar.
3. **Recargas da SUSEP.** O painel da SUSEP foi atualizado em 30/11/2026. Se o DuckDB tiver sido baixado em outra data, diferenças pequenas (abaixo de 0,1%) são esperadas.
4. **Auditoria de DFs.** A conferência com demonstrações publicadas (78 itens batidos) usa a DRE, que não muda. Ainda assim, vale rodar `validate` para confirmar.

---

## 9. Esforço e qualidade desta entrega

- **Conferência com a SUSEP:** nível de mercado e segmento (danos e pessoas), em duas datas. Não foi feita companhia a companhia.
- **Diagnóstico:** sustentado pelo dicionário oficial, pelo código e pelo export. A confirmação numérica depende do script da Fase 1, que precisa rodar no DuckDB local.
- **Alterações de interface:** testadas no navegador numa cópia local do site. Não estão publicadas.
