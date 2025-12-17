#!/usr/bin/env python3
"""
DOM/SC Downloader - Baixa atos do Diário Oficial dos Municípios de Santa Catarina

Extrai as páginas de um município da edição oficial assinada do DOM/SC.

Uso:
    python domsc_downloader.py --municipio "Penha" --data 2025-11-24
    python domsc_downloader.py --codigo 136 --data 2025-11-24
"""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple
from urllib.parse import urljoin

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    print("Erro: Dependências não instaladas.")
    print("Execute: pip install requests beautifulsoup4")
    sys.exit(1)

try:
    from pypdf import PdfReader, PdfWriter
    PYPDF_AVAILABLE = True
except ImportError:
    PYPDF_AVAILABLE = False

# Códigos de municípios de SC
MUNICIPIOS = {
    "penha": 136,
    "balneário camboriú": 17,
    "balneario camboriu": 17,
    "itajaí": 93,
    "itajai": 93,
    "florianópolis": 68,
    "florianopolis": 68,
    "joinville": 101,
    "blumenau": 28,
    "navegantes": 130,
    "piçarras": 140,
    "picarras": 140,
    "barra velha": 21,
    "são josé": 170,
    "sao jose": 170,
    "criciúma": 53,
    "criciuma": 53,
    "chapecó": 47,
    "chapeco": 47,
    "lages": 104,
    "jaraguá do sul": 98,
    "jaragua do sul": 98,
    "itapema": 133,
}

BASE_URL = "https://diariomunicipal.sc.gov.br"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.7",
}


