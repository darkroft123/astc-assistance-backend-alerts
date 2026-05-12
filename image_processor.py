# image_processor.py
import cv2
from PIL import Image
import io
import numpy as np

def analizar_imagen_antifraude(ruta: str):
    """Detecta posibles fraudes (foto de pantalla, reflejos, etc.)"""
    img = cv2.imread(ruta)
    if img is None:
        return {"valida": False, "razon": "No se pudo leer la imagen", "evidencias": []}

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150)
    edge_ratio = np.sum(edges > 0) / (img.shape[0] * img.shape[1])

    brightness = np.mean(gray)
    _, bright_areas = cv2.threshold(gray, 240, 255, cv2.THRESH_BINARY)
    bright_ratio = np.sum(bright_areas > 0) / (img.shape[0] * img.shape[1])

    resultado = {
        "valida": True,
        "posible_fraude": False,
        "evidencias": []
    }

    if edge_ratio > 0.12:
        resultado["posible_fraude"] = True
        resultado["evidencias"].append("Posible foto de pantalla (patrón moiré)")

    if bright_ratio > 0.08 or brightness > 200:
        resultado["posible_fraude"] = True
        resultado["evidencias"].append("Reflejos o brillo excesivo (foto de otra pantalla)")

    return resultado


def comprimir_imagen(ruta: str, calidad: int = 65, max_ancho: int = 800):
    antifraude = analizar_imagen_antifraude(ruta)
    
    img = cv2.imread(ruta)
    if img is None:
        return None, antifraude

    alto, ancho = img.shape[:2]
    if ancho > max_ancho:
        ratio = max_ancho / ancho
        nuevo_alto = int(alto * ratio)
        img = cv2.resize(img, (max_ancho, nuevo_alto), interpolation=cv2.INTER_AREA)

    pil_img = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    buffer = io.BytesIO()
    pil_img.save(buffer, format="JPEG", quality=calidad, optimize=True)

    return buffer.getvalue(), antifraude