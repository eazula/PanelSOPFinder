"""
buscar.py - Pasos 10 y 11: busqueda hibrida (semantica + palabras clave) y reranker.

Uso interactivo para probar:
    python buscar.py
    python buscar.py --sin-reranker
"""
import argparse
import json
import re
import unicodedata

import chromadb
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

import config

PALABRAS_VACIAS = {
    "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del", "al", "a", "en",
    "y", "o", "que", "se", "por", "para", "con", "sin", "su", "sus", "es", "son", "como",
    "cual", "cuales", "cuando", "donde", "hay", "hace", "hacen", "lo", "le", "me", "mi",
}


def tokenizar(texto):
    """Minusculas, sin tildes, y conserva codigos tipo SOP-012 o 4.5 como una sola palabra."""
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    palabras = re.findall(r"[a-z0-9]+(?:[-_./][a-z0-9]+)*", texto)
    return [p for p in palabras if p not in PALABRAS_VACIAS]


class Buscador:
    def __init__(self, usar_reranker=config.USAR_RERANKER):
        with open(config.FRAGMENTOS, encoding="utf-8") as f:
            lista = [json.loads(linea) for linea in f if linea.strip()]
        self.fragmentos = {frag["id"]: frag for frag in lista}
        self.ids = list(self.fragmentos)

        # Busqueda por palabras clave (BM25)
        self.bm25 = BM25Okapi([tokenizar(self.fragmentos[i]["texto"]) for i in self.ids])

        # Busqueda semantica (embeddings + Chroma)
        self.modelo = SentenceTransformer(config.MODELO_EMBEDDINGS)
        cliente = chromadb.PersistentClient(path=str(config.CARPETA_INDICE))
        self.coleccion = cliente.get_collection(config.COLECCION)

        # Reranker opcional
        self.reranker = CrossEncoder(config.MODELO_RERANKER, max_length=512) if usar_reranker else None

    def _semantica(self, consulta, n):
        embedding = self.modelo.encode([consulta], normalize_embeddings=True)
        n = min(n, self.coleccion.count())
        resultado = self.coleccion.query(query_embeddings=embedding.tolist(), n_results=n)
        return resultado["ids"][0]

    def _palabras_clave(self, consulta, n):
        tokens = tokenizar(consulta)
        if not tokens:
            return []
        puntos = self.bm25.get_scores(tokens)
        orden = sorted(range(len(self.ids)), key=lambda i: puntos[i], reverse=True)
        return [self.ids[i] for i in orden[:n] if puntos[i] > 0]

    @staticmethod
    def _fusionar(listas, k=60):
        """Reciprocal Rank Fusion: premia lo que sale arriba en cualquiera de las listas."""
        puntos = {}
        for lista in listas:
            for posicion, id_ in enumerate(lista):
                puntos[id_] = puntos.get(id_, 0) + 1 / (k + posicion + 1)
        return sorted(puntos, key=puntos.get, reverse=True)

    def buscar(self, consulta, top=config.RESULTADOS):
        n = config.CANDIDATOS
        candidatos = self._fusionar([self._semantica(consulta, n),
                                     self._palabras_clave(consulta, n)])[:n]
        if self.reranker and candidatos:
            pares = [(consulta, self.fragmentos[i]["texto"]) for i in candidatos]
            puntos = self.reranker.predict(pares)
            candidatos = [i for _, i in sorted(zip(puntos, candidatos), key=lambda x: x[0], reverse=True)]
        return [self.fragmentos[i] for i in candidatos[:top]]


def mostrar(resultados):
    for n, r in enumerate(resultados, 1):
        pagina = f", pag. {r['paginas']}" if r["paginas"] else ""
        print(f"\n[{n}] {r['codigo']} rev. {r['revision']} - {r['titulo']}{pagina}")
        if r["seccion"]:
            print(f"    Seccion: {r['seccion']}")
        extracto = r["texto_original"].replace("\n", " ")
        print(f"    {extracto[:300]}{'...' if len(extracto) > 300 else ''}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sin-reranker", action="store_true")
    args = parser.parse_args()

    print("Cargando modelos...")
    buscador = Buscador(usar_reranker=not args.sin_reranker)
    print("Listo. Escribe una pregunta (Enter vacio para salir).")
    while True:
        consulta = input("\n> ").strip()
        if not consulta:
            break
        mostrar(buscador.buscar(consulta))


if __name__ == "__main__":
    main()
