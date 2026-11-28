# Catálogo de Fontes Oficiais (SUSEP / SES)

Registro verificável dos documentos oficiais coletados na Etapa 0 para o projeto **Insurance Analytics**, com URL exata, timestamp UTC de coleta, tamanho em bytes e hash SHA-256.

## 1. URL Oficial Verificada da Base Completa (`BaseCompleta.zip`)

- **Link oficial publicado no portal SES (`ses_principal.html`):** `https://www2.susep.gov.br/redarq.asp?arq=BaseCompleta%2ezip`
- **Redirecionamento HTTP verificado:** `302 Found` para `https://www2.susep.gov.br/download/estatisticas/BaseCompleta.zip`
- **Status final verificado (HEAD):** `200 OK`
- **Timestamp da verificação (UTC):** `2026-11-28T14:31:11Z`
- **Content-Type:** `application/x-zip-compressed`
- **Content-Length:** `580260909` bytes (~553,38 MB)
- **Last-Modified:** `Mon, 23 Nov 2026 03:40:32 GMT`
- **ETag:** `"8d9a6c64fc7add1:0"`

> Nota: `BaseCompleta.zip` não é armazenado em `docs_susep/` nem versionado no git. O download é responsabilidade da camada ETL para `data/raw/`.

## 2. Documentos Oficiais Baixados em `docs_susep/`

| Arquivo Local | Descrição | URL Oficial | HTTP | Coleta (UTC) | Tamanho (bytes) | SHA-256 |
| --- | --- | --- | --- | --- | ---: | --- |
| `ses_principal.html` | Página oficial do Sistema de Estatísticas da SUSEP (SES) com links de download e documentação | `https://www2.susep.gov.br/menuestatistica/ses/principal.aspx` | 200 | `2026-11-28T14:30:45Z` | 32546 | `950C5D27817ACB8D1963D02EFA309BF612BB3929124234B552003A1955CED438` |
| `Documentacao_das_tabelas.rtf` | Dicionário oficial das tabelas e colunas do SES/SUSEP | `https://www2.susep.gov.br/menuestatistica/SES/download/Documentacao_das_tabelas.rtf` | 200 | `2026-11-28T14:30:48Z` | 733961 | `D6B37B3691941A74F4FD70B5744BC0BE22A06C9C2821628E8A1EE7C608CE0F2B` |
| `LISTAEMPRESAS.csv` | Lista oficial de entidades supervisionadas processadas no SES | `https://www2.susep.gov.br/menuestatistica/SES/download/LISTAEMPRESAS.csv` | 200 | `2026-11-28T14:30:50Z` | 13142 | `D276E82B64FDC39C47AD28E3B09E8A15AB74BB63EEF3DEDA80081D4EA9B7BFA7` |
| `govbr_susep_dados_estatisticos.html` | Portal institucional da SUSEP no Gov.br para dados estatísticos | `https://www.gov.br/susep/pt-br/central-de-conteudos/dados-estatisticos` | 200 | `2026-11-28T14:32:21Z` | 334211 | `90B8C2101256A104B03A4C9861F95013E9F182AA35A7A157966C8DD1ED8C0FDA` |

## 3. URLs Testadas com Erro HTTP (Registradas para Auditoria)

Durante a coleta em `2026-11-28T14:30Z` a `2026-11-28T14:32Z`, os caminhos legados abaixo retornaram erro HTTP e não devem ser usados no ETL:

| URL Testada | HTTP | Observação / Alternativa Oficial Verificada |
| --- | --- | --- |
| `https://www2.susep.gov.br/menuestatistica/SES/download/BaseCompleta.zip` | 404 | Substituída por `https://www2.susep.gov.br/redarq.asp?arq=BaseCompleta%2ezip` (redireciona 302 para `https://www2.susep.gov.br/download/estatisticas/BaseCompleta.zip`) |
| `https://www.gov.br/susep/pt-br/assuntos/enviar-dados/manual-de-orientacao` | 404 | Página do Manual de Orientação FIP removida/movida no portal Gov.br. Usar `Documentacao_das_tabelas.rtf` (oficial SES) como dicionário canônico de tabelas e colunas |
| `https://www.gov.br/susep/pt-br/assuntos/enviar-dados/manual-de-orientacao/_Manual_de_Orientacao_para_Envio_de_Dados_out2023.pdf` | 404 | Link PDF legado indisponível no Gov.br na data da coleta |
| `https://www.gov.br/susep/pt-br/assuntos/informacoes-ao-mercado/envio-de-dados/fipsusep` | 404 | Rota legada indisponível no portal Gov.br |
| `https://www.gov.br/susep/pt-br/assuntos/informacoes-ao-mercado/envio-de-dados/manual-de-orientacao` | 404 | Rota legada indisponível no portal Gov.br |
| `https://www2.susep.gov.br/menuestatistica/SES/relatorios-de-analise-e-acompanhamento-dos-mercados-supervisionados` | 404 | Link presente em `ses_principal.html`, porém retorna 404 no servidor `www2.susep.gov.br` |
