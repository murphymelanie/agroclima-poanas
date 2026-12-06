"""AgroClima Poanas: planeación agrícola con pronóstico de 48 horas.

Villa Unión, Poanas, Durango, México. Pronóstico de Open-Meteo.
Lotes y labores son datos sintéticos de demostración.
"""

from __future__ import annotations

import html
import io
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

# ---------------------------------------------------------------------------
# Configuración general
# ---------------------------------------------------------------------------
APP_TITLE = "AgroClima Poanas"
LAT, LON = 23.975, -104.045
TZ_NAME = "America/Mexico_City"
TZ = ZoneInfo(TZ_NAME)
HORAS = 48
BASE_DIR = Path(__file__).parent
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

VERDE = "#1F4D2B"
VERDE_MEDIO = "#3E7B4F"
ARENA = "#D9C49A"
ARENA_CLARA = "#EFE6D2"
AZUL = "#2E6F9E"
OCRE = "#B5651D"

VARIABLES = {
    "temperatura_c": ("Temperatura (2 m)", "°C"),
    "humedad_pct": ("Humedad relativa", "%"),
    "viento_kmh": ("Viento (10 m)", "km/h"),
    "rafaga_kmh": ("Ráfagas (10 m)", "km/h"),
    "lluvia_pct": ("Prob. de lluvia", "%"),
}

CRITERIOS_COLS = [
    "temp_min_c",
    "temp_max_c",
    "humedad_max_pct",
    "viento_max_kmh",
    "rafaga_max_kmh",
    "lluvia_max_pct",
]


# ---------------------------------------------------------------------------
# Datos
# ---------------------------------------------------------------------------
def cargar_lotes(path: Path = BASE_DIR / "lotes.csv") -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8")
    df["fecha_siembra"] = pd.to_datetime(df["fecha_siembra"]).dt.date
    return df


