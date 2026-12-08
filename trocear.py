"""
trocear.py - Paso 7: divide cada documento convertido en fragmentos con metadatos.

Lee los .json que genero ingesta.py y el inventario.csv, y escribe
datos/fragmentos.jsonl (una linea JSON por fragmento).

Uso:
    python trocear.py
"""
import csv
import json
from collections import Counter

from docling.chunking import HybridChunker
from docling_core.types.doc import DoclingDocument

import config


def crear_chunker():
    """HybridChunker trocea respetando la estructura (secciones, tablas, listas)
    y usando el mismo tokenizador que el modelo de embeddings."""
    try:
        from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
        from transformers import AutoTokenizer

        tokenizador = HuggingFaceTokenizer(
            tokenizer=AutoTokenizer.from_pretrained(config.MODELO_EMBEDDINGS),
            max_tokens=config.MAX_TOKENS_FRAGMENTO,
        )
        return HybridChunker(tokenizer=tokenizador, merge_peers=True)
    except ImportError:
        # Versiones antiguas de docling
        return HybridChunker(tokenizer=config.MODELO_EMBEDDINGS,
                             max_tokens=config.MAX_TOKENS_FRAGMENTO, merge_peers=True)


def cargar_inventario():
    """Devuelve {nombre_fichero_sin_extension: {codigo, titulo, revision, vigente, area}}."""
    if not config.INVENTARIO.exists():
        print(f"AVISO: no existe {config.INVENTARIO}; se usara el nombre del fichero como codigo.")
        return {}
    with open(config.INVENTARIO, encoding="utf-8-sig", newline="") as f:  # utf-8-sig: compatible con Excel
        return {fila["fichero"].strip(): fila for fila in csv.DictReader(f, delimiter=";")}


def paginas_de(chunk):
    """Paginas en las que aparece el fragmento (vacio en los .docx)."""
    paginas = sorted({prov.page_no for item in chunk.meta.doc_items for prov in item.prov})
    if not paginas:
        return ""
    return str(paginas[0]) if len(paginas) == 1 else f"{paginas[0]}-{paginas[-1]}"


def main():
    inventario = cargar_inventario()
    chunker = crear_chunker()
    config.FRAGMENTOS.parent.mkdir(parents=True, exist_ok=True)

    ficheros = sorted(config.CARPETA_CONVERTIDOS.rglob("*.json"))
    if not ficheros:
        print(f"No hay .json en {config.CARPETA_CONVERTIDOS}. Ejecuta antes ingesta.py")
        return

    total = 0
    por_documento = Counter()
    with open(config.FRAGMENTOS, "w", encoding="utf-8") as salida:
        for ruta in ficheros:
            nombre = ruta.stem
            datos = inventario.get(nombre)
            if datos is None:
                print(f"AVISO: {nombre} no esta en el inventario; uso el nombre como codigo.")
                datos = {"codigo": nombre, "titulo": nombre, "revision": "", "vigente": "si", "area": ""}
            if datos.get("vigente", "si").strip().lower() in ("no", "n", "0"):
                print(f"Se omite (no vigente): {nombre}")
                continue

            doc = DoclingDocument.load_from_json(ruta)
            for i, chunk in enumerate(chunker.chunk(dl_doc=doc)):
                fragmento = {
                    "id": f"{datos['codigo']}__{i:04d}",
                    # 'texto' incluye los titulos de seccion delante: mejora mucho la busqueda
                    "texto": chunker.contextualize(chunk=chunk),
                    "texto_original": chunk.text,
                    "documento": nombre,
                    "codigo": datos["codigo"],
                    "titulo": datos.get("titulo", ""),
                    "revision": datos.get("revision", ""),
                    "area": datos.get("area", ""),
                    "seccion": " > ".join(chunk.meta.headings or []),
                    "paginas": paginas_de(chunk),
                }
                salida.write(json.dumps(fragmento, ensure_ascii=False) + "\n")
                por_documento[nombre] += 1
                total += 1

    print("\nFragmentos por documento:")
    for nombre, n in sorted(por_documento.items()):
        print(f"  {n:4d}  {nombre}")
    print(f"\nTotal: {total} fragmentos guardados en {config.FRAGMENTOS}")


if __name__ == "__main__":
    main()
