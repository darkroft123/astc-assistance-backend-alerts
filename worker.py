# worker.py
import json
import cv2
import os
import traceback
from datetime import datetime, time, timedelta
from minio_simulado import minio
from image_processor import comprimir_imagen

# === UniFace ===
from uniface import RetinaFace, ArcFace, MiniFASNet, compute_similarity

# Cargar modelos
try:
    detector = RetinaFace()
    recognizer = ArcFace()
    spoofer = MiniFASNet()
    print("✅ Modelos UniFace cargados correctamente")
except Exception as e:
    print(f"❌ Error cargando modelos: {e}")
    detector = recognizer = spoofer = None


def procesar_imagen(nombre_archivo: str, id_empleado: str = "foto1",
                    work_start_time: str = None, grace_minutes: int = 0):
    if detector is None:
        return {"error": "Modelos de IA no se pudieron cargar"}

    ruta = minio.get_path(nombre_archivo)
    if not ruta:
        return {"error": "Imagen no encontrada en MinIO"}

    print(f"🔍 Procesando: {nombre_archivo} | schedule={work_start_time} grace={grace_minutes}min")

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
    resultado = analizar_antifraude_y_verificacion(
        ruta_a_usar, id_empleado, work_start_time, grace_minutes
    )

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


def analizar_antifraude_y_verificacion(ruta_recibida: str, id_empleado: str,
                                          work_start_time: str = None, grace_minutes: int = 0):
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
                **obtener_info_horario(work_start_time, grace_minutes)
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

        # Verificación 1:1 (Solo si el usuario tiene foto de referencia registrada)
        similarity = 1.0
        umbral = 0.58
        coincide = True
        has_reference_photo = False

        if os.path.exists(ruta_registrada):
            img_reg = cv2.imread(ruta_registrada)
            if img_reg is not None:
                faces_reg = detector.detect(img_reg)
                if faces_reg:
                    has_reference_photo = True
                    emb_recibida = recognizer.get_normalized_embedding(img, face.landmarks)
                    emb_registrada = recognizer.get_normalized_embedding(img_reg, faces_reg[0].landmarks)
                    similarity = compute_similarity(emb_recibida, emb_registrada, normalized=True)
                    coincide = similarity >= umbral

        posible_fraude_facial = (not is_real) or (has_reference_photo and not coincide)

        evidencias = []
        if not is_real:
            evidencias.append(f"POSIBLE FRAUDE (score real: {score_real:.1%})")
        if has_reference_photo and not coincide:
            evidencias.append(f"Cara no coincide (similaridad: {similarity:.3f})")
        elif not has_reference_photo:
            print(f"ℹ️ [Alerts] Usuario {id_empleado} sin foto de perfil registrada. Omitiendo comparacion 1:1 sin generar alerta.")

        # ====================== VERIFICACIÓN DE HORARIO ======================
        info_horario = obtener_info_horario(work_start_time, grace_minutes)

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
            **obtener_info_horario(work_start_time, grace_minutes)
        }


def obtener_info_horario(work_start_time: str = None, grace_minutes: int = 0):
    """Evalúa asistencia contra el horario efectivo (override o project default)."""
    ahora = datetime.now()
    hora_actual_str = ahora.strftime("%H:%M:%S")
    fecha_actual_str = ahora.strftime("%Y-%m-%d")

    if work_start_time is None:
        # Fallback: sin horario definido, se considera correcto
        print(f"[Schedule] No workStartTime provided. Defaulting to ON_TIME.")
        return {
            "hora_actual": hora_actual_str,
            "fecha_actual": fecha_actual_str,
            "horario_correcto": True,
            "work_start_time": None,
            "grace_minutes": 0,
            "deadline": None,
            "mensaje_horario": "Horario no definido — se acepta cualquier check-in"
        }

    try:
        parts = work_start_time.strip().split(":")
        h = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 else 0
        s = int(parts[2]) if len(parts) > 2 else 0
        deadline = time(h, m, s)
    except Exception:
        print(f"[Schedule] Error parsing workStartTime='{work_start_time}'. Defaulting to ON_TIME.")
        return {
            "hora_actual": hora_actual_str,
            "fecha_actual": fecha_actual_str,
            "horario_correcto": True,
            "work_start_time": work_start_time,
            "grace_minutes": grace_minutes,
            "deadline": None,
            "mensaje_horario": "Error al procesar horario — se acepta check-in"
        }

    grace = grace_minutes if grace_minutes and grace_minutes > 0 else 0
    now_time = ahora.time()
    deadline_with_grace = (datetime.combine(ahora.date(), deadline) + timedelta(minutes=grace)).time()

    horario_correcto = now_time <= deadline_with_grace

    mensaje = (
        f"Check-in {hora_actual_str} | "
        f"Entrada {deadline.strftime('%H:%M')} + {grace}min gracia = límite {deadline_with_grace.strftime('%H:%M')} | "
        + ("DENTRO del horario" if horario_correcto else "FUERA de horario (TARDE)")
    )

    print(f"[Schedule] workStartTime={work_start_time} graceMinutes={grace} "
          f"deadline={deadline_with_grace.strftime('%H:%M')} now={hora_actual_str} "
          f"result={'ON_TIME' if horario_correcto else 'LATE'}")

    return {
        "hora_actual": hora_actual_str,
        "fecha_actual": fecha_actual_str,
        "horario_correcto": horario_correcto,
        "work_start_time": work_start_time,
        "grace_minutes": grace,
        "deadline": deadline_with_grace.strftime("%H:%M"),
        "mensaje_horario": mensaje
    }