def cargar_labores(path: Path = BASE_DIR / "labores.csv") -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8")
    df["fecha_programada"] = pd.to_datetime(df["fecha_programada"]).dt.date
    for c in CRITERIOS_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def obtener_pronostico(lat: float = LAT, lon: float = LON, timeout: int = 15) -> pd.DataFrame:
    """Consulta Open-Meteo y devuelve las próximas 48 horas desde la hora local actual."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(
            [
                "temperature_2m",
                "relative_humidity_2m",
                "wind_speed_10m",
                "wind_gusts_10m",
                "precipitation_probability",
            ]
        ),
        "timezone": TZ_NAME,
        "wind_speed_unit": "kmh",
        "forecast_days": 4,
    }
    resp = requests.get(OPEN_METEO_URL, params=params, timeout=timeout)
    resp.raise_for_status()
    return procesar_pronostico(resp.json())


def procesar_pronostico(data: dict, ahora: datetime | None = None) -> pd.DataFrame:
    h = data["hourly"]
    df = pd.DataFrame(
        {
            "fecha_hora": pd.to_datetime(h["time"]),
            "temperatura_c": h["temperature_2m"],
            "humedad_pct": h["relative_humidity_2m"],
            "viento_kmh": h["wind_speed_10m"],
            "rafaga_kmh": h["wind_gusts_10m"],
            "lluvia_pct": h["precipitation_probability"],
        }
    )
    ahora = ahora or datetime.now(TZ)
    inicio = pd.Timestamp(ahora.replace(tzinfo=None)).floor("h")
    df = df[df["fecha_hora"] >= inicio].head(HORAS).reset_index(drop=True)
    for c in VARIABLES:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


# ---------------------------------------------------------------------------
# Evaluación de ventanas de labor
# ---------------------------------------------------------------------------
def evaluar_labor(pron: pd.DataFrame, criterios: dict) -> pd.DataFrame:
    """Evalúa cada hora contra los criterios y explica qué variable la descarta."""
    filas = []
    for _, r in pron.iterrows():
        motivos = []
        t, hum, v, raf, ll = (
            r["temperatura_c"],
            r["humedad_pct"],
            r["viento_kmh"],
            r["rafaga_kmh"],
            r["lluvia_pct"],
        )
        if pd.isna(t) or pd.isna(hum) or pd.isna(v) or pd.isna(raf) or pd.isna(ll):
            motivos.append("Dato faltante")
        else:
            if t < criterios["temp_min_c"]:
                motivos.append(f"Temperatura baja ({t:.1f} < {criterios['temp_min_c']:g} °C)")
            if t > criterios["temp_max_c"]:
                motivos.append(f"Temperatura alta ({t:.1f} > {criterios['temp_max_c']:g} °C)")
            if hum > criterios["humedad_max_pct"]:
                motivos.append(f"Humedad ({hum:.0f} > {criterios['humedad_max_pct']:g} %)")
            if v > criterios["viento_max_kmh"]:
                motivos.append(f"Viento ({v:.1f} > {criterios['viento_max_kmh']:g} km/h)")
            if raf > criterios["rafaga_max_kmh"]:
                motivos.append(f"Ráfagas ({raf:.1f} > {criterios['rafaga_max_kmh']:g} km/h)")
            if ll > criterios["lluvia_max_pct"]:
                motivos.append(f"Prob. de lluvia ({ll:.0f} > {criterios['lluvia_max_pct']:g} %)")
        filas.append(
            {
                "cumple": not motivos,
                "resultado": "Cumple" if not motivos else "No cumple",
                "descartada_por": "; ".join(motivos) if motivos else "—",
            }
        )
    return pd.concat([pron.reset_index(drop=True), pd.DataFrame(filas)], axis=1)


def primera_hora_valida(evaluacion: pd.DataFrame):
    ok = evaluacion[evaluacion["cumple"]]
    return None if ok.empty else ok.iloc[0]


def ventanas_continuas(evaluacion: pd.DataFrame) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Agrupa horas consecutivas que cumplen en ventanas (inicio, fin exclusivo)."""
    ventanas, inicio, previo = [], None, None
    for _, r in evaluacion.iterrows():
        if r["cumple"]:
            if inicio is None:
                inicio = r["fecha_hora"]
            previo = r["fecha_hora"]
        elif inicio is not None:
            ventanas.append((inicio, previo + pd.Timedelta(hours=1)))
            inicio = None
    if inicio is not None:
        ventanas.append((inicio, previo + pd.Timedelta(hours=1)))
    return ventanas


