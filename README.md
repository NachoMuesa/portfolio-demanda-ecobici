# Pronóstico de demanda de EcoBici con datos abiertos

[![Publicación](https://github.com/NachoMuesa/portfolio-demanda-ecobici/actions/workflows/pages.yml/badge.svg)](https://github.com/NachoMuesa/portfolio-demanda-ecobici/actions/workflows/pages.yml)

**Pregunta:** ¿cuántos viajes habrá mañana en toda la ciudad y qué los mueve más: el clima, el día de la semana o los feriados?

**Resultado:** en 2026, un período que el modelo nunca vio, el pronóstico erra en promedio 802 viajes por día (9,6 % del total), contra 1.545 de la mejor referencia simple: 48 % menos error. La lluvia de 10 mm baja la demanda un 31 %, un feriado un 47 % y tanto el frío (12 °C) como el calor extremo (35 °C) la bajan un 15 %.

- **Demo:** https://nachomuesa.github.io/portfolio-demanda-ecobici/
- **Caso de estudio completo:** https://nachomuesa.github.io/proyectos/modelo-predictivo/

## Datos

| | |
|---|---|
| Viajes | [EcoBici, Buenos Aires Data](https://data.buenosaires.gob.ar/dataset/bicicletas-publicas), licencia CC-BY-2.5-AR. 15.052.227 viajes del 1/1/2022 al 30/11/2026, 1.795 días sin huecos. |
| Clima | [Open-Meteo](https://open-meteo.com/), archivo histórico (licencia CC BY 4.0, con atribución): máxima, mínima, lluvia y viento por día en el centro de la ciudad. Se descargó una sola vez de la API gratuita de Open-Meteo, que permite ese uso solo sin fines comerciales: este es un proyecto de portfolio sin suscripciones ni publicidad. |
| Feriados | Calendario de Argentina de la biblioteca [`holidays`](https://pypi.org/project/holidays/) (MIT), 99 días en el período. |
| Procedencia | `data/processed/fuente.json` guarda URL, fecha y SHA-256 de cada archivo anual. Los archivos crudos (~850 MB) no se suben al repositorio. |

## Método

- **Corte en el tiempo:** entrenamiento hasta junio de 2025, validación en el segundo semestre de 2025 (para elegir el modelo) y prueba en 2026, medida una sola vez.
- **Referencias:** repetir el mismo día de la semana anterior y promediar el mismo día de las 4 semanas anteriores.
- **Modelos:** regresión lineal (Ridge) y gradient boosting. El gradient boosting pronostica la relación entre el día y el nivel de las 4 semanas anteriores, no la cantidad directa: los árboles no extrapolan a niveles de demanda que no vieron, y en validación eso bajó su error de 1.670 a 876 viajes por día.
- **Métrica:** error absoluto medio en viajes por día, porque es lo que necesita quien planifica bicis y personal. Se informa también el WAPE (error total sobre viajes totales) en lugar del error porcentual diario, que exagera los errores en días de pocos viajes.
- **Explicación:** cuánto sube el error si se mezcla al azar cada grupo de información, y cambios "qué pasa si" con una sola condición distinta.

| Modelo | Validación (MAE) | Prueba 2026 (MAE) | Prueba (WAPE) |
|---|---:|---:|---:|
| Mismo día de la semana anterior | 2.146 | 1.768 | 21,2 % |
| Promedio de las 4 semanas anteriores | 1.922 | 1.545 | 18,5 % |
| Regresión lineal (Ridge) | 1.016 | — | — |
| **Gradient boosting relativo al nivel reciente** | **876** | **802** | **9,6 %** |

El Ridge de la tabla (1.016) usa la configuración final: día anterior, mismo día de la semana anterior, promedio de 7 días y el mismo día de hace 2, 3 y 4 semanas (`reportes/evaluacion.json`, `validacion_mae` 1015,9). Con solo las tres primeras variables dio 1.123 en validación; esa es la cifra de la comparación en la que el gradient boosting sobre la cantidad directa de viajes dio 1.670.

## Cómo correrlo

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (source .venv/bin/activate en Linux/macOS)
pip install -r requirements.txt -r requirements-dev.txt

set PYTHONPATH=src                # Windows  (export PYTHONPATH=src en Linux/macOS)
python -m ecobici.datos           # descarga con curl los viajes y los cuenta por día
python -m ecobici.clima           # clima diario y feriados
python -m ecobici.modelo          # entrena, compara, evalúa y guarda modelos/modelo.pkl
python -m ecobici.sitio           # genera la demo en site/
pytest
```

## Estructura

```text
src/ecobici/datos.py    descarga y lectura de los archivos anuales (cada año cambia el formato)
src/ecobici/clima.py    clima de Open-Meteo y feriados
src/ecobici/modelo.py   variables, referencias, modelos, evaluación y explicación
src/ecobici/sitio.py    demo estática con escenarios precalculados
modelos/modelo.pkl      modelo entrenado
reportes/               evaluación (JSON) y predicciones de 2026 (CSV)
web/                    página de la demo
```

## Límites

- Usa el clima observado del día. En uso real se le daría el pronóstico del tiempo, que agrega su propio error.
- No conoce paros de transporte, cortes ni eventos, así que falla en días atípicos como el récord del período (17.278 viajes el 11/4/2024), cuya causa no está en los datos.
- La demanda de días anteriores es la información que más pesa, y el error se midió para el día siguiente; para varias semanas adelante habría que entrenar otro modelo.

## Licencia

El código está bajo licencia [MIT](LICENSE). Los viajes son de Buenos Aires Data (CC-BY-2.5-AR) y el clima de [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0, atribución: *Weather data by Open-Meteo.com*).
