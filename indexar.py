"""
indexar.py - Pasos 8 y 9: calcula los embeddings y los guarda en Chroma.

El indice de palabras clave (BM25) no se guarda: con 50-70 documentos
se construye en un instante al arrancar el buscador (ver buscar.py).

Uso:
    python indexar.py
"""
import json

import chromadb
from sentence_transformers import SentenceTransformer

import config

CAMPOS_METADATOS = ["documento", "codigo", "titulo", "revision", "area", "seccion", "paginas"]


def cargar_fragmentos():
    with open(config.FRAGMENTOS, encoding="utf-8") as f:
        return [json.loads(linea) for linea in f if linea.strip()]


def main():
    fragmentos = cargar_fragmentos()
    print(f"{len(fragmentos)} fragmentos cargados")

    print(f"Cargando modelo {config.MODELO_EMBEDDINGS} (la primera vez se descarga, ~2 GB)...")
    modelo = SentenceTransformer(config.MODELO_EMBEDDINGS)

    textos = [f["texto"] for f in fragmentos]
    embeddings = modelo.encode(textos, batch_size=8, show_progress_bar=True,
                               normalize_embeddings=True)

    cliente = chromadb.PersistentClient(path=str(config.CARPETA_INDICE))
    try:
        cliente.delete_collection(config.COLECCION)  # reconstruimos desde cero cada vez
    except Exception:
        pass
    coleccion = cliente.create_collection(config.COLECCION, metadata={"hnsw:space": "cosine"})

    coleccion.add(
        ids=[f["id"] for f in fragmentos],
        embeddings=embeddings.tolist(),
        documents=textos,
        metadatas=[{c: str(f.get(c, "")) for c in CAMPOS_METADATOS} for f in fragmentos],
    )
    print(f"Indice guardado en {config.CARPETA_INDICE} ({coleccion.count()} fragmentos)")


if __name__ == "__main__":
    main()