def generar_excel(
    pron: pd.DataFrame, evaluacion: pd.DataFrame, lote: pd.Series, labor: pd.Series, criterios: dict
) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="xlsxwriter") as writer:
        wb = writer.book
        head = wb.add_format(
            {"bold": True, "font_color": "#FFFFFF", "bg_color": VERDE, "border": 1, "text_wrap": True}
        )
        ok_fmt = wb.add_format({"bg_color": "#DCEBDD", "font_color": VERDE})
        no_fmt = wb.add_format({"bg_color": "#F6E3D3", "font_color": "#8A3B12"})

        p = pron.copy()
        p["fecha_hora"] = p["fecha_hora"].dt.strftime("%Y-%m-%d %H:%M")
        p.columns = [
            "Fecha y hora",
            "Temperatura 2 m (°C)",
            "Humedad relativa (%)",
            "Viento 10 m (km/h)",
            "Ráfagas 10 m (km/h)",
            "Prob. de lluvia (%)",
        ]
        p.to_excel(writer, sheet_name="Pronóstico 48 h", index=False)
        ws = writer.sheets["Pronóstico 48 h"]
        for i, c in enumerate(p.columns):
            ws.write(0, i, c, head)
            ws.set_column(i, i, 20 if i else 18)
        ws.freeze_panes(1, 0)

        e = evaluacion.drop(columns=["cumple"]).copy()
        e["fecha_hora"] = e["fecha_hora"].dt.strftime("%Y-%m-%d %H:%M")
        e.columns = list(p.columns) + ["Resultado", "Variable(s) que descartan"]
        e.to_excel(writer, sheet_name="Evaluación de labor", index=False)
        ws2 = writer.sheets["Evaluación de labor"]
        for i, c in enumerate(e.columns):
            ws2.write(0, i, c, head)
            ws2.set_column(i, i, 18)
        ws2.set_column(len(e.columns) - 1, len(e.columns) - 1, 60)
        ws2.freeze_panes(1, 0)
        n = len(e)
        col_res = len(p.columns)
        ws2.conditional_format(
            1, col_res, n, col_res, {"type": "cell", "criteria": "==", "value": '"Cumple"', "format": ok_fmt}
        )
        ws2.conditional_format(
            1, col_res, n, col_res, {"type": "cell", "criteria": "==", "value": '"No cumple"', "format": no_fmt}
        )

        primera = primera_hora_valida(evaluacion)
        resumen = pd.DataFrame(
            [
                ("Lote", lote["lote"]),
                ("Cultivo", lote["cultivo"]),
                ("Superficie (ha)", lote["superficie_ha"]),
                ("Fase", lote["fase"]),
                ("Labor", labor["labor"]),
                ("Fecha programada", str(labor["fecha_programada"])),
                ("Temperatura mínima (°C)", criterios["temp_min_c"]),
                ("Temperatura máxima (°C)", criterios["temp_max_c"]),
                ("Humedad máxima (%)", criterios["humedad_max_pct"]),
                ("Viento máximo a 10 m (km/h)", criterios["viento_max_kmh"]),
                ("Ráfagas máximas a 10 m (km/h)", criterios["rafaga_max_kmh"]),
                ("Prob. de lluvia máxima (%)", criterios["lluvia_max_pct"]),
                ("Horas que cumplen (de 48)", int(evaluacion["cumple"].sum())),
                (
                    "Primera hora que cumple",
                    primera["fecha_hora"].strftime("%Y-%m-%d %H:%M") if primera is not None else "Ninguna",
                ),
                ("Fuente", "Open-Meteo (pronóstico); viento y ráfagas a 10 m"),
                ("Generado", datetime.now(TZ).strftime("%Y-%m-%d %H:%M") + f" ({TZ_NAME})"),
                ("Aviso", "Datos de lotes y labores sintéticos. Criterios de demostración: validar con ingeniero agrónomo y etiqueta del producto."),
            ],
            columns=["Concepto", "Valor"],
        )
        resumen.to_excel(writer, sheet_name="Resumen", index=False)
        ws3 = writer.sheets["Resumen"]
        ws3.write(0, 0, "Concepto", head)
        ws3.write(0, 1, "Valor", head)
        ws3.set_column(0, 0, 32)
        ws3.set_column(1, 1, 70)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Interfaz
