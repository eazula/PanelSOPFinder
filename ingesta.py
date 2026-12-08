"""
ingesta.py - Convierte los SOP (Word, PDF, PowerPoint y Excel) a Markdown y JSON con Docling.

Uso:
    python ingesta.py --entrada ./sops --salida ./convertidos
    python ingesta.py --entrada ./sops --salida ./convertidos --ocr     # si hay PDFs escaneados
    python ingesta.py --entrada ./sops --salida ./convertidos --forzar  # reconvertir todo

Por cada documento genera:
    <nombre>.md    -> texto legible, para revisar a ojo que la conversion es buena
    <nombre>.json  -> documento Docling completo (estructura, tablas, paginas),
                      que usaremos en el siguiente paso para trocear con metadatos
Y un manifiesto.csv con el resultado de cada fichero.

Los .xls antiguos no los lee Docling: se pasan antes a .xlsx en <salida>/_xls_a_xlsx/
con LibreOffice si esta instalado (conserva formato e imagenes) o, si no, con
xlrd + openpyxl (solo los valores de las celdas).
"""

import argparse
import csv
import logging
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

EXTENSIONES = {".pdf", ".docx", ".pptx", ".xlsx", ".xls"}
CARPETA_XLS = "_xls_a_xlsx"  # dentro de la carpeta de salida

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ingesta")


def crear_conversor(ocr: bool) -> DocumentConverter:
    """Configura Docling: deteccion de tablas siempre, OCR solo si se pide."""
    opciones_pdf = PdfPipelineOptions()
    opciones_pdf.do_table_structure = True      # clave en SOPs: parametros, tolerancias...
    opciones_pdf.table_structure_options.do_cell_matching = True
    opciones_pdf.do_ocr = ocr                   # mas lento; solo para PDFs escaneados

    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opciones_pdf)}
    )


def necesita_conversion(origen: Path, destino_json: Path, forzar: bool) -> bool:
    """Solo reconvierte si el original es mas reciente que la conversion previa."""
    if forzar or not destino_json.exists():
        return True
    return origen.stat().st_mtime > destino_json.stat().st_mtime


def buscar_libreoffice():
    """Ruta a soffice si LibreOffice esta instalado (en el PATH o en la ruta tipica de Windows)."""
    for candidato in ("soffice", r"C:\Program Files\LibreOffice\program\soffice.exe"):
        ruta = shutil.which(candidato)
        if ruta:
            return ruta
    return None


def xls_a_xlsx(origen: Path, destino: Path):
    """Convierte un .xls antiguo a .xlsx para que Docling pueda leerlo."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    soffice = buscar_libreoffice()
    if soffice:
        with tempfile.TemporaryDirectory() as temporal:
            subprocess.run([soffice, "--headless", "--convert-to", "xlsx", "--outdir", temporal,
                            str(origen)], check=True, capture_output=True, timeout=300)
            shutil.move(str(Path(temporal) / f"{origen.stem}.xlsx"), destino)
        return

    try:
        import xlrd
        from openpyxl import Workbook
    except ImportError:
        raise RuntimeError("Para leer .xls instala LibreOffice o 'pip install xlrd openpyxl'")

    log.warning("LibreOffice no encontrado: %s se convierte solo con los valores de las celdas",
                origen.name)
    libro_xls = xlrd.open_workbook(origen)
    libro = Workbook()
    libro.remove(libro.active)
    for hoja_xls in libro_xls.sheets():
        hoja = libro.create_sheet(hoja_xls.name[:31])
        for fila in range(hoja_xls.nrows):
            hoja.append(hoja_xls.row_values(fila))
    libro.save(destino)


def convertir_documento(conversor, origen: Path, carpeta_entrada: Path, carpeta_salida: Path):
    # Mantiene la estructura de subcarpetas (p. ej. por area o maquina)
    relativo = origen.relative_to(carpeta_entrada).with_suffix("")
    destino_md = carpeta_salida / relativo.with_suffix(".md")
    destino_json = carpeta_salida / relativo.with_suffix(".json")
    destino_md.parent.mkdir(parents=True, exist_ok=True)

    inicio = time.time()
    fuente = origen
    if origen.suffix.lower() == ".xls":
        fuente = carpeta_salida / CARPETA_XLS / relativo.with_suffix(".xlsx")
        xls_a_xlsx(origen, fuente)
    resultado = conversor.convert(fuente)
    doc = resultado.document

    doc.save_as_markdown(destino_md)
    doc.save_as_json(destino_json)

    try:
        paginas = doc.num_pages()
    except Exception:
        paginas = ""  # los .docx/.xlsx no siempre tienen paginas definidas

    return {
        "fichero": str(origen.relative_to(carpeta_entrada)),
        "estado": resultado.status.name,
        "paginas": paginas,
        "tablas": len(doc.tables),
        "caracteres": len(doc.export_to_markdown()),
        "segundos": round(time.time() - inicio, 1),
        "error": "",
    }


def main():
    parser = argparse.ArgumentParser(description="Convierte SOPs a Markdown/JSON con Docling")
    parser.add_argument("--entrada", required=True, type=Path, help="Carpeta con los SOP originales")
    parser.add_argument("--salida", required=True, type=Path, help="Carpeta para los ficheros convertidos")
    parser.add_argument("--ocr", action="store_true", help="Activar OCR para PDFs escaneados")
    parser.add_argument("--forzar", action="store_true", help="Reconvertir aunque no haya cambios")
    args = parser.parse_args()

    documentos = sorted(
        p for p in args.entrada.rglob("*")
        if p.suffix.lower() in EXTENSIONES and not p.name.startswith("~$")  # ignora temporales de Office
        and CARPETA_XLS not in p.parts  # por si la salida esta dentro de la entrada
    )
    antiguos = list(args.entrada.rglob("*.doc"))
    if antiguos:
        log.warning("%d ficheros .doc antiguos no soportados; conviertelos a .docx: %s",
                    len(antiguos), [p.name for p in antiguos])

    log.info("Encontrados %d documentos en %s", len(documentos), args.entrada)
    conversor = crear_conversor(args.ocr)
    args.salida.mkdir(parents=True, exist_ok=True)

    filas = []
    for origen in documentos:
        relativo = origen.relative_to(args.entrada).with_suffix("")
        destino_json = args.salida / relativo.with_suffix(".json")

        if not necesita_conversion(origen, destino_json, args.forzar):
            log.info("Sin cambios, se omite: %s", origen.name)
            continue

        log.info("Convirtiendo: %s", origen.name)
        try:
            fila = convertir_documento(conversor, origen, args.entrada, args.salida)
            if fila["caracteres"] < 200:
                log.warning("Muy poco texto en %s: puede ser un PDF escaneado (prueba --ocr)",
                            origen.name)
        except Exception as e:
            log.error("Error en %s: %s", origen.name, e)
            fila = {"fichero": str(origen.relative_to(args.entrada)), "estado": "ERROR",
                    "paginas": "", "tablas": "", "caracteres": "", "segundos": "", "error": str(e)}
        filas.append(fila)

    if filas:
        manifiesto = args.salida / "manifiesto.csv"
        with open(manifiesto, "w", newline="", encoding="utf-8") as f:
            escritor = csv.DictWriter(f, fieldnames=list(filas[0].keys()), delimiter=";")
            escritor.writeheader()
            escritor.writerows(filas)
        log.info("Manifiesto guardado en %s", manifiesto)

    ok = sum(1 for f in filas if f["estado"] == "SUCCESS")
    log.info("Terminado: %d convertidos correctamente, %d con incidencias", ok, len(filas) - ok)


if __name__ == "__main__":
    main()
