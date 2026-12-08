"""
config.py - Configuracion comun a todos los scripts.
Si cambias una ruta o un modelo, cambialo solo aqui.
"""
from pathlib import Path

# --- Carpetas y ficheros ---
CARPETA_SOPS = Path("sops")                  # originales Word/PDF
CARPETA_CONVERTIDOS = Path("convertidos")    # salida de ingesta.py (.md y .json)
INVENTARIO = Path("inventario.csv")          # codigo, revision, vigente... de cada SOP
PREGUNTAS_PRUEBA = Path("preguntas_prueba.csv")
FRAGMENTOS = Path("datos/fragmentos.jsonl")  # salida de trocear.py
CARPETA_INDICE = Path("datos/indice")        # base vectorial (Chroma)
COLECCION = "sops"

# --- Modelos (se descargan una vez de Hugging Face y luego funcionan en local) ---
MODELO_EMBEDDINGS = "BAAI/bge-m3"            # multilingue, funciona en CPU
MODELO_RERANKER = "BAAI/bge-reranker-v2-m3"  # reordena los candidatos (opcional)

# --- Parametros que ajustaras en el paso 13 ---
MAX_TOKENS_FRAGMENTO = 512   # tamano maximo de cada fragmento
CANDIDATOS = 20              # cuantos resultados trae cada tipo de busqueda
USAR_RERANKER = True
RESULTADOS = 5               # cuantos resultados se muestran al final
