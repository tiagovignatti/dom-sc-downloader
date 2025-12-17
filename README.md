# DOM/SC Downloader

Extrai o diário oficial de um município da **edição assinada** do DOM/SC (Diário Oficial dos Municípios de Santa Catarina).

## Como funciona

1. Baixa a edição diária assinada do DOM/SC (~20-30 MB)
2. Analisa o sumário para encontrar as páginas do município
3. Extrai apenas as páginas do município solicitado
4. Gera um PDF limpo e formatado (~0.5 MB)

## Instalação

```bash
# Criar ambiente virtual
python3 -m venv venv
source venv/bin/activate

# Instalar dependências
pip install requests beautifulsoup4 pypdf
```

## Uso

```bash
# Ativar ambiente virtual
source venv/bin/activate

# Baixar diário de uma data específica
python domsc_downloader.py --municipio "Penha" --data 2025-11-24

# Usando código do município
python domsc_downloader.py --codigo 136 --data 2025-11-24

# Baixar diário de hoje
python domsc_downloader.py --municipio "Penha"

# Listar municípios conhecidos
python domsc_downloader.py --listar-municipios
```

## Exemplo de saída

```
==================================================
DOM/SC Downloader
==================================================
Município: Penha
Data: 24/11/2025
==================================================
Buscando edição de 24/11/2025... OK
Usando cache: 1764001741_edicao_5000_assinada.pdf
Analisando sumário... OK (84 municípios)
Município: Penha (páginas 687-725)
Extraindo páginas 687-725... OK (39 páginas, 0.4 MB)

==================================================
RESULTADO
==================================================
PDF gerado: downloads/municipio_136/Penha_2025-11-24.pdf
Páginas: 687-725 (39 páginas)
==================================================
```

## Opções

| Opção | Descrição |
|-------|-----------|
| `-m, --municipio` | Nome do município |
| `-c, --codigo` | Código do município |
| `-d, --data` | Data (YYYY-MM-DD). Padrão: hoje |
| `-o, --output` | Diretório de saída. Padrão: downloads |
| `-q, --quiet` | Modo silencioso |
| `--listar-municipios` | Lista municípios conhecidos |

## Cache

As edições baixadas são armazenadas em cache (`/tmp/domsc_cache/`), evitando downloads repetidos para a mesma data.

## Códigos de Municípios

| Município | Código |
|-----------|--------|
| Penha | 136 |
| Itapema | 133 |
| Balneário Camboriú | 17 |
| Florianópolis | 68 |
| Joinville | 101 |
| Blumenau | 28 |
| Itajaí | 93 |

Para outros municípios: https://diariomunicipal.sc.gov.br

## Dependências

- **requests** + **beautifulsoup4**: Web scraping
- **pypdf**: Manipulação de PDFs

---

## Contexto: Querido Diário