class DOMSCDownloader:
    def __init__(self, output_dir: str = "downloads", verbose: bool = True):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.verbose = verbose
        self.cache_dir = Path(tempfile.gettempdir()) / "domsc_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def log(self, msg: str, end: str = "\n"):
        if self.verbose:
            print(msg, end=end, flush=True)

    def get_codigo_municipio(self, nome: str) -> Optional[int]:
        if nome.isdigit():
            return int(nome)
        nome_lower = nome.lower().strip()
        return MUNICIPIOS.get(nome_lower)

    def get_nome_municipio(self, codigo: int) -> str:
        """Retorna o nome do município pelo código."""
        for nome, cod in MUNICIPIOS.items():
            if cod == codigo and not any(c.isdigit() for c in nome):
                return nome.title()
        return f"municipio_{codigo}"

    def obter_url_edicao_assinada(self, data: datetime) -> Optional[str]:
        """Obtém a URL da edição assinada para uma data."""
        data_str = data.strftime("%d/%m/%Y")
        url = f"{BASE_URL}/?r=site/edicoes&edicao={data_str}"

        self.log(f"Buscando edição de {data_str}...", end=" ")

        try:
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
        except requests.RequestException as e:
            self.log(f"ERRO: {e}")
            return None

        soup = BeautifulSoup(response.text, "html.parser")

        # Procura link para edição geral assinada
        for link in soup.find_all("a", href=re.compile(r"edicao.*assinada\.pdf")):
            href = link.get("href", "")
            # Verifica se é edição geral (não específica de um município)
            row = link.find_parent("tr")
            if row:
                cells = row.find_all("td")
                if cells and "Edição Geral" in cells[0].get_text():
                    self.log("OK")
                    return href

        # Fallback: primeiro link de edição assinada
        link = soup.find("a", href=re.compile(r"edicao.*assinada\.pdf"))
        if link:
            self.log("OK")
            return link.get("href")

        self.log("Não encontrada")
        return None

    def baixar_edicao_assinada(self, url: str, data: datetime) -> Optional[Path]:
        """Baixa a edição assinada (com cache)."""
        # Usa cache baseado na URL
        filename = url.split("/")[-1]
        cache_path = self.cache_dir / filename

        if cache_path.exists():
            self.log(f"Usando cache: {filename}")
            return cache_path

        self.log(f"Baixando edição ({filename})...", end=" ")

        try:
            response = self.session.get(url, timeout=300, stream=True)
            response.raise_for_status()

            total = int(response.headers.get('content-length', 0))
            with open(cache_path, 'wb') as f:
                downloaded = 0
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total:
                        pct = downloaded * 100 // total
                        self.log(f"\rBaixando edição ({filename})... {pct}%", end="")

            self.log(f"\rBaixando edição ({filename})... OK ({total/1024/1024:.1f} MB)")
            return cache_path

        except requests.RequestException as e:
            self.log(f"ERRO: {e}")
            if cache_path.exists():
                cache_path.unlink()
            return None

    def extrair_sumario(self, pdf_path: Path) -> dict:
        """Extrai o sumário do PDF (município -> página inicial)."""
        if not PYPDF_AVAILABLE:
            return {}

        reader = PdfReader(str(pdf_path))

        # Extrai texto das primeiras páginas (sumário)
        sumario_text = ""
        for i in range(min(10, len(reader.pages))):
            sumario_text += reader.pages[i].extract_text() + "\n"

        # Padrão: "Nome do Município .....número"
        pattern = r'([A-ZÀ-Ú][a-zà-ú]+(?:\s+[A-Za-zÀ-Ú][a-zà-ú\'°]+)*)\s*\.{2,}\s*(\d+)'
        matches = re.findall(pattern, sumario_text)

        # Cria dicionário ordenado por página
        municipios = {}
        for nome, pagina in matches:
            nome_limpo = nome.strip()
            # Ignora entradas que não são municípios
            if nome_limpo.upper() in ["MUNICÍPIOS", "SUMÁRIO", "ENTIDADES"]:
                continue
            municipios[nome_limpo] = int(pagina)

        return municipios

    def encontrar_paginas_municipio(self, sumario: dict, nome_municipio: str) -> Optional[Tuple[int, int]]:
        """Encontra as páginas inicial e final de um município no sumário."""
        # Normaliza nome para busca
        nome_busca = nome_municipio.lower().strip()

        # Ordena municípios por página
        municipios_ordenados = sorted(sumario.items(), key=lambda x: x[1])

        for i, (nome, pag_inicio) in enumerate(municipios_ordenados):
            if nome_busca in nome.lower() or nome.lower() in nome_busca:
                # Página final = página do próximo município - 1
                if i < len(municipios_ordenados) - 1:
                    pag_fim = municipios_ordenados[i + 1][1] - 1
                else:
                    pag_fim = pag_inicio + 50  # Último município, estima 50 páginas
                return (pag_inicio, pag_fim)

        return None

    def extrair_paginas(self, pdf_path: Path, pag_inicio: int, pag_fim: int, output_path: Path) -> Optional[Path]:
        """Extrai páginas de um PDF preservando a estrutura (tags).

        Usa qpdf se disponível (preserva Tagged PDF), senão usa pypdf.
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Tenta usar qpdf primeiro (preserva estrutura/tags)
        if shutil.which("qpdf"):
            return self._extrair_com_qpdf(pdf_path, pag_inicio, pag_fim, output_path)

        # Fallback: pypdf (não preserva tags)
        if PYPDF_AVAILABLE:
            self.log("[AVISO] qpdf não encontrado, usando pypdf (tags serão perdidas)")
            return self._extrair_com_pypdf(pdf_path, pag_inicio, pag_fim, output_path)

        self.log("[ERRO] Nenhuma ferramenta de extração disponível (instale qpdf ou pypdf)")
        return None

    def _extrair_com_qpdf(self, pdf_path: Path, pag_inicio: int, pag_fim: int, output_path: Path) -> Optional[Path]:
        """Extrai páginas usando qpdf (preserva estrutura/tags do PDF)."""
        self.log(f"Extraindo páginas {pag_inicio}-{pag_fim} (qpdf)...", end=" ")

        try:
            result = subprocess.run(
                ["qpdf", str(pdf_path), "--pages", ".", f"{pag_inicio}-{pag_fim}", "--", str(output_path)],
                capture_output=True,
                text=True,
                timeout=120
            )

            if result.returncode != 0:
                self.log(f"ERRO: {result.stderr}")
                return None

            num_paginas = pag_fim - pag_inicio + 1
            size_mb = output_path.stat().st_size / (1024 * 1024)
            self.log(f"OK ({num_paginas} páginas, {size_mb:.1f} MB)")
            return output_path

        except subprocess.TimeoutExpired:
            self.log("ERRO: timeout")
            return None
        except Exception as e:
            self.log(f"ERRO: {e}")
            return None

    def _extrair_com_pypdf(self, pdf_path: Path, pag_inicio: int, pag_fim: int, output_path: Path) -> Optional[Path]:
        """Extrai páginas usando pypdf (não preserva estrutura/tags)."""
        reader = PdfReader(str(pdf_path))
        writer = PdfWriter()

        # Ajusta para índice base 0
        start_idx = pag_inicio - 1
        end_idx = min(pag_fim, len(reader.pages))

        self.log(f"Extraindo páginas {pag_inicio}-{pag_fim} (pypdf)...", end=" ")

        for i in range(start_idx, end_idx):
            writer.add_page(reader.pages[i])

        with open(output_path, "wb") as f:
            writer.write(f)

        size_mb = output_path.stat().st_size / (1024 * 1024)
        self.log(f"OK ({end_idx - start_idx} páginas, {size_mb:.1f} MB)")

        return output_path

    def baixar(self, cod_municipio: int, data: datetime, nome_municipio: str = "") -> dict:
        """Baixa o diário oficial de um município extraindo da edição assinada."""

        if not PYPDF_AVAILABLE:
            self.log("[ERRO] pypdf não instalado. Execute: pip install pypdf")
            return {"success": False, "error": "pypdf não instalado"}

        nome_mun = nome_municipio or self.get_nome_municipio(cod_municipio)
        data_str = data.strftime("%Y-%m-%d")

        # 1. Obtém URL da edição assinada
        url_edicao = self.obter_url_edicao_assinada(data)
        if not url_edicao:
            return {"success": False, "error": "Edição não encontrada para esta data"}

        # 2. Baixa a edição (com cache)
        pdf_edicao = self.baixar_edicao_assinada(url_edicao, data)
        if not pdf_edicao:
            return {"success": False, "error": "Falha ao baixar edição"}

        # 3. Extrai sumário
        self.log("Analisando sumário...", end=" ")
        sumario = self.extrair_sumario(pdf_edicao)
        if not sumario:
            self.log("ERRO")
            return {"success": False, "error": "Não foi possível extrair sumário"}
        self.log(f"OK ({len(sumario)} municípios)")

        # 4. Encontra páginas do município
        paginas = self.encontrar_paginas_municipio(sumario, nome_mun)
        if not paginas:
            self.log(f"[ERRO] Município '{nome_mun}' não encontrado na edição")
            return {"success": False, "error": f"Município não encontrado na edição"}

        pag_inicio, pag_fim = paginas
        self.log(f"Município: {nome_mun} (páginas {pag_inicio}-{pag_fim})")

        # 5. Extrai páginas
        nome_safe = re.sub(r'[<>:"/\\|?*]', '_', nome_mun)
        output_dir = self.output_dir / f"municipio_{cod_municipio}"
        output_path = output_dir / f"{nome_safe}_{data_str}.pdf"

        resultado = self.extrair_paginas(pdf_edicao, pag_inicio, pag_fim, output_path)

        if resultado:
            return {
                "success": True,
                "pdf": str(resultado),
                "paginas": f"{pag_inicio}-{pag_fim}",
                "total_paginas": pag_fim - pag_inicio + 1,
            }
        else:
            return {"success": False, "error": "Falha ao extrair páginas"}


def main():
    parser = argparse.ArgumentParser(
        description="Baixa diário oficial de município do DOM/SC (edição assinada)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  python domsc_downloader.py --municipio "Penha" --data 2025-11-24
  python domsc_downloader.py --codigo 136 --data 2025-11-24
  python domsc_downloader.py --listar-municipios
        """
    )

    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("-m", "--municipio", help="Nome do município")
    grupo.add_argument("-c", "--codigo", type=int, help="Código do município")

    parser.add_argument("-d", "--data", help="Data (YYYY-MM-DD). Padrão: hoje")
    parser.add_argument("-o", "--output", default="downloads", help="Diretório de saída")
    parser.add_argument("-q", "--quiet", action="store_true", help="Modo silencioso")
    parser.add_argument("--listar-municipios", action="store_true", help="Lista municípios conhecidos")

    args = parser.parse_args()

    if args.listar_municipios:
        print("\nMunicípios conhecidos:")
        print("-" * 35)
        unicos = {}
        for nome, codigo in MUNICIPIOS.items():
            if codigo not in unicos:
                unicos[codigo] = nome
        for codigo, nome in sorted(unicos.items(), key=lambda x: x[1]):
            print(f"  {nome.title():25} {codigo}")
        print("\nMais em: https://diariomunicipal.sc.gov.br")
        return

    if not args.municipio and not args.codigo:
        parser.error("Informe --municipio ou --codigo")

    downloader = DOMSCDownloader(output_dir=args.output, verbose=not args.quiet)

    if args.codigo:
        cod_municipio = args.codigo
        nome_municipio = downloader.get_nome_municipio(args.codigo)
    else:
        cod_municipio = downloader.get_codigo_municipio(args.municipio)
        nome_municipio = args.municipio
        if not cod_municipio:
            print(f"Município '{args.municipio}' não encontrado.")
            print("Use --listar-municipios ou --codigo")
            sys.exit(1)

    if args.data:
        try:
            data = datetime.strptime(args.data, "%Y-%m-%d")
        except ValueError:
            print("Data inválida. Use formato YYYY-MM-DD")
            sys.exit(1)
    else:
        data = datetime.now()

    print("=" * 50)
    print("DOM/SC Downloader")
    print("=" * 50)
    print(f"Município: {nome_municipio}")
    print(f"Data: {data.strftime('%d/%m/%Y')}")
    print("=" * 50)

    resultado = downloader.baixar(cod_municipio, data, nome_municipio)

    print("\n" + "=" * 50)
    print("RESULTADO")
    print("=" * 50)
    if resultado.get("success"):
        print(f"PDF gerado: {resultado['pdf']}")
        print(f"Páginas: {resultado['paginas']} ({resultado['total_paginas']} páginas)")
    else:
        print(f"Erro: {resultado.get('error', 'Desconhecido')}")
    print("=" * 50)


if __name__ == "__main__":
    main()
