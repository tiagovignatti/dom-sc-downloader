# DOM/SC Downloader

Baixa atos do **Diário Oficial dos Municípios de Santa Catarina** (DOM/SC) e gera um PDF consolidado.

## Instalação

```bash
# Criar ambiente virtual
python3 -m venv venv
source venv/bin/activate

# Instalar dependências
pip install requests beautifulsoup4 pypdf

# LibreOffice (para converter DOCX em PDF)
sudo apt install libreoffice
```

## Uso

```bash
# Ativar ambiente virtual
source venv/bin/activate

# Baixar atos de hoje
python domsc_downloader.py --municipio "Penha"

# Baixar atos de uma data específica
python domsc_downloader.py --municipio "Penha" --data 2025-12-16

# Usando código do município
python domsc_downloader.py --codigo 136 --data 2025-12-16

# Listar municípios conhecidos
python domsc_downloader.py --listar-municipios
```

## Saída

```
downloads/municipio_136/2025-12-16/
├── 7838930_DECRETO....pdf
├── 7835542_CONTRATO....docx
├── 7835542_CONTRATO....pdf  (convertido)
├── ...
└── Penha_2025-12-16.pdf  ← PDF CONSOLIDADO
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

## Códigos de Municípios

| Município | Código |
|-----------|--------|
| Penha | 136 |
| Balneário Camboriú | 17 |
| Florianópolis | 68 |
| Joinville | 101 |
| Blumenau | 28 |
| Itajaí | 93 |

Para outros municípios: https://diariomunicipal.sc.gov.br

## Sobre

O DOM/SC (CIGA) publica uma edição diária consolidada com todos os municípios. Este script baixa os **atos individuais** de um município específico e gera um PDF único.

## Dependências

- **requests** + **beautifulsoup4**: Web scraping
- **pypdf**: Mesclar PDFs
- **libreoffice**: Converter DOCX para PDF
