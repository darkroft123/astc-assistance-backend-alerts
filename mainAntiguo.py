# main.py
from fastapi import FastAPI, UploadFile, File
from worker import procesar_imagen
from minio_simulado import minio
import json
from pathlib import Path

app = FastAPI(title="Asistencia IA - Backend")

@app.post("/analizar")
async def analizar(file: UploadFile = File(...)):
    contenido = await file.read()
    nombre = file.filename
    
    minio.subir(nombre, contenido)
    resultado = procesar_imagen(nombre)

    # Guardar resultado
    Path("resultados").mkdir(exist_ok=True)
    with open(f"resultados/{nombre}.json", "w", encoding="utf-8") as f:
        json.dump(resultado, f, indent=2, ensure_ascii=False)

    print("\n=== RESULTADO ===")
    print(json.dumps(resultado, indent=2, ensure_ascii=False))

    return resultado

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)