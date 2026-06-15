# Hospital BI Cleaner & Recommender

Una aplicación web desarrollada con **FastAPI/Flask** y **Pandas** para el área de IT/Sistemas de la Fundación María Ana Mier de Escandón, I.A.P.

Esta herramienta actúa como un intermediario o capa analítica entre las vistas SQL del sistema hospitalario (VRTCL) y los tableros en Power BI. Analiza JSONs extraídos de las vistas (ya sea mediante carga local o consultando un Endpoint REST en tiempo real), perfila la calidad de los datos, aplica limpiezas, y recomienda mejoras estructurales.

---

## 🚀 Características Principales

### 1. Data Quality & Profiler (Discovery Mode)
- Identifica **tipos de datos** (fechas, montos, IDs, categorías, booleanos) sin depender de esquemas fijos.
- Encuentra **valores atípicos (outliers)**, inconsistencias de categorías (ej. *Femenino* vs *fem*), tipos de datos mezclados, y nulos disfrazados (`"N/A"`, `"0000-00-00"`, `"-"`).
- Detecta **registros duplicados** usando las claves de negocio inferidas o especificadas por el usuario.
- Genera un **Quality Score** (0-100) ponderado.

### 2. Validated Mode & Schema Drift
- Permite guardar la estructura inferida de una vista como un **"JSON Madre"** (Schema Registry en SQLite).
- Al cargar nuevos datos para la misma vista, se ejecuta en **Validated Mode** comparando contra el schema registrado.
- Levanta banderas amarillas (**Schema Drift**) si detecta campos nuevos que no existían o campos faltantes en el flujo más reciente.

### 3. Recomendaciones SQL (Business Intelligence)
- Analiza la metadata del dataset e infiere el "área temática" (Médico, Financiero, Imagenología, etc.).
- Compara los campos del dataset actual contra una plantilla ideal de la industria hospitalaria.
- Genera recomendaciones de **SQL** sobre qué campos adicionales se deben exponer en la vista original, indicando qué KPI habilita y la tabla probable de origen.

### 4. Limpieza y Exportación
- Interfaz gráfica para aprobar o rechazar de manera individual cada regla sugerida por el Profiler.
- Aplica transformaciones con **Pandas** y exporta la versión limpia del dataset a `JSON` y `CSV` lista para **Power BI**.
- Genera un reporte resumido del análisis para trazabilidad.

---

## 🛠️ Tecnologías

- **Backend:** Python 3, Flask (Orquestación UI), Pandas (Procesamiento), SQLite (Schema Registry).
- **Frontend:** HTML5, CSS3 Variables, Vanilla JS, diseño Glassmorphism (Modo oscuro).
- **Despliegue local:** Herramientas nativas y librerías livianas.

---

## 📦 Instalación y Configuración

1. **Clonar el repositorio:**
   ```bash
   git clone <tu-repositorio>
   cd hospital_bi_cleaner
   ```

2. **Crear y activar un entorno virtual:**
   ```bash
   python -m venv venv
   # En Windows:
   venv\Scripts\activate
   # En macOS/Linux:
   source venv/bin/activate
   ```

3. **Instalar dependencias:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Ejecutar la aplicación:**
   ```bash
   python app.py
   ```
   *La aplicación estará disponible en `http://127.0.0.1:5000`.*

---

## 📂 Estructura del Proyecto

```
hospital_bi_cleaner/
├── app.py                     # Archivo principal (Flask routes)
├── config.py                  # Configuraciones y penalizaciones de score
├── requirements.txt           # Dependencias de Python
├── core/                      # Lógica principal y registro de esquemas
│   ├── loader.py              # Carga desde Endpoint HTTP y archivo local
│   ├── models.py              # Dataclasses de estructuras (QualityReport, ViewSchema, etc.)
│   ├── schema_detector.py     # Inferencia de tipos de datos, áreas de BI y drift
│   └── schema_registry.py     # Base de datos SQLite y gestión del JSON Madre
├── modules/                   # Módulos analíticos
│   ├── m1_profiler.py         # Orquestador de reglas de calidad y Profiling
│   ├── m1_cleaner.py          # Limpieza del dataframe (Pandas operations)
│   └── m2_recommender.py      # Generador de recomendaciones SQL e insights
├── rules/                     # Reglas específicas de validación
│   ├── category_rules.py      # Detección de inconsistencias Fuzzy
│   ├── duplicate_rules.py     # Detección de filas duplicadas y claves foráneas
│   ├── null_rules.py          # Nulos encubiertos y faltantes
│   ├── range_rules.py         # Rango de fechas, outliers, montos anómalos
│   └── type_rules.py          # Verificación de cast a tipos inferidos
├── exporters/                 # Exportación de data
│   ├── csv_exporter.py        
│   ├── json_exporter.py       
│   ├── recommendation_exporter.py  # Genera el Markdown y JSON de recomendaciones
│   └── report_exporter.py     
├── registry/                  # Base de datos local (Git Ignored)
│   └── schemas.db             
├── static/                    # Archivos estáticos de interfaz (JS / CSS)
└── templates/                 # Páginas HTML (Jinja2)
```

---

## 🤝 Uso de la Aplicación

1. **Discovery Mode:** En la pantalla principal, dirígete a `Nuevo Análisis` y sube un archivo `.json`.
2. **Validar Resultados:** Revisa el *Reporte de Calidad*, los puntajes y la inferencia de tipos de columna.
3. **Guardar Schema:** Haz clic en *Guardar Schema* y confirma los "Business Keys". A partir de este momento, las consultas siguientes con el mismo ID de vista entrarán en *Validated Mode*.
4. **Limpieza:** Aprueba las alertas que tengan sentido y genera el CSV/JSON resultante para PowerBI.
5. **Recomendaciones:** Desde el reporte de calidad, accede al generador de Recomendaciones SQL para consultar qué información se aconseja añadir desde el equipo médico.

---
*Diseñado a la medida para optimizar los tableros directivos y la trazabilidad de datos intrahospitalaria.*
