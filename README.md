# FES Aragón en 3D

Recorrido 3D del campus de la **FES Aragón (UNAM)** que corre en el navegador con three.js. Puedes verlo desde arriba o bajar a caminar entre los edificios, en computadora o en celular.

**Demo:** https://fes-aragon.arturoocampo.com

![Vista aérea del campus](docs/preview.jpg)

El modelo no se dibujó a mano. Se generó casi por completo de forma automática a partir de datos abiertos:

- **Edificios, calles y canchas:** OpenStreetMap.
- **Piso y techos:** una foto satelital.
- **Suelo en 3D:** los cajones, camellones, andadores y áreas verdes se reconocen en esa misma foto y se construyen como geometría. Hay autos en el 60 % de los cajones.
- **Árboles:** un mapa global de altura de árboles.
- **Detalles del campus:** las fachadas de los edificios A, el monumento de Las Torres, bancas, jardineras, estaciones de reciclaje, señalética y marcas de punto de reunión. Se modelaron a partir de fotos de Google Maps, que sirven solo como referencia visual: no se copia ninguna foto.
- **Materiales:** texturas libres.
- **Armado:** un pipeline en Python y Blender junta todo y exporta los modelos que usa el visor web.

Todo el proceso se hizo con **Claude Code**, el asistente de programación de Anthropic. Claude Code buscó las fuentes de datos, escribió los scripts, controló Blender por **MCP**, probó el visor en un navegador y lo desplegó. El detalle está en [Cómo se hizo](#cómo-se-hizo).

---

## Índice

1. [Cómo se usa](#cómo-se-usa)
2. [Cómo se hizo](#cómo-se-hizo)
3. [Fuentes de datos](#fuentes-de-datos)
4. [El suelo en 3D](#el-suelo-en-3d)
5. [El campus de cerca](#el-campus-de-cerca)
6. [El pipeline, paso por paso](#el-pipeline-paso-por-paso)
7. [El visor web](#el-visor-web)
8. [Problemas que hubo que resolver](#problemas-que-hubo-que-resolver)
9. [Estructura del repositorio](#estructura-del-repositorio)
10. [Verlo en tu computadora](#verlo-en-tu-computadora)
11. [Regenerar el modelo](#regenerar-el-modelo)
12. [Ajustar el modelo](#ajustar-el-modelo)
13. [Despliegue](#despliegue)
14. [Límites conocidos](#límites-conocidos)
15. [Cómo mejorarlo](#cómo-mejorarlo)
16. [Créditos y licencias](#créditos-y-licencias)

---

## Cómo se usa

| | Computadora | Celular |
|---|---|---|
| **Vista aérea** | Arrastrar para mover, clic derecho para girar, rueda para acercar | Un dedo mueve el mapa; dos dedos acercan y giran |
| **Bajar a caminar** | Botón **Caminar** o **doble clic** en el suelo | Botón **Caminar** o **tocar dos veces** el suelo |
| **Caminar** | `W A S D` o flechas, `Shift` para correr | Joystick: pon el dedo en cualquier parte de la **mitad izquierda** y arrastra. Si lo llevas más allá del círculo, corres |
| **Mirar** | Clic en la vista para usar el mouse (`Esc` lo suelta), o arrastrar | Arrastra en la **mitad derecha** de la pantalla |
| **Ir a un punto** | **Doble clic** en el suelo; caminas solo hasta ahí | **Toca** el suelo; caminas solo hasta ahí |
| **Ir a un edificio** | Menú *Ir a un edificio* | Igual |
| **Teletransporte** | Clic en el minimapa | Toca el minimapa |
| **Cambiar de vista** | Tecla `V` | Botones del panel |

Los edificios, la reja, los troncos, los postes, los autos estacionados, el mobiliario, las jardineras y Las Torres tienen colisión: no se pueden atravesar. En los edificios A sí puedes entrar al pasillo de la planta baja, entre las columnas. Si tocas una fachada, caminas hasta quedar frente a ella.

<p>
  <img src="docs/caminar.jpg" alt="Caminando entre los edificios A" width="64%">
  <img src="docs/movil.jpg" alt="Vista en celular con el joystick" width="30%">
</p>

---

## Cómo se hizo

El objetivo era probar qué tan lejos se llega **sin modelar a mano**: un campus navegable que se parezca al real, con los árboles donde están, los edificios con su forma y su tipo de fachada, y los andadores en su lugar, usando solo lo que ya existe en la red.

### Herramientas

- **[Claude Code](https://claude.com/claude-code)** dirigió todo el trabajo desde la conversación:
  - Investigó qué datos abiertos había para el campus y los comparó contra la foto satelital.
  - Escribió todos los scripts de Python, el visor en three.js y el despliegue.
  - Revisó los resultados con capturas y corrigió lo que se veía mal: troncos demasiado gruesos, copas invisibles desde arriba, piso oscuro y borroso, entre otras cosas.
- **Servidores MCP** (Model Context Protocol), que le dan a Claude Code acceso directo a otras aplicaciones:
  - **Blender MCP:** ejecuta Python dentro de un Blender abierto. Así se construyó la escena (fachadas, techos, casas, reja, árboles, postes), se exportó a glTF y se revisó con capturas del viewport (`look`).
  - **Navegador integrado de Claude:** abrió el visor en un servidor local y probó:
    - escritorio y celular (375×812) con toques simulados;
    - el joystick, tocar para caminar y el doble toque;
    - la consola de errores, los cuadros por segundo y los triángulos por cuadro.
  - **Claude Artifacts:** publicó una primera vista previa privada del visor. Ahí se encontraron las reglas de seguridad (CSP) que obligaron a cargar los modelos de otra forma (ver [Problemas](#problemas-que-hubo-que-resolver)).
  - **Affinity** estaba disponible para editar imágenes, pero no hizo falta: todas las texturas se generaron por código.
- **Python 3** con `numpy`, `shapely`, `rasterio` y `pillow` para datos y texturas, y `opencv` para leer los estacionamientos en la foto satelital.
- **Blender 5.0** para la geometría y la exportación a glTF.
- **three.js 0.180** para el visor web.
- **Coolify** (Docker + Traefik) y **Cloudflare DNS** para producción.

### Proceso

1. **Investigación de fuentes.** Se revisó qué había en OpenStreetMap para el campus (29 edificios con nombre y número de pisos, andadores, canchas, reja y accesos) y se comparó con la foto satelital. Para los árboles se usó el mapa de altura del dosel de Meta y WRI, que tiene resolución de 1 m y permite ubicar árboles individuales.
2. **Pipeline reproducible.** Cada paso es un script independiente que lee lo que dejó el anterior (ver [el pipeline](#el-pipeline-paso-por-paso)). Si cambia OpenStreetMap o se ajusta un parámetro, se vuelve a correr y sale un modelo nuevo.
3. **Fachadas procedurales.** No hay fotos de fachada para cada edificio, así que se tomó el estilo común del campus visto en fotos públicas (concreto gris estriado, franjas horizontales de ventanas, jardineras azules con borde amarillo) y se generó a partir de la huella de cada edificio. El estilo se aplica de forma uniforme, piso por piso y lado por lado.
4. **Iteración visual.** Cada cambio se revisó con capturas en Blender y en el navegador, desde arriba y a nivel de piso, y se corrigió hasta que se viera bien en ambos casos.
5. **Suelo construido.** En una segunda vuelta, el piso dejó de ser solo una foto pegada en un plano. Lo que se reconoce en la foto se construye en 3D: cajones con sus rayas, camellones, autos, andadores elevados y pasto. Ver [El suelo en 3D](#el-suelo-en-3d).
6. **Detalles con fotos de referencia.** En una tercera vuelta se usaron fotos de Google Maps del campus para modelar lo que se ve a nivel de piso: el diseño de los edificios A, Las Torres, el mobiliario y las marcas de piso. Las fotos, cómo se usaron y los pasos que se siguieron están en [El campus de cerca](#el-campus-de-cerca).
7. **Despliegue.** Primero como vista previa privada y luego en producción, en un contenedor nginx detrás de Traefik.

---

## Fuentes de datos

| Dato | Fuente | Licencia |
|---|---|---|
| Edificios (huella, nombre, pisos), calles, andadores, canchas, reja, accesos | [OpenStreetMap](https://www.openstreetmap.org/) vía la API de Overpass | ODbL |
| Foto satelital del piso y de los techos (≈0.28 m por píxel) | [Esri World Imagery](https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9) | Términos de uso de Esri |
| Posición y altura de cada árbol | [Meta y WRI, High Resolution Canopy Height Maps](https://registry.opendata.aws/dataforgood-fb-forests/) (1 m) | CC BY 4.0 |
| Texturas de asfalto, adoquín, pasto, concreto, tierra, muro y corteza | [Poly Haven](https://polyhaven.com/) | CC0 |
| Estilo de fachada (referencia visual, no se copian las fotos) | Fotos del campus en Wikimedia Commons | — |
| Diseño de los edificios A, Las Torres, mobiliario, jardineras y marcas de piso (referencia visual, no se copian las fotos) | Fotos del campus en Google Maps | — |

**Resultado:**
- 455 edificios: 29 del campus y 426 casas de contexto alrededor.
- 381 tramos de calles y andadores.
- 22 accesos en la reja.
- 27 etiquetas.
- 2,634 árboles, 1,622 de ellos dentro del campus.
- 2 estacionamientos con 1,106 cajones, 13 camellones y 664 autos.
- 18,140 m² de andadores elevados, 3.3 hectáreas de plazas y patios y unas 22 hectáreas de pasto 3D.
- 12 edificios A de tres pisos con su diseño propio, y el monumento de Las Torres.
- 39 jardineras y 30 puntos de reunión encontrados en la foto.
- 132 luminarias, 211 bancas, 25 estaciones de reciclaje, 36 mesas de ajedrez y 28 señales.

---

## El suelo en 3D

En la primera versión el piso era la foto satelital teñida sobre un plano. Se veían las rayas de los cajones y los autos estacionados, pero planos y borrosos, y de cerca se notaba. Ahora lo que se reconoce en la foto se construye:

| En la foto | En el modelo | De dónde sale |
|---|---|---|
| Rayas de los cajones | 1,304 rayas pintadas que forman 1,106 cajones | Detectadas en la foto ([paso 3b](#03b_parkingpy-cajones-camellones-y-autos)) |
| Camellones entre filas | 13 camellones de 15 cm con guarnición amarilla | Detectados en la foto (paso 3b) |
| Autos estacionados | 664 autos de 3 modelos y 10 colores, en el 60 % de los cajones | Colocados al azar en los cajones detectados (paso 3b) |
| Andadores y plazas | 18,140 m² elevados 12 cm, con guarnición de concreto | OpenStreetMap ([paso 3c](#03c_groundpy-andadores-y-mapa-de-detalle)) |
| Áreas verdes | Pasto 3D en unas 22 ha, verde o seco según la foto | Mapa de densidad sacado de la foto (paso 3c) |
| Patios y plazas sin mapear | 3.3 ha de adoquín, sin pasto | Piso gris de la foto y frente de los edificios A (paso 3c) |
| Asfalto de los estacionamientos | Asfalto limpio, sin las rayas ni los autos de la foto | Máscara de los estacionamientos (paso 3c) |

![Suelo en 3D: estacionamiento, pasto, andador y vista aérea](docs/suelo3d.jpg)

**Por qué los autos no se detectan uno por uno.** Con 28 cm por píxel, un auto ocupa unos 16 × 6 píxeles, y uno blanco se confunde con una guarnición o con el piso claro. Los cajones, en cambio, siguen un patrón regular que sí se puede encontrar. Así que se detectan los cajones y el 60 % se llena al azar, con semilla fija para que el resultado no cambie entre corridas. Los cajones con un árbol encima se dejan vacíos.

![Detección: foto satelital contra cajones, camellones y autos](docs/deteccion_cajones.jpg)

---

## El campus de cerca

![Antes y ahora: el edificio A4 desde el mismo punto, con la fachada genérica y con el diseño de los edificios A](docs/antes_despues.jpg)

Con el suelo resuelto, al caminar se notaba lo genérico: todos los edificios tenían la misma fachada y no había nada en los patios. Las fotos de Google Maps muestran que casi todo el campus repite unos pocos elementos, así que cada uno se modeló una vez y se colocó en todo el campus.

### Las fotos de referencia

Se usaron fotos del campus publicadas en Google Maps: fachadas de los edificios A (sobre todo A3 y A12), patios con su mobiliario, marcas de piso y el monumento de Las Torres. Sirvieron **solo como referencia visual**, para saber qué forma, color y tamaño aproximado tiene cada cosa y cómo se repite:

- Ninguna foto se copia, se recorta ni se pega en el modelo, y no están en el repositorio.
- Toda la geometría se modeló por código en Blender, y todas las texturas de estos detalles se dibujaron por código.
- Las medidas se estimaron con referencias conocidas en las fotos: una puerta mide unos 2.2 m, un escalón unos 18 cm y una persona 1.7 m. El largo y el ancho de cada edificio salen de OpenStreetMap.

### Cómo se hicieron, paso a paso

1. **Inventario.** En las fotos se apuntó cada elemento que se repite en el campus: el diseño de los edificios A, las bancas, las jardineras, las estaciones de reciclaje, la señalética, las luminarias, las mesas de ajedrez y las marcas de punto de reunión. Además, el monumento de Las Torres, que es único.
2. **Medidas y proporciones.** De cada elemento se sacaron sus medidas principales. Por ejemplo, en los edificios A: 3.6 m por piso, un pasillo de 2.3 m de fondo, columnas cada 7 m más o menos y un pretil de 1.05 m. En Las Torres, el número y la forma de las hojas. Su altura se estimó por la sombra en la foto satelital.
3. **Dónde va cada cosa** ([paso 3d](#03d_detailspy-detalles-del-campus)):
   - Lo que se ve desde arriba se busca en la foto satelital: las jardineras y las marcas de punto de reunión. Las Torres y un punto de reunión vienen de OpenStreetMap.
   - Lo que no se distingue desde arriba (bancas, botes, mesas, señales y luminarias) se coloca con reglas que imitan lo que se ve en las fotos: bancas atrás de los edificios A, reciclaje junto a la escalera, señales en los cruces y luminarias a lo largo de los andadores.
   - En cada edificio A se calcula de qué lado está el pasillo (el que mira al patio) y en qué extremo va la escalera.
4. **Texturas dibujadas por código** ([paso 4](#04_texturespy-texturas)): concreto con tablas en diagonal, concreto pintado, puerta azul, los letreros A1 a A12, las placas de la señalética y la marca de punto de reunión.
5. **Modelos en Blender, también por código** ([paso 5](#05_blender_buildpy-construir-la-escena-en-blender-por-mcp)), con Claude Code controlando Blender por MCP. `a_block` arma cada edificio A y `las_torres` el monumento. Cada pieza de mobiliario tiene un modelo que el visor repite.
6. **Al visor** (pasos [6](#06_blender_exportpy-exportar-a-gltf) y [7](#07_viewer_datapy-datos-ligeros-para-el-visor)). El mobiliario se dibuja con instancias: unas 430 piezas en 12 draw calls. Todo tiene colisión, salvo el pasillo de los edificios A, por donde se puede caminar.
7. **Comparar y corregir.** Se recorrió el modelo desde puntos de vista parecidos a los de las fotos y se corrigió lo que no coincidía. Por ejemplo:
   - las bancas de atrás de los edificios A miraban hacia el muro;
   - los edificios A salían con 2 pisos, como dice OpenStreetMap, pero son de 3. Ahora tienen tres pisos y una escalera de ida y vuelta que llega a los dos de arriba;
   - la escalera nueva es más ancha y chocaba con una jardinera junto al A6, así que la jardinera se recortó de ese lado.

### Qué hay en el modelo

| En las fotos | En el modelo | Dónde |
|---|---|---|
| Los edificios A1 a A12, de tres pisos: pasillo abierto hacia el patio con columnas y pretil, puertas azules, ventanas entre aletas de concreto atrás, muros de los extremos de concreto con tablas en diagonal y el nombre del edificio | Un diseño propio para los 12 edificios A, con una escalera de acero azul de ida y vuelta y pasamanos amarillo en un extremo | `a_block` en el paso 5 |
| Las Torres, el monumento del campus | Seis hojas de concreto que salen de un espejo de agua, con el canto interior rojo. La más alta mide unos 20 m | `las_torres` en el paso 5 |
| Jardineras azules con borde amarillo | 39 jardineras en su lugar, con arbustos | Encontradas en la foto ([paso 3d](#03d_detailspy-detalles-del-campus)) |
| Punto de reunión: cuadro verde con flechas blancas pintado en el piso | 30 marcas en su lugar | Encontradas en la foto y en OpenStreetMap (paso 3d) |
| Bancas de herrería azul | 211 bancas: atrás de los edificios A, junto a las jardineras y a lo largo de los andadores | Reglas del paso 3d |
| Estación de reciclaje: cinco botes de colores bajo un marco azul | 25 estaciones, junto a la escalera de cada edificio A y a la entrada de otros edificios | Reglas del paso 3d |
| Mesas de ajedrez de concreto con cuatro bancos | 36 mesas en las plazas más amplias | Reglas del paso 3d |
| Señalética azul con placas blancas | 28 señales en los cruces de andadores | Reglas del paso 3d |
| Luminarias azul marino con farol redondo | 132 luminarias cada 26 m a lo largo de los andadores | Reglas del paso 3d |
| Patios de adoquín entre los edificios A | 3.3 ha de plazas pavimentadas, sin pasto | Paso 3c |

<p>
  <img src="docs/edificio_a.jpg" alt="Edificio A2: tres pisos, escalera de acero azul de ida y vuelta y letrero en el muro del extremo" width="49%">
  <img src="docs/patio.jpg" alt="Patio entre edificios A con mesa de ajedrez, estación de reciclaje y jardineras" width="49%">
</p>
<p>
  <img src="docs/torres.jpg" alt="Las Torres a nivel de piso" width="49%">
  <img src="docs/torres_aerea.jpg" alt="Las Torres y su plaza desde arriba" width="49%">
</p>

*Arriba: el edificio A2, con su escalera y su letrero, y un patio entre edificios A. Abajo: Las Torres a nivel de piso y desde arriba.*

![Mobiliario: banca, estación de reciclaje, mesa de ajedrez, señalética, jardinera con arbustos y punto de reunión](docs/mobiliario.jpg)

**Qué es dato y qué es estimado.** Las jardineras y las marcas de punto de reunión se encontraron en la foto satelital, y Las Torres salen de OpenStreetMap. Las bancas, botes, mesas, señales y luminarias siguen lo que se ve en las fotos, pero su lugar exacto lo deciden reglas: separación, lados de los andadores, cruces y espacio libre. Ninguna pieza queda encima de un edificio, un estacionamiento, un árbol o una jardinera.

---

## El pipeline, paso por paso

Todo vive en [`pipeline/`](pipeline/).

**Coordenadas:** metros sobre un plano local centrado en el campus, con `x` = este y `y` = norte. En Blender `z` es arriba; en three.js `y` es arriba y `z` = −norte. El área cubre 1,120 × 840 m. La proyección está en `common.py`: es una equirectangular local con origen en 19.4748° N, 99.0432° O, suficiente para un área de ese tamaño.

### `00_osm_download.py`: descargar OpenStreetMap

- **Qué hace:** pide a Overpass todos los nodos, vías y relaciones del recuadro `19.4709, -99.0487, 19.4787, -99.0378`, con etiquetas y geometría.
- **Reintentos:** los servidores públicos de Overpass fallan seguido (errores 502 y 504), así que el script prueba tres servidores espejo y repite con pausas crecientes.
- **Sale:** `data/osm_raw.json`.

### `01_osm.py`: interpretar el mapa

Convierte el JSON crudo en `data/campus.json`, con geometría limpia y lista para construir.

- **Edificios del campus** (los que caen dentro del polígono del campus, la vía OSM 83589558):
  - Altura = `pisos × 3.6 m + 0.9 m` de pretil.
  - Si el edificio no tiene `building:levels`, se estiman 1 o 2 pisos según su área.
  - Los edificios A (`A_BLOCK`, de A1 a A12) llevan 3 pisos. OpenStreetMap los marca con 2.
- **Excepciones por nombre** en el diccionario `OVERRIDES`:
  - Teatro: 12 m, sin ventanas.
  - Gimnasio: 10 m, ventanas altas.
  - CIMA: 3 pisos de 4.4 m, color arena.
  - Biblioteca: 2 pisos de 4.2 m.
  - También hay ajustes para Enfermería, Usos Múltiples y otros.
- **Casas de contexto:** de 1 a 3 pisos de 2.8 m, al azar pero con semilla fija, y uno de 8 colores de fachada típicos de la zona.
- **Calles y andadores:**
  - El ancho depende del tipo de vía: primaria 16 m, secundaria 14 m, residencial 8 m, etc. Si la vía trae la etiqueta `width`, se usa esa.
  - El material sale de la etiqueta `surface` (asfalto, adoquín o concreto). Sin ella, los peatonales son adoquín y el resto asfalto.
- **Canchas:** polígonos `leisure=pitch`. El material se decide en el paso 2.
- **Reja:** el contorno del campus menos las aberturas donde lo cruza una calle o andador, o donde hay una puerta (`barrier=gate`).
- **Etiquetas:** el nombre de cada edificio, en su centro.
- **Geometría:** se limpia con `shapely`. Los anillos se orientan (exterior antihorario, huecos horario) para que Blender genere bien los techos con patio.

### `02_imagery.py`: foto satelital y máscaras de piso

- **Mosaico:** baja los mosaicos de Esri World Imagery en zoom 19, arma un mosaico y lo recorta al área exacta del modelo: 4000 × 3000 px, unos 0.28 m por píxel (`textures/satellite.jpg`). Los mosaicos se guardan en caché (variable `TILE_CACHE`) para no descargarlos otra vez.
- **Máscaras de material:** dibuja un mapa de etiquetas por prioridad (asfalto, adoquín, pasto, concreto, pasto deportivo) y lo separa en dos imágenes RGB:
  - `splat_a.png`: R = asfalto, G = adoquín, B = pasto.
  - `splat_b.png`: R = concreto, G = pasto deportivo, B = huellas de edificios.
  - Se suavizan un poco para que los bordes no se vean pixelados.
- **Canchas:** cada cancha se clasifica por el color promedio de la foto en pasto sintético, concreto o tierra.

### `03_trees.py`: árboles desde el mapa de altura del dosel

- **Datos:** lee solo la ventana del campus del mosaico `023310033.tif` (Meta y WRI, 1 m por píxel) directo desde S3 con `rasterio` y `/vsicurl`, sin bajar el archivo completo.
- **Detección:** cada **máximo local** de altura ≥ 3 m en un radio de unos 3.5 m es un árbol.
- **Copa:** el radio sale del área del dosel alrededor del máximo, limitado entre 1.4 y 6 m.
- **Especie:** heurística.
  - Árboles altos (≥ 8 m) con copa esbelta, o el 35% de los altos: conífera (casuarina o pino).
  - 7% del resto: jacaranda.
  - Lo demás: fronda (fresno y similares).
- **Filtro:** se quitan los puntos que caen dentro de un edificio.
- **Sale:** `data/trees.json`, con filas `[x, y, altura, radio, especie]`: 2,634 árboles.

### `03b_parking.py`: cajones, camellones y autos

Lee los estacionamientos en la foto satelital con OpenCV y arma `data/parking.json`.

- **Estacionamientos:** los polígonos `amenity=parking` de superficie dentro del campus con más de 400 m². Son dos: el de profesores y el de alumnos.
- **El problema:** a 28 cm por píxel, una raya pintada mide un píxel de ancho. Sola no se puede trazar, pero las rayas son regulares: paralelas, de unos 5 m de largo y separadas unos 2.4 m. El método busca ese patrón:
  1. **Girar.** Cada estacionamiento se gira para que sus filas queden horizontales. La dirección sale de los pasillos de OpenStreetMap (`service=parking_aisle`) o, si no hay, del lado largo del polígono.
  2. **Muestrear.** La foto se lee al doble de resolución (14 cm por píxel), en el canal de luminosidad L de CIELAB.
  3. **Enderezar.** Hay cajones en diagonal, así que la imagen se inclina (*shear*) de −60° a 60° cada 3°, hasta que las rayas quedan verticales.
  4. **Filtro de crestas.** Para cada inclinación se calcula el promedio de una franja vertical de 3 m menos el de las franjas vecinas a ±0.4 m. Solo se conservan los máximos locales que pasan de un umbral, y una apertura morfológica vertical de 1.6 m borra lo que no es una línea larga.
  5. **Filas.** En bloques de 30 m se escoge la inclinación que deja más crestas en pie. Las filas de cajones son las bandas donde se acumulan. Una banda más honda que un cajón se corta en su punto más débil, que es el camellón o la raya de fondo compartida. Cada fila puede corregir la inclinación del bloque si otra le queda claramente mejor.
  6. **Divisiones.** Los picos a lo largo de cada fila son las rayas. Si falta una, tapada por un árbol, un auto o una sombra, se repone donde el espaciado dice que debería estar, hasta 3 cajones seguidos. Una fila con menos de 4 rayas en 30 m, o con rayas a distancias al azar, se descarta.
  7. **Orientación.** El lado oscuro de la fila es el pasillo: de ahí sale hacia dónde mira cada cajón.
  8. **Repetidos.** Los bloques se traslapan y pueden encontrar el mismo cajón dos veces. Un `STRtree` quita los que se encimen y conserva el que tiene más rayas de apoyo.
- **Camellones:** donde dos filas se tocan de espaldas, se mide en la foto la franja clara (beige) que queda entre ellas. Los pedazos se unen y se vuelven franjas rectas de 1 a 2.6 m de ancho.
- **Autos:**
  - 3 modelos: sedán 45 %, hatchback 30 % y camioneta 25 %.
  - 10 colores con pesos parecidos a los de un estacionamiento real: blanco, plata, gris y negro suman el 73 %.
  - El 80 % se estaciona de frente. Cada auto lleva un pequeño desvío de posición y de ángulo para que no se vean alineados a la perfección.
  - Ocupación (`OCCUPANCY`) del 60 % y semilla fija (`SEED`).
- **Sale:** `data/parking.json`, con estacionamientos, camellones, rayas, cajones y autos. Con `--debug` también dibuja el resultado sobre la foto.
- **Resultado:** 1,106 cajones (mediana de 2.43 × 5.46 m), 1,304 rayas, 13 camellones y 664 autos.

### `03c_ground.py`: andadores y mapa de detalle

- **Andadores elevados:**
  - Son todas las superficies pavimentadas de OpenStreetMap dentro del campus (andadores con su ancho, plazas, concreto), menos edificios, calles, estacionamientos y canchas.
  - Se simplifican a 10 cm y se descartan las piezas de menos de 4 m².
  - Resultado: 18,140 m² en 6 piezas.
- **Camellones:** cada franja del paso 3b se vuelve un polígono con su ancho.
- **Sale `data/ground3d.json`**, que el paso 5 extruye.
- **Plazas y patios.** OpenStreetMap no dibuja los patios de adoquín entre los edificios A, y ahí crecía pasto 3D. Se reconocen así:
  - Suelo del campus sin mapear que en la foto es claro y gris neutro (canales a\* y b\* de CIELAB cerca de cero), limpiado con aperturas y cierres morfológicos.
  - Más el frente de cada edificio A: 14 m delante del pasillo y 3 m alrededor.
  - Menos el pasto verde intenso de la foto, los edificios, las calles, los estacionamientos y las canchas.
  - Resultado: 3.3 ha en 191 piezas, guardadas también en `ground3d.json` (`plazas`).
- **Sale `textures/ground_detail.png`** (0.7 m por píxel, 1600 × 1200), un mapa con cuatro canales:
  - **R, estacionamiento** (sin los camellones): ahí el visor cambia la foto por asfalto limpio.
  - **G, densidad del pasto.** Sale del exceso de verde de la foto (`g − max(r, b)`), con un mínimo de 0.38 para que también haya pasto seco. Se apaga en la tierra clara, como las veredas que abre la gente al cortar camino, y solo existe en suelo sin pavimentar ni plaza.
  - **B, verdor:** 0 es paja seca y 1 es pasto verde.
  - **A, plaza:** `255 − 127 × plaza`. Nunca llega a 0, porque algunos navegadores descartan el color de los píxeles totalmente transparentes.

### `03d_details.py`: detalles del campus

Arma `data/details.json` con todo lo que el paso 5 construye y el visor instancia. Cada pieza es `[x, y, rumbo, altura de la base]`; la base sube 12 cm si la pieza está sobre un andador.

- **Edificios A:** `common.a_blocks()` toma los edificios cuyo nombre empieza con `A` y un número, y calcula el rectángulo mínimo de cada uno. El pasillo va del lado largo que mira hacia los demás edificios A cercanos, que es donde está el patio. La escalera va en el extremo más cercano a ellos.
- **Las Torres:** centro y radio del polígono "Las Torres" de OpenStreetMap.
- **Puntos de reunión:** en la foto son cuadros claros de unos 2.5 m con flechas oscuras adentro. Se buscan manchas claras de 6 a 13 píxeles con al menos 4 huecos y piso oscuro alrededor, fuera de edificios, calles, estacionamientos y canchas. Se suma el punto `emergency=assembly_point` de OpenStreetMap.
- **Jardineras:** manchas más terrosas o más claras que su entorno (contra la mediana de 31 píxeles alrededor), de 3.5 a 45 m², casi rectangulares y rodeadas de plaza en al menos un 60 %. Si una jardinera choca con la escalera de un edificio A, que es estimada, se recorta de ese lado hasta dejar 20 cm libres.
- **Luminarias:** cada 26 m a lo largo de los andadores, alternando lados.
- **Estaciones de reciclaje:** frente al pasillo de cada edificio A, junto a la escalera, y a 6.5 m de la mitad del lado largo de los otros edificios.
- **Bancas:** cada 10.8 m atrás de cada edificio A, una junto a cada jardinera y cada 20 a 30 m a lo largo de los andadores, mirando hacia ellos.
- **Mesas de ajedrez:** en la parte de las plazas a más de 2.6 m de su borde, separadas al menos 14 m, hasta 36.
- **Señales:** en los cruces donde se juntan tres o más andadores, a no menos de 40 m una de otra.
- **Espacio libre:** cada pieza revisa que su huella no toque edificios, estacionamientos, árboles, jardineras, marcas, el pie de las escaleras ni la entrada a los pasillos, ni otra pieza ya colocada.
- Con `--debug` dibuja todo sobre la foto en `data/details_debug.jpg`.

### `04_textures.py`: texturas

- **De [Poly Haven](https://polyhaven.com/) (CC0), por su API:**
  - `asphalt_07`, `herringbone_pavement_04` (adoquín), `leafy_grass`, `concrete_floor_01`, `grass_path_2` (tierra), `concrete_wall_008` y `bark_platanus`.
  - Se reescalan y se guardan como `ground_*_diff.jpg` y `ground_*_nor.jpg`.
- **Dibujadas por código** con `numpy` y `PIL`, a partir de lo que se ve en las fotos del campus:
  - **Concreto estriado:** losetas de 2 m con estrías cada 10 cm, más su mapa de normales para que la luz las marque. Hay una versión gris y otra arena.
  - **Franja de ventanas:** 4.8 × 1.8 m, cuatro paneles con cancel oscuro y reflejo de cielo.
  - **Puerta, reja** (barrotes con transparencia), **jardinera** azul con borde amarillo.
  - **Follaje:** grupos de hojas con transparencia para tres especies. La jacaranda lleva un 30% de flor morada.
  - **Corteza encalada:** la base del tronco pintada de blanco, como se acostumbra en México.
  - **Detalles del campus** (paso 3d):
    - concreto con tablas en diagonal, en paneles de 4 m con su mapa de normales; se alternan en espejo para formar el patrón en V de los extremos de los edificios A;
    - concreto pintado para pasillos, columnas y pretiles;
    - puerta azul;
    - letreros A1 a A12 en un atlas de 4 × 3;
    - placas de la señalética con flechas;
    - la marca de punto de reunión.

### `05_blender_build.py`: construir la escena en Blender (por MCP)

Corre dentro de Blender y arma colecciones `Campus`, `Context`, `Fence`, `Ground` y `Assets`.

- **Fachadas procedurales.** Cada lado de cada edificio se recorre piso por piso:
  - Antepecho a 0.9 m, cerramiento a 2.7 m y márgenes en las esquinas de `min(1.6 m, 14% del lado)`.
  - Entre esos límites, ventanas **hundidas**, con vidrio y mochetas, para que tengan profundidad real y no sean solo textura.
  - Entre pisos, franjas lisas de concreto.
  - Las coordenadas UV van en metros, así que la textura conserva su escala en edificios de cualquier tamaño.
- **Accesos:** en el lado más largo de cada edificio se colocan una puerta, una marquesina y dos jardineras.
- **Edificios A** (`a_block`), con el marco de `details.json`:
  - Tres pisos de 3.6 m. Pasillo abierto de 2.3 m de fondo en cada piso; los de arriba llevan losa y un pretil pintado de 1.05 m.
  - Columnas cada 7.2 m. En cada tramo, una puerta azul y una ventana hundida en el muro del fondo del pasillo.
  - Atrás, franjas de ventanas entre aletas de concreto cada 3.6 m.
  - Extremos sin ventanas, de concreto con tablas en diagonal, y el letrero con el nombre del edificio.
  - Escalera de acero azul de ida y vuelta, en dos carriles pegados al muro del extremo: 10 escalones hasta un descanso y 10 de regreso hasta el pasillo, una vez por cada piso de arriba. Lleva postes, pasamanos y una barra amarilla.
- **Techos:** se triangulan con `tessellate_polygon`, que respeta patios interiores, y se texturizan con la propia foto satelital. Así se ven los domos, tinacos y manchas reales.
- **Casas:** cajas con muros de color y techo de la foto.
- **Reja:** planos con la textura de barrotes, siguiendo los tramos del paso 1.
- **Suelo construido** (colección `Ground`), a partir de `ground3d.json` y `parking.json`:
  - `Andadores`: losas de 12 cm de alto con guarnición de concreto. La cara de arriba lleva UV de la foto satelital, y en el visor usa el mismo shader que el piso: el andador sube sin cambiar de color.
  - `Camellones`: 15 cm de alto, con guarnición amarilla.
  - `Lineas_cajones`: las rayas, de 12 cm de ancho, a 1.2 cm sobre el piso.
- **Árboles:** tres modelos unitarios para instanciar.
  - Tronco de 7 segmentos.
  - Copa hecha de unas 40 tarjetas de follaje cruzadas, más dos tarjetas horizontales arriba para que se vea llena desde el aire.
  - Las **normales de la copa apuntan hacia afuera** desde su centro (custom split normals), para que se ilumine como volumen y no como planos sueltos.
- **Las Torres** (`las_torres`): seis hojas de 0.56 m de grueso, de 16 a 20 m de alto, que se adelgazan hacia arriba, con el canto interior rojo, dentro de un espejo de agua con borde de 45 cm.
- **Jardineras y puntos de reunión** (`plaza_details`): las jardineras miden 50 cm de alto, con costados azules, borde amarillo y tierra; las marcas son cuadros de 2.4 m a 1.2 cm sobre el piso.
- **Mobiliario a tamaño real**, para instanciar:
  - luminaria azul marino de 4.9 m con farol redondo;
  - banca de herrería de 1.8 m;
  - estación de reciclaje con cinco botes (verde, azul, amarillo, gris y rojo);
  - mesa de ajedrez con cuatro bancos;
  - poste de señalética con cuatro placas.
- **Arbusto:** un árbol pequeño de 18 tarjetas, para las jardineras.
- **Autos:** sedán, hatchback y camioneta, de 184 triángulos cada uno y a tamaño real.
  - La carrocería y la cabina se extruyen desde su perfil lateral, con cofre, cajuela y la caída del medallón.
  - Llevan vidrios, cuatro ruedas, faros y calaveras.
  - Cada parte tiene su material, para que el visor pinte solo la carrocería.

### `06_blender_export.py`: exportar a glTF

- **`models/city.glb`:** edificios, casas, reja, el suelo construido, Las Torres, las jardineras y las marcas de punto de reunión. Los techos y la cara de arriba de los andadores usan la foto satelital de 4 MB, pero el visor ya la carga para el piso. Por eso, durante la exportación, todos los materiales con esa foto se cambian por una imagen de 4 × 4 px y el visor la reasigna al cargar.
- **`models/assets.glb`:** los tres árboles y el arbusto (en el origen y con tamaño unitario), y el mobiliario y los tres autos (a tamaño real).
- **Escena de trabajo:** se guarda en `blender/fes_aragon.blend`.

### `07_viewer_data.py`: datos ligeros para el visor

- **`data/viewer.json`:** huellas y alturas (para colisiones), reja, andadores, etiquetas y autos (`[x, y, rumbo, modelo, color]`).
- **Detalles** (`details` en `viewer.json`):
  - una lista por modelo de mobiliario;
  - las jardineras y los arbustos que van en ellas;
  - Las Torres;
  - las colisiones de los edificios A: el contorno sin el pasillo, para poder entrar, más cada columna y cada escalera.
- **Brillo de cada textura de piso:** el shader lo usa para mantener los colores de la foto satelital y agregar el detalle de la textura.
- **Tono del asfalto de los estacionamientos:** la mediana de los píxeles oscuros de la foto dentro de ellos. Con ese tono el visor pinta el asfalto limpio.
- **Minimapa:** `textures/satellite_small.jpg`.
- **Modelos en JSON:** convierte los `.glb` a glTF en JSON (`models/city.json` y `models/assets.json`), con el binario incrustado en base64. Así se pueden servir en hosts que no aceptan `.glb`.

---

## El visor web

Son dos archivos: [`index.html`](index.html) (interfaz) y [`app.js`](app.js) (≈950 líneas). No hay paso de compilación: three.js se carga desde jsDelivr con un *import map*.

### Carga

- **Un solo `Promise.all`** baja datos, texturas y modelos, con una barra de progreso.
- **Modelos:** se leen como JSON y se **reconstruye el GLB en memoria** para entregárselo a `GLTFLoader.parseAsync`.
- **Peso total:** unos 14.4 MB (≈10.2 MB con gzip). El mapa de detalle del suelo pesa 1.4 MB, y las texturas de los edificios A y el mobiliario suman 0.8 MB.

### Piso

Es un solo plano con un shader propio (`onBeforeCompile` sobre `MeshStandardMaterial`):

- Mezcla las cinco texturas de piso según las máscaras `splat_a`/`splat_b`, repetidas a escala real.
- **Tiñe** cada textura con el color de la foto satelital en ese punto, con el brillo comprimido. Así se conserva el aspecto real (pasto seco, manchas, caminos de tierra) sin las sombras de árboles horneadas en la foto, que chocaban con las sombras en tiempo real.
- Decide entre pasto y tierra según el exceso de verde de la foto.
- **Se desvanece** a la foto satelital pura entre 90 y 380 m de la cámara: de lejos se ve la foto, de cerca la textura.
- **Coordenadas del mundo.** Las coordenadas de textura se calculan a partir de la posición en el mundo, no de la malla. Así el piso y la cara de arriba de los andadores leen la foto y las máscaras en el mismo punto, sin costuras.
- **Estacionamientos limpios.** Donde `ground_detail` marca estacionamiento, la foto se cambia por asfalto con el tono medido en el paso 7, porque las rayas y los autos ya son geometría. La foto solo se conserva donde es beige (tierra, parches), para que los autos blancos de la foto no dejen manchas bajo los autos 3D.
- **Plazas.** Donde el canal alfa de `ground_detail` marca plaza, el piso es adoquín teñido con el color de la foto.

### Árboles y mobiliario

- **Instancias:** `InstancedMesh`, un draw call por especie y por parte (tronco y copa).
- **Variación:** cada árbol toma su altura y radio de copa de los datos, con una rotación y un tono aleatorios pero estables.
- **Troncos:** se escalan aparte para que no engorden con la copa.
- **Mobiliario:** luminarias, bancas, estaciones de reciclaje, mesas y señales salen de `details` en `viewer.json`, un `InstancedMesh` por modelo y por material (12 draw calls para unas 430 piezas). Los arbustos de las jardineras se instancian como los árboles.
- **Marcas de piso:** usan `polygonOffset`, igual que las rayas de los cajones.

### Autos y rayas

- **Autos:** un `InstancedMesh` por modelo y por parte: 15 draw calls para los 664 autos. El color de cada auto se asigna a la carrocería con `setColorAt`. La pintura lleva algo de metal y el vidrio refleja el cielo.
- **Rayas:** usan `polygonOffset` para no parpadear contra el piso (*z-fighting*) y no proyectan sombra.

### Pasto 3D

- **Matas:** cada mata son 7 hojas, 21 triángulos. Una sola malla instanciada dibuja todas en un draw call.
- **Cuadrícula que sigue a la cámara:**
  - Las matas forman una cuadrícula fija en el mundo, cada 0.42 m en escritorio y cada 0.55 m en celular. La cuadrícula se desplaza con la cámara, pero cada mata sale de su celda, así que no cambia de lugar al caminar.
  - Cubre 26 m alrededor en escritorio (unas 12 mil matas) y 16 m en celular (unas 2,700), y se desvanece en el borde.
- **Todo en el *vertex shader*:**
  - Cada mata lee `ground_detail.png` en su posición (densidad y verdor) y la foto (brillo).
  - Con eso decide si existe, cuánto mide (de 10 a 34 cm) y su color, de paja seca a verde.
  - Las que no deben existir se reducen a un punto, en alto y en ancho, para que no queden hojas aplastadas en calles y estacionamientos.
  - Un balanceo leve de viento, que crece hacia la punta.
- **Solo al caminar.** Desde arriba no aporta: la foto ya muestra el pasto.

### Luz y sombras

- **Cielo:** degradado propio convertido en mapa de entorno (PMREM) para los reflejos de las ventanas.
- **Sol:** luz direccional con sombras. La caja de sombra **sigue a la cámara** y se ajusta a la cuadrícula de texels del mapa de sombras, para que no tiemblen al moverse.
- **Niebla:** suave, a la distancia.

### Navegación

- **Vista aérea:** `MapControls`.
- **Caminar:**
  - La cámara está a 1.65 m de altura, con un leve vaivén al andar.
  - Velocidad: 3.4 m/s caminando y 8.5 m/s corriendo.
- **Colisiones:** una cuadrícula espacial con los polígonos de los edificios, los segmentos de la reja, los troncos, los postes y un rectángulo por auto, un poco más grande que el auto. También las bancas, botes, mesas, señales, jardineras y Las Torres. En los edificios A, el polígono deja fuera el pasillo, y cada columna y cada escalera tienen el suyo. Al chocar, te deslizas a lo largo del obstáculo en lugar de quedarte trabado.
- **Ir a un punto:**
  - Un rayo encuentra el suelo bajo el dedo o el cursor; si cae en una fachada, el destino queda 1.2 m delante de ella.
  - El caminante gira hacia el destino y avanza hasta llegar, con un anillo dorado marcando el punto.
  - Se rinde si una pared lo bloquea, y cualquier control manual lo cancela.
- **Celular:**
  - Joystick **flotante**: aparece donde pones el dedo en la mitad izquierda, y su base sigue al dedo si te alejas mucho.
  - Mirada por arrastre con la convención de Street View: arrastras el mundo.
  - Doble toque propio, porque `dblclick` no es confiable en pantallas táctiles.
  - La ayuda se desvanece sola a los pocos segundos.

### Etiquetas y minimapa

- **Etiquetas:** elementos HTML proyectados desde 3D. Cada 0.25 s un rayo revisa si un edificio tapa cada etiqueta, y si es así se oculta.
- **Minimapa:** un `canvas` con la foto, el contorno del campus y una flecha con tu posición y dirección.

### Rendimiento

| Métrica | Valor |
|---|---|
| Triángulos por cuadro, caminando | ≈1 millón (≈250 mil son pasto) |
| Triángulos por cuadro, desde el aire | ≈950 mil |
| Draw calls | ≈265 a 300 caminando, ≈465 desde el aire |
| Cuadros por segundo en una Mac con Apple M5 | 120, el límite de la pantalla |
| Pasto en celular | ≈56 mil triángulos |
| Pixel ratio en celular | máximo 1.5 |
| Mapa de sombras en celular | 1024 px |

Los triángulos y draw calls se contaron interceptando las llamadas de WebGL durante un cuadro, e incluyen el pase de sombras. Los árboles (2,634 copas y troncos) siguen siendo la mayor parte.

Para depurar desde la consola del navegador:
- `fesView(x, y, rumbo°, inclinación°)`: te pone a caminar en un punto.
- `fesAir(x, y, distancia)`: te lleva a la vista aérea sobre un punto.
- `fesState()`: devuelve tu posición actual.

---

## Problemas que hubo que resolver

- **Copas invisibles desde arriba.** Las sombras de los árboles se veían, pero las copas no. `GLTFLoader` apaga `depthWrite` en materiales con `alphaMode: BLEND`, así que el piso se dibujaba encima de las hojas. **Solución:** usar `alphaTest` y forzar `depthWrite = true` en follaje y reja.
- **Follaje que se deshace a la distancia.** Con *mipmaps*, la transparencia promedia hacia abajo y las hojas lejanas desaparecen. **Solución:** el shader estima el nivel de mip con `dFdx`/`dFdy` y compensa la transparencia (`alpha × (1 + 0.35 × nivel)`).
- **Piso oscuro y borroso.** La foto satelital de cerca se ve borrosa y trae sombras de árboles horneadas. **Solución:** usar texturas reales teñidas por la foto, con el brillo comprimido (ver [Piso](#piso)).
- **Troncos gruesos y copas enormes** en la primera versión. **Solución:** se escalaron los troncos aparte, se redujeron las tarjetas de follaje y se ajustó la mezcla de especies.
- **Overpass caído.** Hubo errores 502 en horas pico. **Solución:** reintentos con varios servidores espejo.
- **Hosts que no sirven `.glb`.** **Solución:** se convirtió el modelo a glTF JSON con el binario en base64.
- **Política de seguridad (CSP) estricta.** Cargar el binario como `data:` URI y las texturas con `fetch(blob:)` puede estar bloqueado por `connect-src`. **Solución:** el visor reconstruye el GLB en memoria y obliga a `GLTFLoader` a usar `TextureLoader` (`<img src="blob:">`), que sí está permitido. Se probó con una CSP equivalente.
- **Subdominio con guion bajo.** `fes_aragon` no es un nombre de host válido y no obtiene certificado. **Solución:** se usa `fes-aragon`.
- **Rayas de un píxel.** La detección de líneas con Hough daba cientos de segmentos falsos: bordes de autos, sombras y juntas del pavimento. Sumar todas las inclinaciones a la vez fundía las filas en manchas de 170 × 85 m. **Solución:** el filtro de crestas, con la inclinación elegida por bloque de 30 m y luego por fila (ver [paso 3b](#03b_parkingpy-cajones-camellones-y-autos)).
- **Autos imposibles de detectar.** A 28 cm por píxel no se distingue un auto blanco de una guarnición. **Solución:** detectar los cajones, que sí siguen un patrón, y llenarlos al 60 %.
- **Camellones que desaparecían.** Al partir cada banda en filas, el camellón quedaba dentro de una de ellas y solo aparecían 4. **Solución:** medir directamente la franja clara que queda entre dos filas de espaldas. Así salen 13.
- **Manchas en el asfalto limpio.** Los autos blancos de la foto se seguían viendo debajo de los autos 3D. **Solución:** dentro de los estacionamientos, la foto solo se conserva donde es beige.
- **Hojas de pasto negras.** Con `DoubleSide`, three.js invierte la normal en la cara de atrás, y la mitad de las hojas quedaba a contraluz. **Solución:** `#undef DOUBLE_SIDED` en el *fragment shader* del pasto, para que las dos caras se iluminen igual.
- **Pasto aplastado en calles y estacionamientos.** Al principio solo se ponía en cero la altura de las matas que no debían existir, y quedaban hojas planas en el piso. **Solución:** reducir también el ancho a cero.
- **Pasto en los patios de adoquín.** OpenStreetMap no dibuja los patios de los edificios A, así que se trataban como suelo sin pavimentar. Un clasificador entrenado con la foto confundía el adoquín con las copas de los árboles. **Solución:** una regla simple sobre la foto (piso claro y gris) más el frente de cada edificio A (ver [paso 3c](#03c_groundpy-andadores-y-mapa-de-detalle)).
- **Colores mal leídos.** `PIL` guarda los canales a\* y b\* de CIELAB como enteros con signo dentro de un arreglo sin signo, y restarles 128 da valores falsos. **Solución:** leerlos con `.view(np.int8)`.
- **Puntos de reunión falsos.** Buscar la marca comparándola contra una plantilla encontraba cientos de manchas claras. **Solución:** exigir lo que la distingue: una mancha clara del tamaño justo, con al menos cuatro huecos (las flechas) y piso más oscuro alrededor.
- **Bancas de espaldas al camino.** Las bancas de atrás de los edificios A miraban hacia el muro. **Solución:** el frente de cada modelo es su eje +Y local, y el rumbo de cada banca se calcula a partir de eso.
- **Edificios A con un piso de menos.** OpenStreetMap marca los edificios A con 2 pisos, pero tienen 3. **Solución:** el paso 1 los sube a 3 pisos. El pasillo, las columnas, las puertas y los letreros se ajustan solos, y la escalera recta, que solo llegaba al primer piso, se cambió por una de ida y vuelta que llega a los dos de arriba.
- **Escalera contra jardinera.** La escalera de ida y vuelta es más ancha y se metió en una jardinera de la foto junto al A6. **Solución:** el paso 3d recorta la jardinera del lado de la escalera, y las demás piezas dejan libre el espacio de la escalera nueva.

---

## Estructura del repositorio

```
fes-aragon-3d/
├── index.html              interfaz (panel, ayuda, minimapa, joystick)
├── app.js                  visor three.js
├── data/
│   ├── osm_raw.json        descarga cruda de OpenStreetMap (paso 0)
│   ├── campus.json         geometría interpretada (paso 1)
│   ├── trees.json          árboles detectados (paso 3)
│   ├── parking.json        cajones, rayas, camellones y autos (paso 3b)
│   ├── ground3d.json       andadores, camellones y plazas (paso 3c)
│   ├── details.json        edificios A, Las Torres, jardineras, marcas y mobiliario (paso 3d)
│   └── viewer.json         datos ligeros para el visor (paso 7)
├── models/
│   ├── city.glb / .json    edificios, casas, reja, suelo construido y Las Torres
│   └── assets.glb / .json  árboles, mobiliario y autos para instanciar
├── textures/               foto satelital, máscaras, mapa de detalle del suelo y texturas
├── blender/fes_aragon.blend  escena de trabajo
├── pipeline/               pasos 00 a 07 (con 03b, 03c y 03d) y common.py
├── deploy/nginx.conf       servidor de producción
├── Dockerfile              imagen de producción (solo los archivos del visor)
└── docs/                   capturas
```

---

## Verlo en tu computadora

Hace falta un servidor local: si abres `index.html` con doble clic, el navegador bloquea la carga de los modelos.

```bash
cd fes-aragon-3d
python3 -m http.server 8765
```

Abre http://localhost:8765.

O con Docker, igual que en producción:

```bash
docker build -t fes-aragon-3d .
docker run --rm -p 8080:80 fes-aragon-3d
```

Abre http://localhost:8080.

---

## Regenerar el modelo

**1. Datos y texturas (Python 3.10 o más):**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd pipeline
python 00_osm_download.py
python 01_osm.py
python 02_imagery.py
python 03_trees.py
python 03b_parking.py
python 03c_ground.py
python 03d_details.py
python 04_textures.py
```

`requirements.txt` ya incluye `opencv-python-headless`, que usa el paso 3b.

**2. Geometría (dentro de Blender; probado con la versión 5.0).** Abre la consola de Python de Blender o la pestaña *Scripting* y ejecuta:

```python
FES_ROOT = "/ruta/a/fes-aragon-3d"
for f in ("05_blender_build.py", "06_blender_export.py"):
    exec(open(f"{FES_ROOT}/pipeline/{f}").read(), {"FES_ROOT": FES_ROOT, "__name__": "__fes__"})
```

Con Blender MCP, el mismo código se manda con `execute_blender_code`.

**3. Datos del visor:**

```bash
python 07_viewer_data.py
```

---

## Ajustar el modelo

### Edificios

En [`pipeline/01_osm.py`](pipeline/01_osm.py), el diccionario `OVERRIDES` cambia, por nombre de edificio:

- la altura;
- el número de pisos y su altura;
- el tipo de ventanas: `bands` (franjas), `clerestory` (ventanas altas) o `none`;
- el color: `grey` o `tan`.

Después vuelve a correr los pasos 1, 2, 3b, 3c, 5, 6 y 7.

Si mejoras los datos directamente en OpenStreetMap (por ejemplo, agregando `building:levels` a un edificio), todos ganan. Luego basta con volver a correr el pipeline desde el paso 0.

### Suelo

| Qué | Dónde | Después |
|---|---|---|
| Ocupación de los estacionamientos (hoy 0.60) y semilla | `OCCUPANCY` y `SEED` en `03b_parking.py` | Pasos 3b, 5, 6 y 7 |
| Modelos y colores de los autos, con su frecuencia | `MODELS` y `COLOURS` en `03b_parking.py` | Pasos 3b, 5, 6 y 7 |
| Forma de cada modelo de auto | llamadas a `car(...)` en `05_blender_build.py` | Pasos 5, 6 y 7 |
| Altura de andadores y camellones | `WALK_H` e `ISLAND_H` en `05_blender_build.py` | Pasos 5, 6 y 7 |
| Dónde crece el pasto y qué tan verde | `green`, `bare` y `density` en `03c_ground.py` | Paso 3c |
| Separación y radio del pasto | `S` y `RAD` en `app.js` | Nada: recarga la página |

Para revisar la detección de cajones, `python 03b_parking.py --debug` dibuja cajones, camellones y autos sobre la foto en `data/parking_debug_*.jpg`.

### Detalles

| Qué | Dónde | Después |
|---|---|---|
| Número de pisos de los edificios A | `A_BLOCK` en `01_osm.py` | Pasos 1, 5, 6 y 7 |
| Diseño de los edificios A (fondo del pasillo, separación de columnas y aletas, escalera) | `a_block` en `05_blender_build.py`; el fondo del pasillo también es `CORRIDOR` en `07_viewer_data.py` | Pasos 5, 6 y 7 |
| Qué lado es el pasillo y dónde va la escalera | `a_blocks` en `common.py` | Pasos 3c, 3d, 5, 6 y 7 |
| Alto y forma de Las Torres | `heights` en `las_torres`, en `05_blender_build.py` | Pasos 5, 6 y 7 |
| Separación de luminarias, bancas, mesas y señales | secciones de cada pieza en `03d_details.py` | Pasos 3d, 5, 6 y 7 |
| Qué cuenta como jardinera o punto de reunión | detectores al inicio de `03d_details.py` | Pasos 3d, 5, 6 y 7 |
| Dónde hay plaza | reglas `grey` y `lawn` en `03c_ground.py` | Pasos 3c, 3d, 5, 6 y 7 |

Para revisar las piezas, `python 03d_details.py --debug` las dibuja sobre la foto en `data/details_debug.jpg`.

Si un estacionamiento falta o está mal dibujado, corrígelo en OpenStreetMap (`amenity=parking`, y de ser posible sus pasillos con `service=parking_aisle`) y vuelve a correr desde el paso 0.

---

## Despliegue

Producción corre en un VPS con **Coolify**, que levanta el contenedor y lo publica detrás de **Traefik** con certificado de Let's Encrypt.

- **Imagen:** el [`Dockerfile`](Dockerfile) parte de `nginx:alpine` y copia **solo** los archivos que usa el visor. El pipeline, el `.blend` y las texturas fuente no entran a la imagen.
- **nginx** ([`deploy/nginx.conf`](deploy/nginx.conf)):
  - gzip para JSON y JS;
  - `no-cache` en `index.html` y `app.js`, para que un despliegue nuevo se vea al instante;
  - una hora de caché en modelos y texturas.
- **DNS:** registro `A` de `fes-aragon` hacia la IP del VPS en Cloudflare, en modo *DNS only*, para que Let's Encrypt pueda validar por HTTP.
- **Coolify:**
  - Aplicación de tipo *Public Repository* que apunta a este repositorio, con *build pack* `Dockerfile` y puerto 80.
  - Cada despliegue reconstruye la imagen desde `main`.

---

## Límites conocidos

- **Alturas:** salen del número de pisos de OpenStreetMap. Siete edificios no lo tienen y se estimaron.
- **Fachadas:** los 12 edificios A comparten un diseño sacado de las fotos de A3 y A12, pero no son copia exacta de cada uno. Por ejemplo, todos llevan la escalera en el mismo lugar respecto al patio. La escalera de ida y vuelta es una forma razonable para tres pisos, pero no se comparó contra una foto de cada edificio. Los demás edificios usan todavía el estilo general. El siguiente paso natural es dar estilo propio a los más reconocibles (Biblioteca, Teatro, CIMA); ver [Cómo mejorarlo](#cómo-mejorarlo).
- **Las Torres:** el centro y el tamaño salen de OpenStreetMap. La altura se estimó por la sombra en la foto satelital (unos 20 m la más alta), y el número y la forma de las hojas, por las fotos.
- **Mobiliario:** las jardineras y los puntos de reunión están donde se ven en la foto, aunque se pueden escapar algunos o aparecer uno de más. Las bancas, botes, mesas, señales y luminarias son del tipo correcto, pero su lugar exacto es estimado.
- **Estructuras faltantes:** unas 10 a 15 pequeñas (carpas, invernaderos, anexos) no están en OpenStreetMap. Solo se ven en la foto del piso.
- **Especies de árbol:** son aproximadas. La posición y la altura sí vienen del mapa del dosel.
- **Interiores:** no hay; los edificios son volúmenes cerrados.
- **Cajones:** la detección no es perfecta. Algunos cajones en diagonal salieron rectos, quedan huecos donde las rayas están borradas o en sombra, y algunos camellones se encontraron solo en parte.
- **Autos:** no son los de la foto. Ocupan al azar el 60 % de los cajones.
- **Andadores:** siguen a OpenStreetMap. Las veredas que no están mapeadas siguen siendo solo foto.
- **Pasto:** solo aparece al caminar y en unos 26 m alrededor (16 m en celular).
- **Imagen satelital:** es de **Esri World Imagery** y está sujeta a sus términos de uso. Para un uso comercial o una redistribución amplia, conviene revisarlos o cambiar la imagen por una ortofoto propia (de dron, por ejemplo). El pipeline solo necesita una imagen georreferenciada del mismo recuadro.

---

## Cómo mejorarlo

Hoy el modelo se parece al campus pero se nota generado: fuera de los edificios A todas las fachadas usan el mismo estilo, la foto del piso tiene 28 cm por píxel, hay tres modelos de árbol, el cielo es un degradado y el mobiliario está en lugares estimados. Además, los detalles se modelaron con fotos de otras personas, sin medidas tomadas en el campus. Esta tabla ordena las mejoras por lo que aportan contra lo que cuestan:

| # | Mejora | Impacto | Esfuerzo | Qué archivos toca |
|---|---|---|---|---|
| 1 | Diseño propio para 5 o 6 edificios clave más, como ya tienen los edificios A | Alto | Medio | `01_osm.py`, `05_blender_build.py` |
| 2 | Cielo HDRI, oclusión ambiental y ajuste de tono | Alto | Bajo | `app.js`, `05_blender_build.py` |
| 3 | Texturas de piso fotografiadas en el campus | Medio | Bajo | `textures/`, paso 7 |
| 4 | Ortofoto y alturas con dron | Alto | Medio, requiere permiso de vuelo | `02_imagery.py`, `01_osm.py` |
| 5 | Mobiliario en su lugar real, desde OpenStreetMap o un recorrido | Medio | Bajo | `03d_details.py` |
| 6 | Árboles por especie real y con niveles de detalle | Medio | Medio | `03_trees.py`, `05_blender_build.py` |
| 7 | Capturas 3D (Gaussian splatting) de 1 o 2 lugares emblemáticos | Muy alto en ese lugar | Alto | `app.js` |
| 8 | Revisar en sitio los detalles de cada edificio A (escalera, letreros, medidas) con fotos propias | Medio | Bajo | `common.py`, `05_blender_build.py` |
| 9 | Geometría comprimida, porque la descarga ya va en 14.4 MB | Medio | Bajo | `06_blender_export.py`, `app.js` |

Después de cualquier cambio: vuelve a correr los pasos afectados (normalmente 4 a 7), revisa en local, haz *push* y da **Redeploy** en Coolify.

### Texturas más fieles: el flujo de trabajo

Sirve para cualquier material: muro, piso, puerta o jardinera.

1. **Fotografía.**
   - Mejor en día nublado: la luz difusa no deja sombras duras ni brillos.
   - Toma de frente, lo más perpendicular posible, con algo de medida conocida en la toma (una loseta, un ladrillo, un flexómetro) para saber la escala.
   - Para muros y pisos, busca una zona de al menos 2 × 2 m sin nada encima.
2. **Corrige la perspectiva** para que quede como vista de frente: herramienta *Perspectiva* de Affinity Photo o GIMP, o en código con OpenCV (`cv2.getPerspectiveTransform` con las cuatro esquinas).
3. **Limpia** personas, autos, ramas y letreros con relleno inteligente (pincel *Inpainting* de Affinity, *Content-Aware Fill* de Photoshop).
4. **Empareja la luz.** Si una parte quedó más clara que otra, el mosaico la repite y se nota. Un filtro de paso alto o un ajuste de niveles por zonas la empareja.
5. **Hazla repetible (*seamless*).** Desplaza la imagen la mitad de su tamaño (Affinity: *Filtros → Distorsión → Afín*, 50 %) y borra la costura que queda en medio con el pincel de clonar o *Inpainting*.
6. **Genera los mapas PBR** (normal y rugosidad) a partir de la foto con [Materialize](https://boundingboxsoftware.com/materialize/) (gratis, Windows), Adobe Substance 3D Sampler o Blender.
7. **Respeta la escala real.** Cada textura representa un tamaño fijo en metros (tabla de abajo): recorta la foto a ese tamaño.
8. **Exporta.** 1024 px por lado (2048 solo para lo que se ve muy de cerca), JPG calidad 85. Usa PNG solo si la textura lleva transparencia.

Con Claude Code y el MCP de Affinity, los pasos 2 a 5 pueden automatizarse en parte por script.

### Dónde va cada textura

| Textura | Archivo | Tamaño real | Después de cambiarla |
|---|---|---|---|
| Asfalto | `textures/ground_asphalt_diff.jpg` | 2.5 m | Paso 7 |
| Adoquín | `textures/ground_paving_diff.jpg` | 1.8 m | Paso 7 |
| Pasto | `textures/ground_grass_diff.jpg` | 2 m (mezclada con una copia a 6.3 m) | Paso 7 |
| Concreto | `textures/ground_concrete_diff.jpg` | 2 m | Paso 7 |
| Tierra | `textures/ground_dirt_diff.jpg` | 1.3 m (mezclada con una copia a 4.1 m) | Paso 7 |
| Muro estriado | `textures/wall_ribbed_grey.jpg`, `_tan.jpg`, `_nor.jpg` | 2 × 2 m | Pasos 5 a 7 |
| Franja de ventanas | `textures/window_band.jpg` | 4.8 × 1.8 m | Pasos 5 a 7 |
| Puerta | `textures/door.jpg` | Una hoja de puerta | Pasos 5 a 7 |
| Reja | `textures/fence_bars.png` (con transparencia) | 1 × 2.4 m | Pasos 5 a 7 |
| Follaje | `textures/leaves_*.png` (con transparencia) | Un grupo de hojas | Pasos 5 a 7 |
| Corteza | `textures/bark.jpg` | Vuelta completa del tronco | Pasos 5 a 7 |

- **Piso.**
  - El visor lee estos archivos directamente: reemplázalos con el mismo nombre.
  - Corre después el paso 7, que mide el brillo promedio de cada textura. El shader lo usa para teñirla con el color de la foto satelital; sin ese paso, el piso queda demasiado claro u oscuro.
  - Para que tu foto sobreviva a una nueva corrida del paso 4, guárdala también como `textures/src/<material>_diff.jpg`: el paso 4 no descarga de Poly Haven lo que ya existe.
- **Relieve del piso.** Los mapas de normales (`ground_*_nor.jpg`) ya se generan, pero el visor todavía no los usa. Conectarlos al shader del piso es una mejora barata que se nota mucho de cerca.
- **Muros.**
  - El paso 4 los dibuja por código (estrías cada 10 cm). Para usar una foto, cambia en `04_textures.py` el dibujo por `Image.open("tu_foto.jpg")`.
  - Si tu foto no mide 2 m, ajusta `WALL_TILE` en `05_blender_build.py`.

### Fachadas propias por edificio

Es el salto más grande en parecido. Los edificios A ya lo tienen (`a_block` en el paso 5), y sirven de ejemplo para los demás. Hay dos formas:

- **Módulo repetible (recomendado para los edificios L y similares).** Casi todos repiten un mismo eje (muro, ventana, columna). Se puede modelar ese eje como geometría, como en los edificios A, o fotografiar y rectificar un eje, medir su ancho y alto, y declararlo en `OVERRIDES`:

  ```python
  "Biblioteca Jesús Reyes Heroles": dict(
      levels=2, floor=4.2,
      facade=dict(texture="facades/biblioteca_eje.jpg", bay=6.0, height=4.2),
  ),
  ```

  En `05_blender_build.py`, `campus_building` tendría que mapear la textura cada `bay` metros a lo largo de cada lado, en lugar de la franja de ventanas genérica. Conviene conservar las ventanas hundidas como geometría: la profundidad real se ve mucho mejor que una foto plana.
- **Fachada completa (para edificios únicos: Teatro, CIMA, Gimnasio).** Se rectifica una foto por cada lado y se mapea de esquina a esquina. Pide más trabajo de limpieza (árboles, gente) y más peso en texturas.

**Fuentes de fotos:**
- Tus propias tomas.
- [Mapillary](https://www.mapillary.com/), si hay cobertura en el campus (CC BY-SA 4.0).
- Wikimedia Commons, revisando la licencia de cada foto.

### Más detalles con fotos de referencia

Los detalles de [El campus de cerca](#el-campus-de-cerca) siguen un método que sirve para cualquier otro elemento: inventario, medidas, dónde va (foto satelital, OpenStreetMap o reglas), texturas por código, modelo en Blender, visor y comparación.

- **Siguientes candidatos:** la fachada y la escalinata de la Biblioteca, el Teatro, el CIMA, la entrada principal, las cubiertas de los andadores y el equipamiento de las canchas.
- **Medir en sitio.** Con un flexómetro o la app de medir del celular: altura de piso, escalones, fondo de pasillo y separación de columnas. Hoy esas medidas salen de las proporciones de las fotos.
- **Comparar desde el mismo punto.** `fesView(x, y, rumbo°, inclinación°)` pone la cámara donde se tomó una foto, y una captura junto a la foto deja ver qué no coincide. Así se notó que los edificios A tienen 3 pisos.
- **Diferencias entre edificios A.** Hoy todos usan el mismo diseño. `common.a_blocks()` puede llevar excepciones por edificio, como el extremo de la escalera o un acceso distinto, en cuanto se revisen con fotos.
- **Fotos que se pueden publicar.** Las de Google Maps solo se usaron como referencia, porque sus términos no permiten redistribuirlas. Con fotos propias, o de Mapillary o Wikimedia Commons con licencia compatible, se puede guardar cada referencia en `docs/referencias/`, junto a la captura del modelo.

### Ortofoto y alturas con dron

Un vuelo de dron sobre el campus, procesado con [OpenDroneMap / WebODM](https://www.opendronemap.org/) (libre), Pix4D, Agisoft Metashape o DJI Terra, entrega tres cosas:

- **Ortofoto de 2 a 5 cm por píxel**, contra 28 cm de la imagen actual. Además resuelve el tema de la licencia de Esri, porque sería imagen propia.
  - El paso 2 solo necesita una imagen georreferenciada del mismo recuadro: recórtala a `common.bounds_latlon()`, que tiene proporción 4:3.
  - Guárdala como `textures/satellite.jpg` y omite la descarga de Esri.
- **Modelo de superficie (DSM).** Da la altura real de techos y copas.
  - Con la mediana del DSM dentro de cada huella menos el nivel del suelo se obtiene la altura de cada edificio. Va al campo `height` de `campus.json` o, mejor, a la etiqueta `height=*` en OpenStreetMap.
  - Las copas también sirven: el paso 3 puede leer el DSM en lugar del mapa global de árboles.
- **Malla texturizada.** Sirve para reemplazar uno o dos edificios emblemáticos por su versión real (reducida y con la textura horneada).

Volar sobre la UNAM requiere autorización de la facultad y cumplir la regulación de drones de la AFAC (NOM-107-SCT3-2019).

### Más realismo en el visor, sin tocar los datos

- **Cielo HDRI.** Uno de [Poly Haven](https://polyhaven.com/hdris) (CC0) en lugar del degradado da reflejos reales en las ventanas. Se carga con el cargador de HDR de three.js y se pasa por `PMREMGenerator`. Uno de 1k pesa alrededor de 1.5 MB.
- **Oclusión ambiental horneada.** En Blender (*Cycles → Bake → Ambient Occlusion*), guardada en colores de vértice o en un *lightmap*. Oscurece esquinas, la base de los muros y el piso bajo las marquesinas, sin costo al renderizar. En escritorio también se puede usar `GTAOPass` en tiempo real.
- **Tono y color.** `AgXToneMapping` maneja mejor las luces altas que el ACES actual. Un leve ajuste de color hacia la bruma típica del valle también ayuda.
- **Sombras en cascada** (`three/addons/csm/CSM.js`): nítidas de cerca y presentes a lo lejos.
- **Sol a la hora real** con [SunCalc](https://github.com/mourner/suncalc) para las coordenadas del campus, y un control para recorrer el día.
- **Viento:** un leve balanceo de las hojas en el *vertex shader*.
- **Celulares:** activa lo más pesado solo en escritorio, con la misma condición `coarse` que hoy reduce las sombras en celular.

### Vegetación

- **Especies reales.**
  - Un recorrido anotando las especies de los árboles grandes, o las observaciones de [iNaturalist](https://www.inaturalist.org/) en la zona, puede alimentar una lista de excepciones por coordenada en `03_trees.py`.
  - Las jacarandas florecen en marzo: con una ortofoto de primavera se pueden detectar sus copas moradas automáticamente.
- **Mejores modelos.** Más tarjetas por copa, con ramas visibles, y niveles de detalle: modelo completo de cerca e *impostores* (una imagen orientada a la cámara) a lo lejos.
- **Arbustos y setos.** OpenStreetMap tiene `natural=scrub` y `barrier=hedge`. Se pueden instanciar igual que el pasto, con matas más grandes.
- **Pasto a más distancia.** Un segundo anillo de matas más espaciadas y sin viento, de 26 a 60 m, solo en escritorio.

### Mobiliario y detalle urbano

- **Desde OpenStreetMap:** `amenity=bench` (bancas), `amenity=waste_basket` (botes), `amenity=recycling`, `highway=street_lamp` (luminarias), `information=guidepost` (señales) y `amenity=bicycle_parking`.
  - El paso 3d ya tiene los modelos y el espacio libre: bastaría con usar esos puntos en lugar de las reglas donde existan.
  - Un recorrido con el celular, anotando la posición de cada banca y cada luminaria, sirve igual.
- **Si no están mapeados**, se agregan en OpenStreetMap con el editor iD. Mejora el mapa para todos, y el modelo los toma en la siguiente corrida.
- **Geometría que falta:** escalones, rampas, las cubiertas de los andadores, guarniciones de las calles, porterías y tableros en las canchas, y sus líneas pintadas. Las líneas se pueden trazar desde la ortofoto con el mismo filtro de crestas del paso 3b.
- **Autos reales.** Con una ortofoto de 5 cm por píxel, un detector entrenado en imágenes aéreas (por ejemplo YOLO con el conjunto DOTA) puede ubicar cada auto con su color, en lugar de llenar los cajones al azar.

### Capturas 3D de lugares emblemáticos

- **Gaussian splatting.** Se graba un video caminando alrededor de un lugar (la explanada, la entrada principal), se entrena un *splat* con Postshot, Polycam, Luma o nerfstudio, y se muestra en three.js con [Spark](https://sparkjs.dev/) o [GaussianSplats3D](https://github.com/mkkellogg/GaussianSplats3D).
  - En ese punto se ve fotorrealista.
  - Cada captura pesa entre 20 y 100 MB, así que conviene cargarla solo al acercarse.
- **Google Photorealistic 3D Tiles** con [3DTilesRendererJS](https://github.com/NASA-AMMOS/3DTilesRendererJS) es otra vía. Requiere llave de Google Maps Platform y respetar sus términos: atribución visible, y no extraer ni guardar la geometría.

### Cuidar el rendimiento mientras mejora

- **Texturas comprimidas en GPU** (KTX2/Basis, con `gltf-transform` y `KTX2Loader`). Ocupan de 4 a 8 veces menos memoria de video. Es indispensable en celular si se agregan muchas fotos.
- **Geometría comprimida** con *meshopt* o Draco. En producción, nginx puede servir los `.glb` directamente: el `.json` en base64 existe solo para hosts que no aceptan `.glb`.
- **Presupuesto sugerido:**
  - menos de 15 MB de descarga (hoy son 14.4 MB);
  - menos de 300 *draw calls*;
  - 60 cuadros por segundo en un celular de gama media.

  Se mide con `renderer.info` y las herramientas del navegador.
- **Detalle por zonas:** carga lo más pesado (fachadas con foto, *splats*) solo cuando la cámara se acerca.

---

## Créditos y licencias

- **Código** (pipeline, visor y despliegue): licencia MIT, ver [`LICENSE`](LICENSE).
- **Datos del mapa:** © colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright), bajo la [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/). Los archivos de datos derivados (`data/osm_raw.json`, `data/campus.json`, `data/parking.json`, `data/ground3d.json`, `data/details.json` y `data/viewer.json`) se distribuyen bajo esa misma licencia.
- **Imagen satelital:** Esri World Imagery (fuentes: Esri, Maxar, Earthstar Geographics y la comunidad de usuarios de SIG), bajo los términos de uso de Esri.
- **Árboles:** Meta y World Resources Institute, *High Resolution Canopy Height Maps*, bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Texturas de piso, muro y corteza:** [Poly Haven](https://polyhaven.com/), bajo CC0.
- **Referencias visuales:** fotos del campus en Google Maps y Wikimedia Commons. Solo se usaron para ver cómo son las cosas: ninguna foto se copia ni forma parte del modelo, y todas las texturas de los detalles se dibujaron por código.
- **Visor:** [three.js](https://threejs.org/), bajo licencia MIT.
- **Hecho con [Claude Code](https://claude.com/claude-code)**, usando servidores MCP para Blender y el navegador integrado.

Este es un proyecto independiente, sin afiliación oficial con la UNAM ni con la FES Aragón.
