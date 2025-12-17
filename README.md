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
