#!/usr/bin/env python3
"""
DOM/SC Downloader - Baixa atos do Diário Oficial dos Municípios de Santa Catarina

Baixa todos os atos de um município em uma data específica e gera um PDF consolidado.

Uso:
    python domsc_downloader.py --municipio "Penha"
    python domsc_downloader.py --municipio "Penha" --data 2025-12-16
    python domsc_downloader.py --codigo 136 --data 2025-12-16
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    print("Erro: Dependências não instaladas.")
    print("Execute: pip install requests beautifulsoup4")
    sys.exit(1)

try:
    from pypdf import PdfWriter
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

    def log(self, msg: str, end: str = "\n"):
        if self.verbose:
            print(msg, end=end, flush=True)

    def _verificar_libreoffice(self) -> bool:
        return shutil.which("libreoffice") is not None or shutil.which("soffice") is not None

    def converter_docx_para_pdf(self, docx_path: Path) -> Optional[Path]:
        if not self._verificar_libreoffice():
            return None

        libreoffice_cmd = shutil.which("libreoffice") or shutil.which("soffice")

        try:
            subprocess.run(
                [libreoffice_cmd, "--headless", "--convert-to", "pdf",
                 "--outdir", str(docx_path.parent), str(docx_path)],
                capture_output=True, timeout=120
            )
            pdf_path = docx_path.with_suffix(".pdf")
            return pdf_path if pdf_path.exists() else None
        except:
            return None

    def consolidar_pdfs(self, diretorio: Path, nome_saida: str) -> Optional[Path]:
        if not PYPDF_AVAILABLE:
            self.log("\n[ERRO] pypdf não instalado. Execute: pip install pypdf")
            return None

        self.log(f"\nConsolidando PDFs...")

        docx_files = list(diretorio.glob("*.docx")) + list(diretorio.glob("*.doc"))
        pdf_files = [p for p in diretorio.glob("*.pdf") if p.name != nome_saida]

        if docx_files and self._verificar_libreoffice():
            self.log(f"  Convertendo {len(docx_files)} DOCX para PDF...")
            for docx in docx_files:
                pdf_esperado = docx.with_suffix(".pdf")
                if pdf_esperado.exists():
                    if pdf_esperado not in pdf_files:
                        pdf_files.append(pdf_esperado)
                    continue
                self.log(f"    {docx.name}...", end=" ")
                pdf = self.converter_docx_para_pdf(docx)
                if pdf:
                    pdf_files.append(pdf)
                    self.log("OK")
                else:
                    self.log("FALHOU")

        if not pdf_files:
            self.log("  Nenhum PDF disponível.")
            return None

        pdf_files = sorted(pdf_files, key=lambda p: int(re.match(r"(\d+)", p.name).group(1)) if re.match(r"(\d+)", p.name) else 0)

        self.log(f"  Mesclando {len(pdf_files)} PDF(s)...")

        try:
            merger = PdfWriter()
            for pdf in pdf_files:
                try:
                    merger.append(str(pdf))
                except Exception as e:
                    self.log(f"    [WARN] {pdf.name}: {e}")

            output_path = diretorio / nome_saida
            with open(output_path, "wb") as f:
                merger.write(f)
            merger.close()

            tamanho_mb = output_path.stat().st_size / (1024 * 1024)
            self.log(f"  Gerado: {nome_saida} ({tamanho_mb:.1f} MB)")
            return output_path
        except Exception as e:
            self.log(f"  [ERRO] {e}")
            return None

    def get_codigo_municipio(self, nome: str) -> Optional[int]:
        if nome.isdigit():
            return int(nome)
        nome_lower = nome.lower().strip()
        return MUNICIPIOS.get(nome_lower)

    def descobrir_entidades(self, cod_municipio: int, data: datetime) -> dict:
        url = f"{BASE_URL}/?r=pesquisa/municipio&data={data.strftime('%Y-%m-%d')}&id={cod_municipio}"
        try:
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
        except:
            return {}

        soup = BeautifulSoup(response.text, "html.parser")
        entidades = {}
        for link in soup.find_all("a", href=re.compile(r"r=pesquisa/entidade.*id=\d+")):
            match = re.search(r"id=(\d+)", link.get("href", ""))
            if match:
                entidades[match.group(1)] = link.get_text(strip=True)
        return entidades

    def buscar_atos_entidade(self, id_entidade: str, data: datetime) -> list:
        atos = []
        pagina = 1
        data_str = data.strftime("%Y-%m-%d")

        while pagina <= 20:
            url = f"{BASE_URL}/?r=pesquisa/entidade&id={id_entidade}&data={data_str}"
            if pagina > 1:
                url += f"&AtoASolrDocument_page={pagina}"

            try:
                response = self.session.get(url, timeout=30)
                response.raise_for_status()
            except:
                break

            soup = BeautifulSoup(response.text, "html.parser")
            resultado_div = soup.find("div", class_="resultado-pesquisa")
            if not resultado_div:
                break

            encontrou = False
            for h4 in resultado_div.find_all("h4"):
                link = h4.find("a", href=re.compile(r"/atos/\d+"))
                if not link:
                    continue

                match = re.search(r"/atos/(\d+)", link.get("href", ""))
                if not match:
                    continue

                encontrou = True
                ato_id = match.group(1)
                titulo = link.get_text(strip=True)
                parent = h4.find_parent()

                url_download = None
                dl = parent.find("a", href=re.compile(r"autopublicacaoAssinado"))
                if dl:
                    url_download = dl.get("href")
                    if not url_download.startswith("http"):
                        url_download = f"{BASE_URL}{url_download}"

                if not url_download:
                    dl = parent.find("a", href=re.compile(r"/arquivosbd/"))
                    if dl:
                        url_download = dl.get("href")
                        if not url_download.startswith("http"):
                            url_download = f"{BASE_URL}{url_download}"

                if not url_download:
                    url_download = f"{BASE_URL}/?r=site/autopublicacaoAssinado&id={ato_id}"

                atos.append({"id": ato_id, "titulo": titulo, "url_download": url_download})

            if not encontrou:
                break

            paginacao = soup.find("div", class_="pagination")
            if paginacao:
                next_link = paginacao.find("li", class_="next")
                if next_link and "disabled" in next_link.get("class", []):
                    break
            else:
                break

            pagina += 1
            time.sleep(0.3)

        return atos

    def baixar_ato(self, url: str, output_path: Path) -> Optional[Path]:
        try:
            response = self.session.get(url, timeout=60, allow_redirects=True)
            response.raise_for_status()

            content_type = response.headers.get("Content-Type", "").lower()
            if "pdf" in content_type or response.content[:4] == b"%PDF":
                output_path = output_path.with_suffix(".pdf")
            elif "word" in content_type or "docx" in content_type:
                output_path = output_path.with_suffix(".docx")

            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "wb") as f:
                f.write(response.content)
            return output_path
        except:
            return None

    def baixar(self, cod_municipio: int, data: datetime, nome_municipio: str = "") -> dict:
        data_str = data.strftime("%Y-%m-%d")
        self.log(f"\nBaixando atos: {data.strftime('%d/%m/%Y')}")

        entidades = self.descobrir_entidades(cod_municipio, data)
        if not entidades:
            self.log("Nenhuma publicação encontrada.")
            return {"total": 0, "baixados": 0, "pdf_consolidado": None}

        self.log(f"Entidades: {len(entidades)}")

        data_dir = self.output_dir / f"municipio_{cod_municipio}" / data_str
        data_dir.mkdir(parents=True, exist_ok=True)

        todos_atos = []
        baixados = []

        for id_ent, nome_ent in entidades.items():
            self.log(f"\n  {nome_ent}:")
            atos = self.buscar_atos_entidade(id_ent, data)

            if not atos:
                self.log("    Nenhum ato.")
                continue

            self.log(f"    {len(atos)} ato(s)")

            for ato in atos:
                todos_atos.append(ato)
                titulo_safe = re.sub(r'[<>:"/\\|?*]', '_', ato["titulo"][:80]).strip()
                ext = ".docx" if ".docx" in ato["url_download"].lower() else ".pdf"
                filename = f"{ato['id']}_{titulo_safe}{ext}"
                output_path = data_dir / filename

                existing = list(data_dir.glob(f"{ato['id']}_*"))
                if existing:
                    self.log(f"    [SKIP] {ato['id']}")
                    baixados.append(str(existing[0]))
                    continue

                self.log(f"    [DOWN] {ato['id']}...", end=" ")
                result = self.baixar_ato(ato["url_download"], output_path)
                if result:
                    baixados.append(str(result))
                    self.log("OK")
                else:
                    self.log("ERRO")

                time.sleep(0.3)

        # Consolidar PDFs
        pdf_consolidado = None
        if baixados:
            nome_mun = nome_municipio or f"municipio_{cod_municipio}"
            nome_mun_safe = re.sub(r'[<>:"/\\|?*]', '_', nome_mun)
            nome_arquivo = f"{nome_mun_safe}_{data_str}.pdf"
            pdf_consolidado = self.consolidar_pdfs(data_dir, nome_arquivo)

        return {
            "total": len(todos_atos),
            "baixados": len(baixados),
            "diretorio": str(data_dir),
            "pdf_consolidado": str(pdf_consolidado) if pdf_consolidado else None,
        }


def main():
    parser = argparse.ArgumentParser(
        description="Baixa atos do DOM/SC e gera PDF consolidado",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  python domsc_downloader.py --municipio "Penha"
  python domsc_downloader.py --municipio "Penha" --data 2025-12-16
  python domsc_downloader.py --codigo 136 --data 2025-12-16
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
        nome_municipio = ""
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
    print(f"Município: {nome_municipio or cod_municipio}")
    print(f"Data: {data.strftime('%d/%m/%Y')}")
    print("=" * 50)

    resultado = downloader.baixar(cod_municipio, data, nome_municipio)

    print("\n" + "=" * 50)
    print("RESUMO")
    print("=" * 50)
    print(f"Atos encontrados: {resultado['total']}")
    print(f"Arquivos baixados: {resultado['baixados']}")
    if resultado.get('pdf_consolidado'):
        print(f"PDF consolidado: {resultado['pdf_consolidado']}")
    print("=" * 50)


if __name__ == "__main__":
    main()
