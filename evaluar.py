"""
evaluar.py - Pasos 12 y 13: mide si el buscador encuentra el SOP correcto.

Lee preguntas_prueba.csv (pregunta;sop_esperado;notas) y calcula:
  - Acierto@1: el SOP correcto sale el primero
  - Acierto@5: el SOP correcto sale entre los 5 primeros
Guarda el detalle en datos/resultados_evaluacion.csv.

Uso:
    python evaluar.py
    python evaluar.py --sin-reranker     # para comparar
"""
import argparse
import csv
from pathlib import Path

import config
from buscar import Buscador


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sin-reranker", action="store_true")
    args = parser.parse_args()

    with open(config.PREGUNTAS_PRUEBA, encoding="utf-8-sig", newline="") as f:
        preguntas = [p for p in csv.DictReader(f, delimiter=";") if p["pregunta"].strip()]

    buscador = Buscador(usar_reranker=not args.sin_reranker)

    filas, aciertos1, aciertos5 = [], 0, 0
    for p in preguntas:
        esperado = p["sop_esperado"].strip().upper()
        resultados = buscador.buscar(p["pregunta"], top=5)
        codigos = [r["codigo"].upper() for r in resultados]
        posicion = codigos.index(esperado) + 1 if esperado in codigos else None

        aciertos1 += posicion == 1
        aciertos5 += posicion is not None
        filas.append({
            "pregunta": p["pregunta"],
            "esperado": esperado,
            "posicion": posicion or "NO",
            "primer_resultado": f"{resultados[0]['codigo']} / {resultados[0]['seccion']}" if resultados else "",
        })

    total = len(preguntas)
    print(f"\nPreguntas: {total}")
    print(f"Acierto@1: {aciertos1}/{total} ({100 * aciertos1 / total:.0f}%)")
    print(f"Acierto@5: {aciertos5}/{total} ({100 * aciertos5 / total:.0f}%)")

    fallos = [f for f in filas if f["posicion"] != 1]
    if fallos:
        print("\nPreguntas donde el SOP correcto NO salio primero:")
        for f in fallos:
            print(f"  - [{f['posicion']}] {f['pregunta']}")
            print(f"      esperado {f['esperado']}, salio primero: {f['primer_resultado']}")

    salida = Path("datos/resultados_evaluacion.csv")
    salida.parent.mkdir(parents=True, exist_ok=True)
    with open(salida, "w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=list(filas[0].keys()), delimiter=";")
        escritor.writeheader()
        escritor.writerows(filas)
    print(f"\nDetalle guardado en {salida}")


if __name__ == "__main__":
    main()
