# Alerts Service (AI Anti-Fraude)

Servicio de inteligencia artificial para detección de fraude en asistencia y análisis de imágenes.

## Stack Tecnológico

- Python 3.11+
- FastAPI
- OpenCV (análisis de imágenes)
- InsightFace (reconocimiento facial)
- ONNX Runtime (inferencia de modelos)
- Pillow (procesamiento de imágenes)
- boto3 (cliente S3/MinIO)

## Descripción

El servicio de alertas es un microservicio de IA que analiza fotos de asistencia para detectar:

- **Fraude facial**:Persona no reconocida o imagen falsa
- **Detección de trabajo**: Verifica si la persona está frente a una computadora
- **Validación de horario**: Compara hora de registro con horario asignado
- **Anomalías de ubicación**: Valida ubicación GPS contra proyecto

**Puerto:** 8085 (mapeado desde 8080)

## Arquitectura

```
alerts-service/
├── main.py              # FastAPI app (endpoints)
├── worker.py            # Procesamiento de imágenes
├── config.py            # Configuración y prompts
├── image_processor.py   # Procesamiento con OpenCV
├── uniface.py           # Análisis facial
├── minio_simulado.py    # Cliente S3 simulado
└── Dockerfile
```

## Endpoints

### GET /

Health check del servicio.

**Response:**
```json
{
  "message": "Backend de Asistencia con Anti-Fraude activo"
}
```

### POST /procesar-asistencia/

Procesar imagen de asistencia (upload directo).

**Request:**
- `file`: Imagen (JPG/PNG)
- `id_empleado`: ID del empleado

**Response:**
```json
{
  "persona_reconocida": true,
  "nombre_detectado": "Juan Pérez",
  "esta_trabajando": true,
  "modalidad": "home_office",
  "confianza": 75,
  "evidencias_positivas": ["cara visible", "frente a computadora"],
  "evidencias_negativas": [],
  "razon_principal": "Persona reconocida trabajando en home office",
  "recomendacion": "Marcar asistencia"
}
```

### POST /api/analyze-attendance

Analizar asistencia con datos completos (endpoint principal).

**Request:**
```json
{
  "attendanceId": "uuid",
  "userId": "uuid",
  "projectId": "uuid",
  "date": "2026-01-15",
  "checkIn": "09:00",
  "latitude": -12.0464,
  "longitude": -77.0428,
  "photoUrl": "http://minio:9000/assistance/photo.jpg",
  "projectLatitude": -12.0464,
  "projectLongitude": -77.0428,
  "projectRadius": 100,
  "workStartTime": "09:00",
  "workEndTime": "18:00",
  "graceMinutes": 15
}
```

**Response:**
```json
{
  "alert": true,
  "type": "FACE_FRAUD",
  "severity": "CRITICAL",
  "message": "Persona no reconocida en la imagen"
}
```

## Tipos de Alertas

| Tipo | Severidad | Descripción |
|------|-----------|-------------|
| `NO_PHOTO` | LOW | No se proporcionó foto |
| `PHOTO_DOWNLOAD_FAILED` | HIGH | Error al descargar foto de MinIO |
| `ANALYSIS_ERROR` | HIGH | Error en el análisis de imagen |
| `FACE_FRAUD` | CRITICAL | Persona no reconocida o imagen falsa |
| `FACE_MISMATCH` | HIGH | Rostro no coincide con registro |
| `OUT_OF_AREA` | MEDIUM | Fuera del rango del proyecto |
| `LATE_ARRIVAL` | MEDIUM | Llegada fuera de horario |
| `INTERNAL_ERROR` | HIGH | Error interno del servicio |

## Niveles de Severidad

| Nivel | Descripción |
|-------|-------------|
| `LOW` | Sin anomalías detectadas |
| `MEDIUM` | Anomalía menor (horario, ubicación) |
| `HIGH` | Anomalía significativa (fraude parcial) |
| `CRITICAL` | Fraude confirmado o error crítico |

## Variables de Entorno

| Variable | Descripción | Default |
|----------|-------------|---------|
| `S3_ENDPOINT` | Endpoint de MinIO/S3 | `http://minio:9000` |
| `OMP_NUM_THREADS` | Hilos para OpenCV | `1` |

## Ejecución Local

```bash
# Instalar dependencias
pip install -r requirements.txt

# Ejecutar
python main.py

# Puerto: 8000 (desarrollo) / 8085 (Docker)
```

## Docker

```bash
# Puerto mapeado: 8085:8080
docker compose up -d alerts-service
```

## Procesamiento de Imágenes

1. **Descarga**: Descarga foto desde MinIO (presigned URL)
2. **Detección facial**: Usa InsightFace para detectar rostros
3. **Validación**: Compara con fotos de referencia del empleado
4. **Análisis de escena**: OpenCV verifica entorno laboral
5. **Evaluación de horario**: Compara hora actual con horario asignado
6. **Decisión**: Genera alerta o aprueba asistencia

## Integraciones

- **MinIO**: Almacenamiento de fotos de asistencia
- **assistance-service**: Envía datos de asistencia para análisis
- **Redis**: Cache de resultados (opcional)
