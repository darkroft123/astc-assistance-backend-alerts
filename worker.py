# worker.py
import json
import cv2
import os
import traceback
from datetime import datetime
from minio_simulado import minio
from image_processor import comprimir_imagen

# === UniFace ===
# from uniface import RetinaFace, ArcFace, MiniFASNet, compute_similarity

# Cargar modelos
try:
    detector = RetinaFace()
    recognizer = ArcFace()
    spoofer = MiniFASNet()
    print("✅ Modelos UniFace cargados correctamente")
except Exception as e:
    print(f"❌ Error cargando modelos: {e}")
    detector = recognizer = spoofer = None


def procesar_imagen(nombre_archivo: str, id_empleado: str = "foto1"):
    if detector is None:
        return {"error": "Modelos de IA no se pudieron cargar"}

    ruta = minio.get_path(nombre_archivo)
    if not ruta:
        return {"error": "Imagen no encontrada en MinIO"}

    print(f"🔍 Procesando: {nombre_archivo}")

    # 1. COMPRESIÓN
    datos_comprimidos, _ = comprimir_imagen(ruta, calidad=65, max_ancho=800)
    
    ruta_a_usar = ruta
    if datos_comprimidos:
        ruta_comprimida = f"imagenes_recibidas/comprimida_{nombre_archivo}"
        with open(ruta_comprimida, "wb") as f:
            f.write(datos_comprimidos)
        ruta_a_usar = ruta_comprimida
        print("   → Imagen comprimida")

    # 2. ANÁLISIS FACIAL + HORARIO
    resultado = analizar_antifraude_y_verificacion(ruta_a_usar, id_empleado)

    print("\n=== RESULTADO FINAL ===")
    print(json.dumps(resultado, indent=2, ensure_ascii=False))

    # Guardar resultado
    try:
        os.makedirs("resultados", exist_ok=True)
        with open(f"resultados/{nombre_archivo}.json", "w", encoding="utf-8") as f:
            json.dump(resultado, f, indent=2, ensure_ascii=False)
    except:
        pass

    return resultado


def analizar_antifraude_y_verificacion(ruta_recibida: str, id_empleado: str):
    ruta_registrada = f"empleados/{id_empleado}.jpg"

    try:
        # ====================== ANÁLISIS FACIAL ======================
        img = cv2.imread(ruta_recibida)
        if img is None:
            return {"error": "No se pudo leer la imagen recibida"}

        faces = detector.detect(img)
        if not faces:
            return {
                "posible_fraude": True,
                "evidencias": ["No se detectó ninguna cara"],
                "autorizado": False,
                **obtener_info_horario()
            }

        face = faces[0]

        # Anti-Fraude
        spoof_output = spoofer.predict(img, face.bbox)
        if isinstance(spoof_output, tuple):
            label_idx, score_real = spoof_output
            is_real = label_idx == 1
        else:
            is_real = getattr(spoof_output, 'is_real', False)
            score_real = getattr(spoof_output, 'score', 
                       getattr(spoof_output, 'real_score', 
                       getattr(spoof_output, 'confidence', 0.0)))

        # Verificación 1:1
        img_reg = cv2.imread(ruta_registrada)
        if img_reg is None:
            return {"error": f"No se encontró foto registrada: {ruta_registrada}"}

        faces_reg = detector.detect(img_reg)
        if not faces_reg:
            return {"error": "No se detectó cara en la foto registrada"}

        emb_recibida = recognizer.get_normalized_embedding(img, face.landmarks)
        emb_registrada = recognizer.get_normalized_embedding(img_reg, faces_reg[0].landmarks)

        similarity = compute_similarity(emb_recibida, emb_registrada, normalized=True)
        umbral = 0.58
        coincide = similarity >= umbral

        posible_fraude_facial = (not is_real) or (not coincide)

        evidencias = []
        if not is_real:
            evidencias.append(f"⚠️ POSIBLE FRAUDE (score real: {score_real:.1%})")
        if not coincide:
            evidencias.append(f"❌ Cara no coincide (similaridad: {similarity:.3f})")

        # ====================== VERIFICACIÓN DE HORARIO ======================
        info_horario = obtener_info_horario()

        # Decisión final
        autorizado = (not posible_fraude_facial) and info_horario["horario_correcto"]

        return {
            "posible_fraude": posible_fraude_facial or not info_horario["horario_correcto"],
            "is_real": bool(is_real),
            "coincide_con_registro": bool(coincide),
            "similaridad": float(similarity),
            "umbral_usado": umbral,
            "score_real": float(score_real),
            "evidencias": evidencias,
            "autorizado": autorizado,
            
            # Información de horario
            **info_horario,
            
            # Información útil para crear alertas después
            "deberia_crear_alerta": posible_fraude_facial or not info_horario["horario_correcto"],
            "tipo_alerta": "FRAUDE_FACIAL" if posible_fraude_facial else "ASISTENCIA_TARDE",
            "timestamp": datetime.now().isoformat()
        }

    except Exception as e:
        traceback.print_exc()
        return {
            "posible_fraude": True,
            "error": str(e),
            "evidencias": ["Error interno en el análisis"],
            "autorizado": False,
            **obtener_info_horario()
        }


def obtener_info_horario():
    """Retorna información del horario actual"""
    ahora = datetime.now()
    hora_actual = ahora.hour
    minuto_actual = ahora.minute
    
    # Configurable: Cambia aquí el límite de hora
    hora_limite = 7   # 8:00 AM
    
    horario_correcto = hora_actual < hora_limite or (hora_actual == hora_limite and minuto_actual == 0)
    
    return {
        "hora_actual": ahora.strftime("%H:%M:%S"),
        "fecha_actual": ahora.strftime("%Y-%m-%d"),
        "horario_correcto": horario_correcto,
        "mensaje_horario": "Asistencia dentro del horario permitido" if horario_correcto 
                          else f"Asistencia fuera de horario (límite: {hora_limite}:00 AM)"
    }