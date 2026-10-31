# worker.py
import json
import cv2
import os
import traceback
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from minio_simulado import minio
from image_processor import comprimir_imagen

# === UniFace ===
from uniface import RetinaFace, ArcFace, MiniFASNet, compute_similarity

LIMA_TZ = ZoneInfo("America/Lima")

# Cargar modelos
try:
    detector = RetinaFace()
    recognizer = ArcFace()
    spoofer = MiniFASNet()
    print("✅ Modelos UniFace cargados correctamente")
except Exception as e:
    print(f"❌ Error cargando modelos: {e}")
    detector = recognizer = spoofer = None


def _ensure_models_loaded():
    global detector, recognizer, spoofer
    if detector is None:
        try:
            detector = RetinaFace()
            recognizer = ArcFace()
            spoofer = MiniFASNet()
            print("✅ Modelos UniFace cargados correctamente (lazy init)")
        except Exception as e:
            print(f"❌ Error cargando modelos en lazy init: {e}")
    return detector is not None


def procesar_imagen(
    nombre_archivo: str,
    id_empleado: str = "foto1",
    work_start_time: str = None,
    grace_minutes: int = 0,
    check_in_time: str = None,
):
    if not _ensure_models_loaded():
        return {"error": "No fue posible completar la verificación automática de la fotografía. Se sugiere revisión manual."}

    ruta = minio.get_path(nombre_archivo)
    if not ruta:
        return {"error": "No se encontró la fotografía adjunta para completar la validación."}

    print(
        f"🔍 Procesando: {nombre_archivo} | empleado={id_empleado} | schedule={work_start_time} grace={grace_minutes}min"
    )

    # 1. COMPRESIÓN
    datos_comprimidos, _ = comprimir_imagen(ruta, calidad=75, max_ancho=800)

    ruta_a_usar = ruta
    ruta_comprimida = None
    if datos_comprimidos:
        ruta_comprimida = f"imagenes_recibidas/comprimida_{nombre_archivo}"
        with open(ruta_comprimida, "wb") as f:
            f.write(datos_comprimidos)
        ruta_a_usar = ruta_comprimida
        print("   → Imagen optimizada para inferencia")

    try:
        # 2. ANÁLISIS FACIAL + HORARIO
        resultado = analizar_antifraude_y_verificacion(
            ruta_a_usar,
            id_empleado,
            work_start_time,
            grace_minutes,
            check_in_time,
        )

        print("\n=== RESULTADO FINAL ===")
        print(json.dumps(resultado, indent=2, ensure_ascii=False))

        # Guardar resultado
        try:
            os.makedirs("resultados", exist_ok=True)
            with open(
                f"resultados/{nombre_archivo}.json", "w", encoding="utf-8"
            ) as f:
                json.dump(resultado, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

        return resultado
    finally:
        if ruta_comprimida and os.path.exists(ruta_comprimida):
            try:
                os.remove(ruta_comprimida)
            except Exception:
                pass


def analizar_antifraude_y_verificacion(
    ruta_recibida: str,
    id_empleado: str,
    work_start_time: str = None,
    grace_minutes: int = 0,
    check_in_time: str = None,
):
    ruta_registrada = f"empleados/{id_empleado}.jpg"
    info_horario = obtener_info_horario(work_start_time, grace_minutes, check_in_time)

    try:
        # ====================== ANÁLISIS FACIAL ======================
        img = cv2.imread(ruta_recibida)
        if img is None:
            return {"error": "La imagen adjunta no pudo ser procesada correctamente. Se recomienda verificar el registro."}

        faces = detector.detect(img)
        if not faces:
            print(f"⚠️ [Alerts] No se detectó ningún rostro en la imagen de {id_empleado}")
            return {
                "posible_fraude": True,
                "is_real": False,
                "coincide_con_registro": False,
                "similaridad": 0.0,
                "score_real": 0.0,
                "evidencias": [
                    "No se logró identificar un rostro visible en la fotografía registrada. Se recomienda revisar la marcación del colaborador."
                ],
                "autorizado": False,
                **info_horario,
                "deberia_crear_alerta": True,
                "tipo_alerta": "ROSTRO_NO_DETECTADO",
                "timestamp": datetime.now(LIMA_TZ).isoformat(),
            }

        # Seleccionar el rostro principal con mayor confianza de detección
        face = max(faces, key=lambda f: float(getattr(f, "det_score", 0.0)))

        # Anti-Fraude / Confianza biométrica (reutilizando faces ya detectados)
        spoof_output = spoofer.predict(img, face.bbox, faces=faces)
        if isinstance(spoof_output, tuple):
            label_idx, score_real = spoof_output
            is_real = label_idx == 1
        else:
            is_real = getattr(spoof_output, "is_real", False)
            score_real = getattr(
                spoof_output,
                "score",
                getattr(
                    spoof_output,
                    "real_score",
                    getattr(spoof_output, "confidence", 0.0),
                ),
            )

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
                    emb_recibida = recognizer.get_normalized_embedding(
                        img, face.landmarks, face=face
                    )
                    emb_registrada = recognizer.get_normalized_embedding(
                        img_reg, faces_reg[0].landmarks, face=faces_reg[0]
                    )
                    similarity = compute_similarity(
                        emb_recibida, emb_registrada, normalized=True
                    )
                    coincide = similarity >= umbral

        posible_fraude_facial = (not is_real) or (has_reference_photo and not coincide)

        evidencias = []
        if not is_real:
            evidencias.append(
                "La fotografía capturada requiere validación manual por baja nitidez o inconsistencia en la captura facial."
            )
        if has_reference_photo and not coincide:
            evidencias.append(
                "La imagen registrada presenta diferencias respecto al perfil del colaborador. Se sugiere revisión por el responsable."
            )
        elif not has_reference_photo:
            print(
                f"✅ [Alerts] Rostro válido detectado para {id_empleado} (score={score_real:.2f})."
            )

        # Determinar tipo de alerta únicamente cuando existe anomalía biométrica real
        if not posible_fraude_facial:
            tipo_alerta = "OK"
        elif has_reference_photo and not coincide:
            tipo_alerta = "FACE_MISMATCH"
        else:
            tipo_alerta = "FACE_FRAUD"

        autorizado = not posible_fraude_facial

        return {
            "posible_fraude": posible_fraude_facial,
            "is_real": bool(is_real),
            "coincide_con_registro": bool(coincide),
            "similaridad": float(similarity),
            "umbral_usado": umbral,
            "score_real": float(score_real),
            "evidencias": evidencias,
            "autorizado": autorizado,
            # Información de horario (informativa, la tardanza ya la gestiona assistance-service)
            **info_horario,
            # Crear alerta solo si hay anomalía biométrica/facial
            "deberia_crear_alerta": posible_fraude_facial,
            "tipo_alerta": tipo_alerta,
            "timestamp": datetime.now(LIMA_TZ).isoformat(),
        }

    except Exception as e:
        traceback.print_exc()
        return {
            "posible_fraude": True,
            "error": "No fue posible completar la verificación automática de la fotografía. Se sugiere revisión manual.",
            "evidencias": ["No fue posible completar la verificación automática de la fotografía. Se sugiere revisión manual."],
            "autorizado": False,
            **info_horario,
            "deberia_crear_alerta": True,
            "tipo_alerta": "ANALYSIS_ERROR",
        }


def obtener_info_horario(
    work_start_time: str = None, grace_minutes: int = 0, check_in_time: str = None
):
    """Evalúa asistencia contra el horario efectivo en hora de Perú (America/Lima)."""
    ahora = datetime.now(LIMA_TZ)
    hora_actual_str = ahora.strftime("%H:%M:%S")
    fecha_actual_str = ahora.strftime("%Y-%m-%d")

    now_time = ahora.time()
    if check_in_time:
        try:
            parts = check_in_time.strip().split(":")
            ch = int(parts[0])
            cm = int(parts[1]) if len(parts) > 1 else 0
            cs = int(float(parts[2])) if len(parts) > 2 else 0
            now_time = time(ch, cm, cs)
            hora_actual_str = now_time.strftime("%H:%M:%S")
        except Exception:
            pass

    if work_start_time is None:
        return {
            "hora_actual": hora_actual_str,
            "fecha_actual": fecha_actual_str,
            "horario_correcto": True,
            "work_start_time": None,
            "grace_minutes": 0,
            "deadline": None,
            "mensaje_horario": "Horario no definido — se acepta cualquier check-in",
        }

    try:
        parts = work_start_time.strip().split(":")
        h = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 else 0
        s = int(parts[2]) if len(parts) > 2 else 0
        deadline = time(h, m, s)
    except Exception:
        return {
            "hora_actual": hora_actual_str,
            "fecha_actual": fecha_actual_str,
            "horario_correcto": True,
            "work_start_time": work_start_time,
            "grace_minutes": grace_minutes,
            "deadline": None,
            "mensaje_horario": "Error al procesar horario — se acepta check-in",
        }

    grace = grace_minutes if grace_minutes and grace_minutes > 0 else 0
    deadline_with_grace = (
        datetime.combine(ahora.date(), deadline) + timedelta(minutes=grace)
    ).time()

    horario_correcto = now_time <= deadline_with_grace

    mensaje = (
        f"Check-in {hora_actual_str} | "
        f"Entrada {deadline.strftime('%H:%M')} + {grace}min gracia = límite {deadline_with_grace.strftime('%H:%M')} | "
        + ("DENTRO del horario" if horario_correcto else "FUERA de horario (TARDE)")
    )

    return {
        "hora_actual": hora_actual_str,
        "fecha_actual": fecha_actual_str,
        "horario_correcto": horario_correcto,
        "work_start_time": work_start_time,
        "grace_minutes": grace,
        "deadline": deadline_with_grace.strftime("%H:%M"),
        "mensaje_horario": mensaje,
    }
