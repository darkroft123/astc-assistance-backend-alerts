# worker.py - Versión con Anti-Fraude + Compresión
import json
from config import PROMPT_ANALISIS
from minio_simulado import minio
from ollama import chat
from image_processor import comprimir_imagen

def procesar_imagen(nombre_archivo: str):
    ruta = minio.get_path(nombre_archivo)
    if not ruta:
        return {"error": "Imagen no encontrada"}

    print(f"🔍 Analizando: {nombre_archivo}")

    # === COMPRESIÓN + ANTI-FRAUDE ===
    datos_comprimidos, antifraude = comprimir_imagen(ruta, calidad=65, max_ancho=800)
    
    ruta_a_usar = ruta
    if datos_comprimidos:
        ruta_comprimida = f"imagenes_recibidas/comprimida_{nombre_archivo}"
        with open(ruta_comprimida, "wb") as f:
            f.write(datos_comprimidos)
        ruta_a_usar = ruta_comprimida
        print("   → Imagen comprimida")

    # Mostrar alertas anti-fraude
    if antifraude["posible_fraude"]:
        print("⚠️ POSIBLE FRAUDE DETECTADO:", antifraude["evidencias"])

    # Análisis con IA
    response = chat(
        model='llava',
        messages=[
            {'role': 'system', 'content': PROMPT_ANALISIS},
            {
                'role': 'user',
                'content': 'Analiza la imagen y responde SOLO con JSON.',
                'images': [ruta_a_usar]
            }
        ]
    )

    try:
        texto = response['message']['content'].strip()
        print("Respuesta cruda:", texto[:500] + "..." if len(texto) > 500 else texto)

        if texto.startswith("```json"): 
            texto = texto[7:-3].strip()
        elif texto.startswith("```"): 
            texto = texto[3:-3].strip()

        resultado = json.loads(texto)

        # Agregar información anti-fraude al resultado
        resultado["antifraude"] = antifraude

        print("\n=== RESULTADO FINAL ===")
        print(json.dumps(resultado, indent=2, ensure_ascii=False))
        return resultado

    except Exception as e:
        return {
            "error": "No se pudo procesar el JSON",
            "raw_response": texto[:800] if 'texto' in locals() else ""
        }