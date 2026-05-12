# Sistema de Control de Asistencia con IA (Backend Python)

## Objetivo
Recibir fotos de empleados (cámara), analizar si están **trabajando** (oficina o home office) y generar un resultado JSON.

## Requisitos del Jefe (cumplidos)
- Imagen se sube a un **bucket** (MinIO).
- Procesamiento mediante **worker**.
- Resultado se devuelve en **JSON estructurado**.
- Todo **hardcoded** (sin base de datos).
- Al inicio usar **API REST**, luego cambiar a colas.
- Guardar resultado en carpeta (por ahora, sin app).

## Arquitectura Actual
