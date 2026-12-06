# 🌾 AgroClima Poanas

Aplicación web en Streamlit para apoyar la **planeación de labores agrícolas** en Villa Unión, Poanas, Durango, México, a partir del pronóstico meteorológico de las próximas 48 horas.

## Qué hace la app

- **Pronóstico y ventanas**
  - Selección de lote y tarjetas con temperatura a 2 m, humedad relativa, viento a 10 m, ráfagas a 10 m y probabilidad de lluvia.
  - Gráfica interactiva por hora (Plotly) para las próximas 48 horas.
  - Selección de una labor del lote y evaluación hora por hora: indica si se cumplen los criterios meteorológicos de la labor y, si no, **qué variable la descarta**.
  - Muestra la **primera hora que cumple todos los criterios** y resalta las ventanas favorables en la gráfica.
  - Criterios configurables (temperatura mínima y máxima, humedad máxima, viento máximo, ráfagas máximas y probabilidad de lluvia máxima), por ejemplo para aplicaciones foliares o de herbicida.
  - Descarga de un **Excel** con el pronóstico, la evaluación de la labor y un resumen de los criterios.
- **Calendario**: tabla de labores programadas con fecha, prioridad, estado y nota, con filtros.
- **Checklist de labores**: avance visual de actividades pendientes y completadas por lote (los cambios duran solo la sesión).

## Datos

### Lotes y labores: datos sintéticos

Los archivos `lotes.csv` y `labores.csv` contienen **datos sintéticos de demostración**. No corresponden a predios, productores ni programas de trabajo reales.

| Lote | Superficie | Cultivo | Siembra | Fase |
|---|---|---|---|---|
| El Mezquite | 12 ha | Chile | 15-oct-2026 | Desarrollo vegetativo |
| La Noria | 18 ha | Maíz | 1-oct-2026 | Desarrollo vegetativo |
| San Isidro | 9 ha | Frijol | 22-oct-2026 | Floración |

### Pronóstico: Open-Meteo

El pronóstico proviene de la API pública de [Open-Meteo](https://open-meteo.com/) (no requiere clave):

- Coordenadas aproximadas: **23.975, -104.045** (Villa Unión, Poanas).
- Zona horaria: `America/Mexico_City`.
- Variables horarias: `temperature_2m`, `relative_humidity_2m`, `wind_speed_10m`, `wind_gusts_10m`, `precipitation_probability`.
- **El viento y las ráfagas corresponden a 10 metros de altura**, no a la altura de la boquilla o del cultivo; a la altura de trabajo el viento suele ser menor, pero la diferencia depende del terreno y la cobertura.
- Unidades: °C, %, km/h. La respuesta se guarda en caché 30 minutos.

Open-Meteo provee datos de pronóstico, con la incertidumbre propia de cualquier modelo numérico.

## ⚠️ Aviso sobre los criterios meteorológicos

Los umbrales de cada labor (temperatura, humedad, viento, ráfagas y lluvia) son **únicamente de demostración**. Antes de usarlos para decidir una aplicación u otra labor, deben ser **validados por un ingeniero agrónomo** y ajustados a lo que indique la **etiqueta del producto** y la normatividad aplicable. La app no sustituye la observación en campo (por ejemplo, la medición del viento con anemómetro al momento de aplicar).

## Estructura

```
app.py              # Aplicación Streamlit
lotes.csv           # Lotes sintéticos
labores.csv         # Labores sintéticas con criterios meteorológicos
requirements.txt    # Dependencias
.streamlit/config.toml  # Tema visual (verde, arena, azul)
.gitignore
README.md
```

## Ejecutar localmente

```bash
python -m venv .venv
source .venv/bin/activate   # En Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Despliegue

La app está pensada para Streamlit Community Cloud: repositorio público, rama `main` y archivo principal `app.py`. No usa claves de API ni secretos.

## Licencia y créditos

Datos meteorológicos: [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0). Código de demostración.
