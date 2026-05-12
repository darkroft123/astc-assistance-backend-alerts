# main.py
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import JSONResponse
import shutil
import os
from worker import procesar_imagen

app = FastAPI(title="Assistance Backend - Anti-Fraude")

@app.get("/")
async def root():
    return {"message": "✅ Backend de Asistencia con Anti-Fraude activo"}

@app.post("/procesar-asistencia/")
async def procesar_asistencia(
    file: UploadFile = File(...),
    id_empleado: str = Form("foto1")
):
    temp_path = None
    try:
        # Crear carpeta si no existe
        os.makedirs("imagenes_recibidas", exist_ok=True)
        os.makedirs("resultados", exist_ok=True)

        temp_path = f"imagenes_recibidas/{file.filename}"
        
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        print(f"📸 Imagen recibida: {file.filename} | Empleado: {id_empleado}")

        # Procesar con anti-fraude y verificación
        resultado = procesar_imagen(
            nombre_archivo=file.filename,
            id_empleado=id_empleado
        )

        return JSONResponse(content=resultado)

    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})
    
    finally:
        # Limpiar archivo temporal
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except:
                pass


# ==================== INICIO DEL SERVIDOR ====================
if __name__ == "__main__":
    import uvicorn
    print("🚀 Iniciando servidor en http://127.0.0.1:8000")
    uvicorn.run(
        "main:app", 
        host="127.0.0.1", 
        port=8000, 
        reload=True
    )