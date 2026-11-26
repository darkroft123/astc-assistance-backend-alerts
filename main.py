# main.py
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional
import shutil
import os
import ipaddress
from urllib.parse import urlparse
import requests
from worker import procesar_imagen

def is_safe_photo_url(url: str) -> bool:
    """Validate photo URL to mitigate SSRF vulnerabilities."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        host = parsed.hostname
        if not host:
            return False
        # Disallow localhost, loopback and cloud metadata service
        if host.lower() in ("localhost", "127.0.0.1", "::1", "169.254.169.254", "0.0.0.0"):
            return False
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_loopback or ip.is_link_local or ip.is_multicast:
                return False
        except ValueError:
            # host is a valid domain name
            pass
        return True
    except Exception:
        return False

app = FastAPI(title="Assistance Backend - Anti-Fraude")


class AnalyzeAttendanceRequest(BaseModel):
    attendanceId: str
    userId: str
    projectId: str
    date: Optional[str] = None
    checkIn: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    photoUrl: Optional[str] = None
    projectLatitude: Optional[float] = None
    projectLongitude: Optional[float] = None
    projectRadius: Optional[float] = None
    workStartTime: Optional[str] = None
    workEndTime: Optional[str] = None
    graceMinutes: Optional[int] = None


@app.get("/")
async def root():
    return {"message": "Backend de Asistencia con Anti-Fraude activo"}


@app.post("/procesar-asistencia/")
async def procesar_asistencia(
    file: UploadFile = File(...),
    id_empleado: str = Form("foto1")
):
    temp_path = None
    try:
        os.makedirs("imagenes_recibidas", exist_ok=True)
        os.makedirs("resultados", exist_ok=True)

        temp_path = f"imagenes_recibidas/{file.filename}"

        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        print(f"Imagen recibida: {file.filename} | Empleado: {id_empleado}")

        resultado = procesar_imagen(
            nombre_archivo=file.filename,
            id_empleado=id_empleado,
            work_start_time=None,
            grace_minutes=0
        )

        return JSONResponse(content=resultado)

    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass


@app.post("/api/analyze-attendance")
async def analyze_attendance(req: AnalyzeAttendanceRequest):
    temp_path = None
    try:
        print(f"[ALERTS] Request received | attendanceId={req.attendanceId} | userId={req.userId} | projectId={req.projectId}")

        os.makedirs("imagenes_recibidas", exist_ok=True)
        os.makedirs("resultados", exist_ok=True)

        photo_url = req.photoUrl
        if not photo_url:
            print("[ALERTS] ALERT_TRIGGER_CHECK | result=NO_PHOTO | severity=LOW")
            return JSONResponse(content={
                "alert": False,
                "type": "NO_PHOTO",
                "severity": "LOW",
                "message": "La asistencia fue registrada sin adjuntar fotografía de respaldo."
            })

        filename = f"attendance_{req.attendanceId}.jpg"
        temp_path = f"imagenes_recibidas/{filename}"
        print(f"[ALERTS] Downloading photo from {photo_url}")

        if not is_safe_photo_url(photo_url):
            print(f"[ALERTS] Blocked unsafe photo URL (SSRF guard): {photo_url}")
            return JSONResponse(status_code=400, content={
                "alert": True,
                "type": "INVALID_PHOTO_URL",
                "severity": "HIGH",
                "message": "La URL de la fotografía no es válida o representa un riesgo de seguridad."
            })

        try:
            resp = requests.get(photo_url, timeout=30)
            resp.raise_for_status()
            with open(temp_path, "wb") as f:
                f.write(resp.content)
            print(f"[ALERTS] Photo downloaded | size={len(resp.content)} bytes")
        except Exception as e:
            print(f"[ALERTS] Photo download failed | error={e}")
            print(f"[ALERTS] ALERT_TRIGGER_CHECK | result=PHOTO_DOWNLOAD_FAILED | severity=HIGH")
            return JSONResponse(content={
                "alert": True,
                "type": "PHOTO_DOWNLOAD_FAILED",
                "severity": "HIGH",
                "message": "No fue posible recuperar la fotografía adjunta para su validación automática. Se recomienda revisión manual."
            })

        print(f"[ALERTS] Processing image | file={filename} | userId={req.userId} | schedule={req.workStartTime} grace={req.graceMinutes}")
        resultado = procesar_imagen(
            nombre_archivo=filename,
            id_empleado=req.userId,
            work_start_time=req.workStartTime,
            grace_minutes=req.graceMinutes or 0,
            check_in_time=req.checkIn,
        )

        if "error" in resultado:
            print(f"[ALERTS] Analysis error | error={resultado['error']}")
            print(f"[ALERTS] ALERT_TRIGGER_CHECK | result=ANALYSIS_ERROR | severity=HIGH")
            return JSONResponse(content={
                "alert": True,
                "type": "ANALYSIS_ERROR",
                "severity": "HIGH",
                "message": "No fue posible completar la verificación automática de la fotografía. Se sugiere revisión manual."
            })

        deberia_crear_alerta = bool(resultado.get("deberia_crear_alerta", False))
        tipo_alerta = resultado.get("tipo_alerta", "OK" if not deberia_crear_alerta else "FACE_FRAUD")

        if deberia_crear_alerta:
            if tipo_alerta in ("SUPLANTACION_IDENTIDAD", "FACE_MISMATCH") or not resultado.get("coincide_con_registro", True):
                severity = "CRITICAL"
            else:
                severity = "HIGH"
        else:
            severity = "LOW"

        evidencias = resultado.get("evidencias", [])
        mensaje = (
            "; ".join(evidencias)
            if evidencias
            else "Verificación facial completada correctamente."
        )

        print(f"[ALERTS] Analysis complete | fraud={resultado.get('posible_fraude', False)} | alert={deberia_crear_alerta} | type={tipo_alerta} | severity={severity}")
        print(f"[ALERTS] ALERT_TRIGGER_CHECK | result={tipo_alerta} | severity={severity}")

        return JSONResponse(content={
            "alert": deberia_crear_alerta,
            "type": tipo_alerta,
            "severity": severity,
            "message": mensaje
        })

    except Exception as e:
        print(f"[ALERTS] Unexpected error: {e}")
        return JSONResponse(status_code=500, content={
            "alert": True,
            "type": "INTERNAL_ERROR",
            "severity": "HIGH",
            "message": "No fue posible completar la verificación automática del registro. Por favor valide la asistencia manualmente."
        })

    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass


if __name__ == "__main__":
    import uvicorn
    print("Iniciando servidor en http://127.0.0.1:8000")
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8000,
        reload=True
    )
