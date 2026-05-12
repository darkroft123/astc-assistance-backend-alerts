# minio_simulado.py
from pathlib import Path

class MinioSimulado:
    def __init__(self):
        self.dir = Path("imagenes_recibidas")
        self.dir.mkdir(exist_ok=True)

    def subir(self, nombre: str, bytes_data: bytes):
        ruta = self.dir / nombre
        ruta.write_bytes(bytes_data)
        print(f"✅ Guardado en bucket simulado: {ruta}")
        return nombre

    def get_path(self, nombre: str):
        ruta = self.dir / nombre
        return str(ruta) if ruta.exists() else None

minio = MinioSimulado()