# ---------------------------------------------------------------------------
CSS = f"""
<style>
.block-container {{ padding-top: 1.6rem; max-width: 1200px; }}
.ac-hero {{
  background: linear-gradient(120deg, {VERDE} 0%, {VERDE_MEDIO} 70%, {AZUL} 140%);
  color: #FFFFFF; border-radius: 16px; padding: 1.2rem 1.4rem; margin-bottom: 1rem;
  border-bottom: 5px solid {ARENA};
}}
.ac-hero h1 {{ color: #FFFFFF; font-size: 1.9rem; margin: 0; padding: 0; line-height: 1.2; }}
.ac-hero p {{ color: #F3EBDA; margin: .35rem 0 0 0; font-size: .98rem; }}
.ac-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: .75rem; margin: .4rem 0 1rem 0; }}
.ac-card {{
  background: #FFFFFF; border: 1px solid {ARENA}; border-left: 6px solid {VERDE};
  border-radius: 12px; padding: .75rem .9rem; box-shadow: 0 1px 3px rgba(31,77,43,.08);
}}
.ac-card.azul {{ border-left-color: {AZUL}; }}
.ac-card.ocre {{ border-left-color: {OCRE}; }}
.ac-card .lbl {{ font-size: .8rem; color: #5B6B5F; text-transform: uppercase; letter-spacing: .03em; }}
.ac-card .val {{ font-size: 1.7rem; font-weight: 700; color: {VERDE}; line-height: 1.2; }}
.ac-card.azul .val {{ color: {AZUL}; }}
.ac-card.ocre .val {{ color: {OCRE}; }}
.ac-card .sub {{ font-size: .78rem; color: #6B7A6E; }}
.ac-lote {{ background: {ARENA_CLARA}; border-radius: 12px; padding: .7rem 1rem; margin: .3rem 0 .8rem 0; color: #1E2A22; }}
.ac-lote b {{ color: {VERDE}; }}
.ac-ok {{ background: #E3F0E4; border: 1px solid #9CC5A2; border-radius: 12px; padding: .9rem 1rem; color: {VERDE}; }}
.ac-no {{ background: #F8EADF; border: 1px solid #E0B48E; border-radius: 12px; padding: .9rem 1rem; color: #7A3410; }}
.ac-check {{ list-style: none; padding: 0; margin: 0; }}
.ac-check li {{ background: #FFFFFF; border: 1px solid {ARENA}; border-radius: 10px; padding: .6rem .8rem; margin-bottom: .5rem; }}
.ac-check li.done {{ background: #EEF5EE; border-color: #B7D3BB; }}
.ac-check li.done .t {{ text-decoration: line-through; color: #5B6B5F; }}
.ac-check .t {{ font-weight: 600; color: #1E2A22; }}
.ac-check .m {{ font-size: .82rem; color: #5B6B5F; }}
.ac-pill {{ display: inline-block; border-radius: 999px; padding: 0 .55rem; font-size: .75rem; font-weight: 600; margin-left: .3rem; }}
.p-Alta {{ background: #F6E3D3; color: #8A3B12; }}
.p-Media {{ background: #E1ECF5; color: {AZUL}; }}
.p-Baja {{ background: #E3F0E4; color: {VERDE}; }}
.ac-foot {{ font-size: .8rem; color: #5B6B5F; border-top: 1px solid {ARENA}; margin-top: 1.5rem; padding-top: .6rem; }}
div[data-testid="stTabs"] button p {{ font-weight: 600; }}
@media (max-width: 640px) {{
  .ac-hero h1 {{ font-size: 1.45rem; }}
  .ac-card .val {{ font-size: 1.35rem; }}
  .block-container {{ padding-left: .8rem; padding-right: .8rem; }}
}}
</style>
"""


DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def fecha_es(ts) -> str:
    return f"{DIAS[ts.weekday()]} {ts:%d/%m/%Y} a las {ts:%H:%M}"


def tarjeta(etiqueta: str, valor: str, sub: str = "", clase: str = "") -> str:
    return (
        f'<div class="ac-card {clase}"><div class="lbl">{html.escape(etiqueta)}</div>'
        f'<div class="val">{html.escape(valor)}</div><div class="sub">{html.escape(sub)}</div></div>'
    )


