# config.py - Versión optimizada para usar con OpenCV + Moondream

EMPLEADOS = {
    "TuNombre": {  
        "nombre": "Tu Nombre Completo",   # ← Cambia esto por tu nombre real
        "fotos_ref": ["empleados/foto1.jpg"]
    }
}

PROMPT_ANALISIS = """
Eres un sistema ESTRICTO de control de asistencia laboral. La empresa permite trabajo presencial y remoto (home office).

Analiza LA IMAGEN ACTUAL que te estoy enviando.

REGLAS OBLIGATORIAS:
- Si NO ves claramente una cara humana → persona_reconocida: false
- Si ves una cara, determina si la persona está trabajando:
   • Debe estar frente a una computadora (laptop o monitor visible)
   • Entorno laboral (escritorio ordenado, buena iluminación)
   • Posición profesional (sentado correctamente, no acostado ni en sofá)

- Si la imagen es de texto, cuaderno, pared u objeto → persona_reconocida: false

Responde **ÚNICAMENTE** con este JSON exacto, sin texto adicional:

{
  "persona_reconocida": true,
  "nombre_detectado": "Tu Nombre Completo",
  "esta_trabajando": true,
  "modalidad": "oficina | home_office | no_laboral",
  "confianza": 75,
  "evidencias_positivas": ["cara visible", "frente a computadora"],
  "evidencias_negativas": [],
  "razon_principal": "Persona reconocida trabajando en home office",
  "recomendacion": "Marcar asistencia | Marcar inasistencia | Rechazar - Imagen inválida"
}
"""