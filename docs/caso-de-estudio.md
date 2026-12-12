# ¿Cuántos viajes en EcoBici habrá mañana?

**Resultado en una frase:** un modelo entrenado con 15 millones de viajes reales pronostica la demanda del día siguiente con un error promedio de 802 viajes (9,6 %), la mitad que la mejor referencia simple, y muestra que un feriado baja la demanda un 47 % y una lluvia de 10 mm un 31 %.

**Rol / Stack / Contexto:** proyecto propio, de punta a punta (datos, modelo, evaluación, demo). Python (pandas, scikit-learn), Plotly.js, GitHub Pages. Datos abiertos de Buenos Aires y de Open-Meteo.

## Problema y métrica de éxito

Un sistema de bicis compartidas necesita saber cuántos viajes habrá mañana para repartir bicis y personal. La pregunta: cuántos viajes habrá en toda la ciudad y qué los mueve más, el clima, el día de la semana o los feriados.

La métrica es el error absoluto medio en viajes por día: se lee directo ("le erra por unas 800 bicis") y es la unidad en la que se planifica. El porcentaje se informa sobre el total de viajes (WAPE) y no día por día, porque en un día de lluvia con pocos viajes un error chico parece enorme en porcentaje. El éxito se mide contra referencias simples: si el modelo no les gana, no sirve.

## Datos

- 15.052.227 viajes de EcoBici del 1/1/2022 al 30/11/2026 (Buenos Aires Data, CC-BY-2.5-AR), 1.795 días sin huecos.
- Clima diario de Open-Meteo (CC BY 4.0): máxima, mínima, lluvia y viento.
- Feriados de Argentina: 99 días en el período.

## Limpieza y transformación

- Cada año el archivo cambia de formato: columnas de índice que aparecen y desaparecen, comillas, una marca BOM al inicio, el sufijo "BAEcobici" en los identificadores y la duración con separador de miles. Se leen solo tres columnas normalizadas, con un test por formato.
- Los archivos pesan entre 700 y 870 MB descomprimidos, así que se leen por partes sin descomprimir. Hubo una sola fila repetida.
- El servidor de la Ciudad rechaza el cliente HTTP de Python (responde 503 con cualquier identificación), pero no a curl; la descarga se hace con curl.

## Análisis o modelo

Corte en el tiempo: entrenamiento hasta junio de 2025, validación en el segundo semestre de 2025 y prueba en 2026, medida una sola vez al final.

- Referencias: repetir el mismo día de la semana anterior (error de 1.768 viajes en 2026) y promediar las 4 semanas anteriores (1.545).
- El gradient boosting sobre la cantidad de viajes perdió en validación contra una regresión lineal (1.670 contra 1.123 viajes de error). La hipótesis: los árboles no extrapolan a niveles de demanda que no vieron, y 2024-2025 tuvo más viajes que los años de entrenamiento. Al pronosticar la relación entre el día y su nivel reciente, el error bajó a 876 y ganó la validación.

## Resultado y recomendación

En 2026 el modelo erra 802 viajes por día (9,6 %), 48 % menos que la mejor referencia. Lo que más pesa es la demanda de las semanas anteriores en el mismo día de la semana, que ya trae el patrón semanal y la temporada; sobre esa base, los feriados (−47 %), la lluvia (−31 % con 10 mm, −40 % con 30 mm) y la temperatura (−15 % tanto con 12 °C como con 35 °C) explican cuánto se aparta cada día.

Para operar el sistema, el modelo alcanza para planificar el día siguiente; el paso siguiente sería pronosticar por estación para reponer bicis.

## Desafíos y decisiones

- **No mezclar pasado y futuro.** Todas las variables miran solo días anteriores (hay un test que lo verifica) y 2026 se usó una sola vez.
- **Escenarios honestos.** Se descartó mostrar "qué pasa si fuera sábado": cambiaría el día pero dejaría la demanda previa de otro día de la semana, un caso que no puede pasar.
- **Demo sin servidor.** El pronóstico de cada día de 2026 se precalculó para cada combinación de lluvia, temperatura y feriado; la página interpola, así que se puede probar sin instalar nada.

## Qué haría distinto

- Usar el pronóstico del tiempo de ese momento en lugar del clima observado, para medir el error tal como sería en uso real.
- Sumar un calendario de paros y eventos: los días atípicos son los errores más grandes.

## Links

Demo: https://nachomuesa.github.io/portfolio-demanda-ecobici/ · Código: https://github.com/NachoMuesa/portfolio-demanda-ecobici