def grafica_pronostico(pron: pd.DataFrame, ventanas=None, primera=None):
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.07,
        subplot_titles=("Temperatura a 2 m (°C)", "Humedad relativa y prob. de lluvia (%)", "Viento y ráfagas a 10 m (km/h)"),
    )
    x = pron["fecha_hora"]
    fig.add_trace(
        go.Scatter(x=x, y=pron["temperatura_c"], name="Temperatura", mode="lines+markers",
                   line=dict(color=OCRE, width=2.5), marker=dict(size=4),
                   hovertemplate="%{y:.1f} °C<extra>Temperatura</extra>"),
        row=1, col=1,
    )
    fig.add_trace(
        go.Bar(x=x, y=pron["lluvia_pct"], name="Prob. de lluvia", marker_color=AZUL, opacity=0.45,
               hovertemplate="%{y:.0f} %<extra>Prob. de lluvia</extra>"),
        row=2, col=1,
    )
    fig.add_trace(
        go.Scatter(x=x, y=pron["humedad_pct"], name="Humedad relativa", mode="lines",
                   line=dict(color=VERDE, width=2.5), hovertemplate="%{y:.0f} %<extra>Humedad</extra>"),
        row=2, col=1,
    )
    fig.add_trace(
        go.Scatter(x=x, y=pron["viento_kmh"], name="Viento", mode="lines",
                   line=dict(color=AZUL, width=2.5), hovertemplate="%{y:.1f} km/h<extra>Viento</extra>"),
        row=3, col=1,
    )
    fig.add_trace(
        go.Scatter(x=x, y=pron["rafaga_kmh"], name="Ráfagas", mode="lines",
                   line=dict(color="#8FA9BF", width=2, dash="dot"),
                   hovertemplate="%{y:.1f} km/h<extra>Ráfagas</extra>"),
        row=3, col=1,
    )
    for ini, fin in ventanas or []:
        for row in (1, 2, 3):
            fig.add_vrect(x0=ini, x1=fin, fillcolor="#7FB287", opacity=0.18, line_width=0, row=row, col=1)
    if primera is not None:
        fig.add_vline(x=primera["fecha_hora"], line_color=VERDE, line_width=2, line_dash="dash")
    fig.update_yaxes(range=[0, 100], row=2, col=1)
    fig.update_layout(
        height=620,
        margin=dict(l=10, r=10, t=40, b=10),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.04, xanchor="left", x=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#FFFFFF",
        font=dict(color="#1E2A22"),
        bargap=0.15,
    )
    fig.update_xaxes(showgrid=True, gridcolor="#EFE6D2", tickformat="%d/%m\n%H:%M")
    fig.update_yaxes(showgrid=True, gridcolor="#EFE6D2")
    return fig