Este projeto foi desenvolvido como uma prova de conceito para resolver um problema enfrentado pelo [Querido Diário](https://queridodiario.ok.org.br/), uma iniciativa da [Open Knowledge Brasil](https://ok.org.br/) que liberta informações dos diários oficiais municipais.

### O Problema

Os municípios de Santa Catarina que utilizam a plataforma CIGA/DOM-SC publicam seus diários oficiais em uma **edição consolidada diária** contendo todos os municípios em um único PDF (~20-60 MB), ao invés de disponibilizar PDFs individuais por município.

Isso cria um desafio arquitetural para o Querido Diário, cujo pipeline espera que os spiders retornem URLs de arquivos individuais para download. A discussão técnica está documentada em:

- **PR #1420**: [okfn-brasil/querido-diario#1420](https://github.com/okfn-brasil/querido-diario/pull/1420)
- **Repositório**: [github.com/okfn-brasil/querido-diario](https://github.com/okfn-brasil/querido-diario)

### Solução Atual

Este script resolve o problema baixando a edição completa, parseando o sumário para encontrar as páginas de cada município, e extraindo apenas as páginas relevantes. Funciona bem com caching local.

---

## Otimização: Download Parcial via HTTP Range Requests

### Descoberta

O servidor do DOM/SC (S3 cache via Cloudflare) **suporta HTTP Range Requests**:

```bash
$ curl -sI -L "https://edicao.dom.sc.gov.br/2025/12/1765906696_edicao_5019_assinada.pdf"
HTTP/2 200
content-length: 63035972
accept-ranges: bytes

$ curl -sI -L -r 0-1000 "https://edicao.dom.sc.gov.br/2025/12/1765906696_edicao_5019_assinada.pdf"
HTTP/2 206
content-length: 1001
content-range: bytes 0-1000/63035972
```

Isso significa que é **teoricamente possível** baixar apenas partes específicas do PDF sem baixar o arquivo inteiro (~60 MB).

### O Desafio Técnico

Extrair páginas específicas de um PDF remoto via range requests é complexo devido à estrutura interna dos PDFs:

1. **Estrutura não-sequencial**: Os dados das páginas estão espalhados pelo arquivo, não em ordem sequencial
2. **Tabela de referências cruzadas (xref)**: Localizada no **final** do arquivo, mapeia onde cada objeto está
3. **Streams comprimidos**: A maioria dos PDFs usa compressão (FlateDecode)
4. **Dependências entre objetos**: Fontes, imagens e recursos são compartilhados entre páginas

#### Abordagem Teórica para Download Parcial

```
1. Baixar o FINAL do PDF (~1 MB) → obter xref table e trailer
2. Parsear xref → encontrar localização do catálogo e outline (sumário)
3. Baixar ranges específicos → parsear sumário para encontrar páginas do município
4. Identificar byte ranges das páginas desejadas e suas dependências
5. Baixar apenas esses ranges
6. Reconstruir um PDF válido a partir dos fragmentos
```

### Resultados da Investigação

| Aspecto | Status | Detalhes |
|---------|--------|----------|
| Servidor suporta range requests | ✅ Confirmado | `Accept-Ranges: bytes`, HTTP 206 funciona |
| Leitura de xref via range requests | ✅ Funciona | ~500KB para ler estrutura completa |
| pypdf com HTTP streaming | ❌ Baixa 100% | Não faz lazy loading |
| pikepdf com HTTP streaming | ⚠️ Baixa ~69% | Melhor, mas ainda substancial (41MB) |
| PDF Outlines (bookmarks) úteis | ❌ Não | São marcadores internos (`_GoBack`), não o sumário |
| TOC real | ℹ️ Está no texto | Páginas 1-2 contêm sumário em texto |

#### Experimentos Realizados

```python
# Wrapper HTTP com caching por chunks testado com pypdf e pikepdf
class CachingHTTPFile:
    """File-like object que baixa apenas os chunks necessários."""
    # Implementação completa disponível nos testes
```

**Resultados:**
- `pypdf`: 241 chunks (60.2 MB, **100%**) - lê arquivo inteiro ao abrir
- `pikepdf`: 166 chunks (41.5 MB, **69%**) - melhor, mas ainda significativo

#### Parsing Manual de xref

```python
# É possível ler apenas o xref table via range requests:
# 1. Ler últimos 500 bytes → encontrar startxref
# 2. Ler xref table (~500KB para 141k objetos)
# 3. Localizar objetos específicos pelo offset
# Total: ~500KB (0.8% do arquivo) para metadados
```

#### Por que Download Parcial de Páginas é Complexo

1. **Estrutura não-linear**: Dados de páginas espalhados pelo arquivo
2. **Dependências**: Fontes, imagens, recursos compartilhados entre páginas
3. **Streams comprimidos**: Conteúdo usa FlateDecode
4. **PDF bookmarks inúteis**: Não mapeiam para municípios
5. **TOC em texto**: Requer extrair e parsear conteúdo das primeiras páginas

### Conclusão

**Para o caso de uso do Querido Diário, caching local é a solução mais prática:**

| Cenário | Abordagem | Download |
|---------|-----------|----------|
| 1 município/dia | Cache local | 60MB (1x) |
| 295 municípios/dia | Cache local | 60MB (1x), não 17GB |
| Sem armazenamento | Download parcial | Complexo, ~5MB estimado |

O download parcial só vale a pena se:
1. Necessário extrair apenas 1-2 municípios **E**
2. Não há espaço para cachear o arquivo de 60MB

#### Economia Real com Caching

```
Sem caching:  295 municípios × 60MB = 17.7 GB/dia
Com caching:  1 × 60MB + processamento local = 60 MB/dia
Economia:     99.7%
```

### Trabalho Futuro

Para implementar download parcial verdadeiro, seria necessário:

1. **Parser de xref customizado** (já funciona)
2. **Resolver dependências de objetos** (fontes, recursos)
3. **Baixar páginas seletivamente** por byte offset
4. **Reconstruir PDF válido** dos fragmentos

Complexidade estimada: **Alta**. Benefício marginal vs. caching: **Baixo**.

### Referências

- [PDF Reference 1.7](https://opensource.adobe.com/dc-acrobat-sdk-docs/pdfstandards/PDF32000_2008.pdf) - Especificação oficial
- [pikepdf docs](https://pikepdf.readthedocs.io/) - Melhor opção para manipulação low-level
- [HTTP Range Requests (MDN)](https://developer.mozilla.org/en-US/docs/Web/HTTP/Range_requests)

### Contribuições

Se você tem experiência com parsing de PDFs em baixo nível ou conhece bibliotecas que suportem lazy loading real, contribuições são bem-vindas!

---

## Tagged PDF (PDF/UA)

### Descoberta

A edição assinada do DOM/SC é um **Tagged PDF** (PDF/UA - Universal Accessibility), contendo uma árvore de estrutura semântica com tags customizadas:

```
/Document
  /Article
    /folha (seção por município)
      /municipio (nome do município)
      /entidade (órgão publicador)
      /titulo (título do ato)
      /codAto (código do ato)
      /texto (conteúdo do ato)
    /TOC (sumário)
      /TOCI (item do sumário com links internos)
```

Verificação via `pdfium_test --show-structure`:
```bash
pdfium_test --show-structure /tmp/domsc_cache/edicao_assinada.pdf | head -100
```

### RoleMap de Tags Customizadas

```
/municipio      → /P
/entidade       → /P
/titulo         → /P
/texto          → /P
/folha          → /Sect
/codAto         → /P
/cod_tcesc      → /P
/sumario_-_titulo → /P
```

### Preservação de Tags na Extração

| Ferramenta | Preserva StructTreeRoot | Preserva MarkInfo |
|------------|------------------------|-------------------|
| pypdf | ❌ Não | ❌ Não |
| pikepdf | ❌ Não | ❌ Não |
| **qpdf** | ✅ Sim | ✅ Sim |

O script agora usa **qpdf** automaticamente (se instalado) para preservar a estrutura de tags:

```bash
# Instalação
sudo apt install qpdf  # Debian/Ubuntu
brew install qpdf      # macOS

# O script detecta automaticamente
python domsc_downloader.py --municipio "Penha" --data 2025-12-16
# Output: Extraindo páginas 1160-1215 (qpdf)... OK
```

### Benefícios de PDFs com Tags

1. **Acessibilidade**: Compatível com leitores de tela
2. **Extração de texto**: Ordem de leitura correta
3. **Estrutura semântica**: Identificação automática de municípios, atos, entidades
4. **Reflow**: Adapta-se a diferentes tamanhos de tela

### Uso Programático das Tags

```python
import pikepdf

pdf = pikepdf.open('Penha_2025-12-16.pdf')
struct_root = pdf.Root.StructTreeRoot

# Verificar se é Tagged PDF
is_tagged = '/MarkInfo' in pdf.Root and pdf.Root.MarkInfo.get('/Marked', False)

# Acessar RoleMap (tags customizadas)
role_map = struct_root.RoleMap
# {'/municipio': '/P', '/titulo': '/P', ...}

# Navegar na árvore de estrutura
def walk_structure(node, depth=0):
    if isinstance(node, pikepdf.Dictionary):
        tag = node.get('/S', 'N/A')
        print(f"{'  ' * depth}{tag}")
        if '/K' in node:
            children = node.K
            if isinstance(children, pikepdf.Array):
                for child in children:
                    walk_structure(child, depth + 1)

walk_structure(struct_root.K)
```