def main() -> None:
    import streamlit as st

    st.set_page_config(page_title=APP_TITLE, page_icon="🌾", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(
        f'<div class="ac-hero"><h1>🌾 {APP_TITLE}</h1>'
        "<p>Pronóstico de 48 horas y ventanas para labores agrícolas · Villa Unión, Poanas, Durango</p></div>",
        unsafe_allow_html=True,
    )

    lotes = cargar_lotes()
    labores = cargar_labores()

    @st.cache_data(ttl=1800, show_spinner="Consultando pronóstico de Open-Meteo…")
    def pronostico_cacheado() -> pd.DataFrame:
        return obtener_pronostico()

    tab1, tab2, tab3 = st.tabs(["📈 Pronóstico y ventanas", "🗓️ Calendario", "✅ Checklist de labores"])

    # ------------------------------------------------------------------ Tab 1
    def seccion_pronostico() -> None:
        nombres = lotes["lote"].tolist()
        lote_nombre = st.selectbox("Lote", nombres, key="lote_sel")
        lote = lotes[lotes["lote"] == lote_nombre].iloc[0]
        st.markdown(
            f'<div class="ac-lote"><b>{html.escape(lote["lote"])}</b> · {lote["superficie_ha"]:g} ha · '
            f'{html.escape(lote["cultivo"])} · siembra {lote["fecha_siembra"].strftime("%d/%m/%Y")} · '
            f'fase <b>{html.escape(lote["fase"])}</b></div>',
            unsafe_allow_html=True,
        )

        try:
            pron = pronostico_cacheado()
        except Exception as exc:  # noqa: BLE001
            st.error(
                "No fue posible obtener el pronóstico de Open-Meteo en este momento. "
                "Intenta de nuevo en unos minutos."
            )
            st.caption(f"Detalle técnico: {type(exc).__name__}")
            if st.button("Reintentar"):
                st.cache_data.clear()
                st.rerun()
            return

        if pron.empty:
            st.warning("Open-Meteo no devolvió horas futuras. Intenta más tarde.")
            return

        actual = pron.iloc[0]
        st.markdown(f"**Condiciones para {actual['fecha_hora'].strftime('%d/%m/%Y %H:%M')} (hora del centro de México)**")
        st.markdown(
            '<div class="ac-grid">'
            + tarjeta("Temperatura 2 m", f"{actual['temperatura_c']:.1f} °C",
                      f"Mín {pron['temperatura_c'].min():.0f} · Máx {pron['temperatura_c'].max():.0f} en 48 h", "ocre")
            + tarjeta("Humedad relativa", f"{actual['humedad_pct']:.0f} %",
                      f"Máx {pron['humedad_pct'].max():.0f} % en 48 h")
            + tarjeta("Viento 10 m", f"{actual['viento_kmh']:.1f} km/h",
                      f"Máx {pron['viento_kmh'].max():.0f} km/h en 48 h", "azul")
            + tarjeta("Ráfagas 10 m", f"{actual['rafaga_kmh']:.1f} km/h",
                      f"Máx {pron['rafaga_kmh'].max():.0f} km/h en 48 h", "azul")
            + tarjeta("Prob. de lluvia", f"{actual['lluvia_pct']:.0f} %",
                      f"Máx {pron['lluvia_pct'].max():.0f} % en 48 h", "azul")
            + "</div>",
            unsafe_allow_html=True,
        )

        st.subheader("Ventana para la labor")
        lab_lote = labores[labores["lote_id"] == lote["lote_id"]].copy()
        lab_lote = lab_lote.sort_values(
            by=["estado", "fecha_programada"], key=lambda s: s.map({"Completada": 1}).fillna(0) if s.name == "estado" else s
        )
        opciones = lab_lote["labor_id"].tolist()
        etiquetas = {
            r["labor_id"]: f"{r['labor']} · {r['fecha_programada'].strftime('%d/%m')} · {r['estado']}"
            for _, r in lab_lote.iterrows()
        }
        labor_id = st.selectbox("Labor", opciones, format_func=lambda i: etiquetas[i], key=f"labor_{lote['lote_id']}")
        labor = lab_lote[lab_lote["labor_id"] == labor_id].iloc[0]

        with st.expander("⚙️ Criterios meteorológicos de la labor (configurables)", expanded=labor["tipo"].startswith("Aplicación")):
            st.caption(
                "Valores de demostración. Ajústalos según la recomendación de tu ingeniero agrónomo y la etiqueta del producto."
            )
            k = f"{labor_id}"
            c1, c2, c3 = st.columns(3)
            tmin = c1.number_input("Temp. mínima (°C)", -10.0, 45.0, float(labor["temp_min_c"]), 0.5, key=f"tmin_{k}")
            tmax = c1.number_input("Temp. máxima (°C)", -10.0, 50.0, float(labor["temp_max_c"]), 0.5, key=f"tmax_{k}")
            hmax = c2.number_input("Humedad máxima (%)", 0.0, 100.0, float(labor["humedad_max_pct"]), 1.0, key=f"hmax_{k}")
            llmax = c2.number_input("Prob. lluvia máxima (%)", 0.0, 100.0, float(labor["lluvia_max_pct"]), 5.0, key=f"llmax_{k}")
            vmax = c3.number_input("Viento máximo 10 m (km/h)", 0.0, 100.0, float(labor["viento_max_kmh"]), 1.0, key=f"vmax_{k}")
            rmax = c3.number_input("Ráfagas máximas 10 m (km/h)", 0.0, 150.0, float(labor["rafaga_max_kmh"]), 1.0, key=f"rmax_{k}")
            if tmin > tmax:
                st.warning("La temperatura mínima es mayor que la máxima: ninguna hora podrá cumplir.")
        criterios = {
            "temp_min_c": tmin, "temp_max_c": tmax, "humedad_max_pct": hmax,
            "viento_max_kmh": vmax, "rafaga_max_kmh": rmax, "lluvia_max_pct": llmax,
        }

        evaluacion = evaluar_labor(pron, criterios)
        primera = primera_hora_valida(evaluacion)
        ventanas = ventanas_continuas(evaluacion)
        n_ok = int(evaluacion["cumple"].sum())

        if primera is not None:
            st.markdown(
                f'<div class="ac-ok">✅ <b>Primera hora que cumple todos los criterios:</b> '
                f'{fecha_es(primera["fecha_hora"])} · '
                f'{n_ok} de {len(evaluacion)} horas cumplen · {len(ventanas)} ventana(s) continua(s).</div>',
                unsafe_allow_html=True,
            )
        else:
            causas = (
                evaluacion["descartada_por"].str.split("; ").explode().str.extract(r"^([^(]+)")[0].str.strip().value_counts()
            )
            principal = causas.index[0] if not causas.empty else "—"
            st.markdown(
                f'<div class="ac-no">⛔ <b>Ninguna hora de las próximas 48 cumple todos los criterios.</b> '
                f'Limitante más frecuente: <b>{html.escape(principal)}</b>.</div>',
                unsafe_allow_html=True,
            )

        st.markdown("#### Pronóstico por hora (próximas 48 h)")
        st.caption("Las franjas verdes marcan las horas que cumplen los criterios de la labor seleccionada; la línea punteada, la primera.")
        st.plotly_chart(grafica_pronostico(pron, ventanas, primera), use_container_width=True,
                        config={"displaylogo": False, "responsive": True})

        st.markdown("#### Evaluación por hora")
        solo_ok = st.toggle("Mostrar solo horas que cumplen", value=False)
        vista = evaluacion[evaluacion["cumple"]] if solo_ok else evaluacion
        tabla = vista.drop(columns=["cumple"]).rename(
            columns={
                "fecha_hora": "Fecha y hora", "temperatura_c": "Temp. (°C)", "humedad_pct": "Humedad (%)",
                "viento_kmh": "Viento (km/h)", "rafaga_kmh": "Ráfagas (km/h)", "lluvia_pct": "Lluvia (%)",
                "resultado": "Resultado", "descartada_por": "Descartada por",
            }
        )
        tabla["Resultado"] = tabla["Resultado"].map({"Cumple": "✅ Cumple", "No cumple": "⛔ No cumple"})
        st.dataframe(
            tabla,
            hide_index=True,
            use_container_width=True,
            height=420,
            column_config={
                "Fecha y hora": st.column_config.DatetimeColumn(format="DD/MM HH:mm"),
                "Temp. (°C)": st.column_config.NumberColumn(format="%.1f"),
                "Humedad (%)": st.column_config.NumberColumn(format="%.0f"),
                "Viento (km/h)": st.column_config.NumberColumn(format="%.1f"),
                "Ráfagas (km/h)": st.column_config.NumberColumn(format="%.1f"),
                "Lluvia (%)": st.column_config.NumberColumn(format="%.0f"),
                "Descartada por": st.column_config.TextColumn(width="large"),
            },
        )

        excel = generar_excel(pron, evaluacion, lote, labor, criterios)
        st.download_button(
            "⬇️ Descargar Excel (pronóstico y evaluación)",
            data=excel,
            file_name=f"agroclima_poanas_{lote['lote_id']}_{labor_id}_{datetime.now(TZ):%Y%m%d_%H%M}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            use_container_width=True,
        )

    with tab1:
        seccion_pronostico()

    # ------------------------------------------------------------------ Tab 2
    with tab2:
        st.subheader("Calendario de labores programadas")
        cal = labores.merge(lotes[["lote_id", "lote", "cultivo", "fase"]], on="lote_id", how="left")
        f1, f2, f3 = st.columns(3)
        sel_lotes = f1.multiselect("Lotes", lotes["lote"].tolist(), default=lotes["lote"].tolist())
        sel_estado = f2.multiselect("Estado", sorted(cal["estado"].unique()), default=sorted(cal["estado"].unique()))
        sel_prio = f3.multiselect("Prioridad", ["Alta", "Media", "Baja"], default=["Alta", "Media", "Baja"])
        cal = cal[cal["lote"].isin(sel_lotes) & cal["estado"].isin(sel_estado) & cal["prioridad"].isin(sel_prio)]
        cal = cal.sort_values(["fecha_programada", "prioridad"])
        icon_estado = {"Pendiente": "🟡 Pendiente", "En proceso": "🔵 En proceso", "Completada": "🟢 Completada"}
        icon_prio = {"Alta": "🔴 Alta", "Media": "🟠 Media", "Baja": "⚪ Baja"}
        vista_cal = pd.DataFrame(
            {
                "Fecha": cal["fecha_programada"],
                "Lote": cal["lote"],
                "Cultivo": cal["cultivo"],
                "Labor": cal["labor"],
                "Prioridad": cal["prioridad"].map(icon_prio),
                "Estado": cal["estado"].map(icon_estado),
                "Nota": cal["nota"],
            }
        )
        m1, m2, m3 = st.columns(3)
        m1.metric("Labores", len(cal))
        m2.metric("Pendientes / en proceso", int((cal["estado"] != "Completada").sum()))
        m3.metric("Prioridad alta abiertas", int(((cal["prioridad"] == "Alta") & (cal["estado"] != "Completada")).sum()))
        st.dataframe(
            vista_cal,
            hide_index=True,
            use_container_width=True,
            column_config={
                "Fecha": st.column_config.DateColumn(format="DD/MM/YYYY"),
                "Labor": st.column_config.TextColumn(width="large"),
                "Nota": st.column_config.TextColumn(width="large"),
            },
        )

    # ------------------------------------------------------------------ Tab 3
    with tab3:
        st.subheader("Checklist de labores")
        st.caption("Marca las labores para ver tu avance. Los cambios se guardan solo durante tu sesión (datos sintéticos).")
        for _, r in labores.iterrows():
            st.session_state.setdefault(f"chk_{r['labor_id']}", r["estado"] == "Completada")
        hechas = {i for i in labores["labor_id"] if st.session_state.get(f"chk_{i}")}

        total = len(labores)
        st.progress(len(hechas) / total if total else 0.0, text=f"Avance general: {len(hechas)} de {total} labores completadas")

        cols = st.columns(len(lotes))
        for col, (_, lt) in zip(cols, lotes.iterrows()):
            with col:
                sub = labores[labores["lote_id"] == lt["lote_id"]].sort_values("fecha_programada")
                hechas_lote = sum(1 for i in sub["labor_id"] if i in hechas)
                st.markdown(f"##### {lt['lote']}")
                st.caption(f"{lt['cultivo']} · {lt['fase']} · {hechas_lote}/{len(sub)} completadas")
                for _, r in sub.iterrows():
                    st.checkbox(
                        f"{r['labor']}",
                        key=f"chk_{r['labor_id']}",
                        help=f"{r['fecha_programada'].strftime('%d/%m/%Y')} · Prioridad {r['prioridad']} · {r['nota']}",
                    )

        st.markdown("---")
        cpend, cdone = st.columns(2)

        def lista(df: pd.DataFrame, done: bool) -> str:
            if df.empty:
                return "<p><i>Sin labores.</i></p>"
            items = []
            for _, r in df.iterrows():
                items.append(
                    f'<li class="{"done" if done else ""}"><span class="t">{"✅" if done else "⬜"} {html.escape(r["labor"])}</span>'
                    f'<span class="ac-pill p-{html.escape(r["prioridad"])}">{html.escape(r["prioridad"])}</span><br>'
                    f'<span class="m">{html.escape(r["lote"])} · {r["fecha_programada"].strftime("%d/%m/%Y")} · {html.escape(r["nota"])}</span></li>'
                )
            return '<ul class="ac-check">' + "".join(items) + "</ul>"

        lab_full = labores.merge(lotes[["lote_id", "lote"]], on="lote_id").sort_values("fecha_programada")
        pend = lab_full[~lab_full["labor_id"].isin(hechas)]
        done = lab_full[lab_full["labor_id"].isin(hechas)]
        with cpend:
            st.markdown(f"#### Pendientes ({len(pend)})")
            st.markdown(lista(pend, False), unsafe_allow_html=True)
        with cdone:
            st.markdown(f"#### Completadas ({len(done)})")
            st.markdown(lista(done, True), unsafe_allow_html=True)

    st.markdown(
        '<div class="ac-foot">Pronóstico: <a href="https://open-meteo.com/" target="_blank">Open-Meteo</a> '
        f"({LAT}, {LON}; zona horaria {TZ_NAME}). Viento y ráfagas a 10 m de altura. "
        "Lotes y labores son <b>datos sintéticos</b>. Los criterios meteorológicos son de demostración y deben "
        "validarse con un ingeniero agrónomo y la etiqueta del producto.</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
