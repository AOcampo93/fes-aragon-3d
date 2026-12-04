# FES Aragón en 3D

Recorrido 3D del campus de la **FES Aragón (UNAM)** que corre en el navegador con three.js. Puedes verlo desde arriba o bajar a caminar entre los edificios, en computadora o en celular.

**Demo:** https://fes-aragon.arturoocampo.com

![Vista aérea del campus](docs/preview.jpg)

El modelo no se dibujó a mano. Se generó casi por completo de forma automática a partir de datos abiertos:

- **Edificios, calles y canchas:** OpenStreetMap.
- **Piso y techos:** una foto satelital.
- **Árboles:** un mapa global de altura de árboles.
- **Materiales:** texturas libres.
- **Armado:** un pipeline en Python y Blender junta todo y exporta los modelos que usa el visor web.

Todo el proceso se hizo con **Claude Code**, el asistente de programación de Anthropic. Claude Code buscó las fuentes de datos, escribió los scripts, controló Blender por **MCP**, probó el visor en un navegador y lo desplegó. El detalle está en [Cómo se hizo](#cómo-se-hizo).

---

## Índice

1. [Cómo se usa](#cómo-se-usa)
2. [Cómo se hizo](#cómo-se-hizo)
3. [Fuentes de datos](#fuentes-de-datos)
4. [El pipeline, paso por paso](#el-pipeline-paso-por-paso)
5. [El visor web](#el-visor-web)
6. [Problemas que hubo que resolver](#problemas-que-hubo-que-resolver)
7. [Estructura del repositorio](#estructura-del-repositorio)
8. [Verlo en tu computadora](#verlo-en-tu-computadora)
9. [Regenerar el modelo](#regenerar-el-modelo)
10. [Ajustar edificios](#ajustar-edificios)
11. [Despliegue](#despliegue)
12. [Límites conocidos](#límites-conocidos)
13. [Cómo mejorarlo](#cómo-mejorarlo)
14. [Créditos y licencias](#créditos-y-licencias)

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

Los edificios, la reja, los troncos y los postes tienen colisión: no se pueden atravesar. Si tocas una fachada, caminas hasta quedar frente a ella.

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
    - la consola de errores y los cuadros por segundo.
  - **Claude Artifacts:** publicó una primera vista previa privada del visor. Ahí se encontraron las reglas de seguridad (CSP) que obligaron a cargar los modelos de otra forma (ver [Problemas](#problemas-que-hubo-que-resolver)).
  - **Affinity** estaba disponible para editar imágenes, pero no hizo falta: todas las texturas se generaron por código.
- **Python 3** con `numpy`, `shapely`, `rasterio` y `pillow` para datos y texturas.
- **Blender 5.0** para la geometría y la exportación a glTF.
- **three.js 0.180** para el visor web.
- **Coolify** (Docker + Traefik) y **Cloudflare DNS** para producción.

### Proceso

1. **Investigación de fuentes.** Se revisó qué había en OpenStreetMap para el campus (29 edificios con nombre y número de pisos, andadores, canchas, reja y accesos) y se comparó con la foto satelital. Para los árboles se usó el mapa de altura del dosel de Meta y WRI, que tiene resolución de 1 m y permite ubicar árboles individuales.
2. **Pipeline reproducible.** Cada paso es un script independiente que lee lo que dejó el anterior (ver [el pipeline](#el-pipeline-paso-por-paso)). Si cambia OpenStreetMap o se ajusta un parámetro, se vuelve a correr y sale un modelo nuevo.
3. **Fachadas procedurales.** No hay fotos de fachada para cada edificio, así que se tomó el estilo común del campus visto en fotos públicas (concreto gris estriado, franjas horizontales de ventanas, jardineras azules con borde amarillo) y se generó a partir de la huella de cada edificio. El estilo se aplica de forma uniforme, piso por piso y lado por lado.
4. **Iteración visual.** Cada cambio se revisó con capturas en Blender y en el navegador, desde arriba y a nivel de piso, y se corrigió hasta que se viera bien en ambos casos.
5. **Despliegue.** Primero como vista previa privada y luego en producción, en un contenedor nginx detrás de Traefik.

---

## Fuentes de datos

| Dato | Fuente | Licencia |
|---|---|---|
| Edificios (huella, nombre, pisos), calles, andadores, canchas, reja, accesos | [OpenStreetMap](https://www.openstreetmap.org/) vía la API de Overpass | ODbL |
| Foto satelital del piso y de los techos (≈0.28 m por píxel) | [Esri World Imagery](https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9) | Términos de uso de Esri |
| Posición y altura de cada árbol | [Meta y WRI, High Resolution Canopy Height Maps](https://registry.opendata.aws/dataforgood-fb-forests/) (1 m) | CC BY 4.0 |
| Texturas de asfalto, adoquín, pasto, concreto, tierra, muro y corteza | [Poly Haven](https://polyhaven.com/) | CC0 |
| Estilo de fachada (referencia visual, no se copian las fotos) | Fotos del campus en Wikimedia Commons | — |

**Resultado:**
- 455 edificios: 29 del campus y 426 casas de contexto alrededor.
- 381 tramos de calles y andadores.
- 22 accesos en la reja.
- 27 etiquetas.
- 2,634 árboles, 1,622 de ellos dentro del campus.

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

### `05_blender_build.py`: construir la escena en Blender (por MCP)

Corre dentro de Blender y arma colecciones `Campus`, `Context`, `Fence` y `Assets`.

- **Fachadas procedurales.** Cada lado de cada edificio se recorre piso por piso:
  - Antepecho a 0.9 m, cerramiento a 2.7 m y márgenes en las esquinas de `min(1.6 m, 14% del lado)`.
  - Entre esos límites, ventanas **hundidas**, con vidrio y mochetas, para que tengan profundidad real y no sean solo textura.
  - Entre pisos, franjas lisas de concreto.
  - Las coordenadas UV van en metros, así que la textura conserva su escala en edificios de cualquier tamaño.
- **Accesos:** en el lado más largo de cada edificio se colocan una puerta, una marquesina y dos jardineras.
- **Techos:** se triangulan con `tessellate_polygon`, que respeta patios interiores, y se texturizan con la propia foto satelital. Así se ven los domos, tinacos y manchas reales.
- **Casas:** cajas con muros de color y techo de la foto.
- **Reja:** planos con la textura de barrotes, siguiendo los tramos del paso 1.
- **Árboles:** tres modelos unitarios para instanciar.
  - Tronco de 7 segmentos.
  - Copa hecha de unas 40 tarjetas de follaje cruzadas, más dos tarjetas horizontales arriba para que se vea llena desde el aire.
  - Las **normales de la copa apuntan hacia afuera** desde su centro (custom split normals), para que se ilumine como volumen y no como planos sueltos.
- **Poste de luz:** un modelo sencillo para instanciar a lo largo de los andadores.

### `06_blender_export.py`: exportar a glTF

- **`models/city.glb`:** edificios, casas y reja. El material del techo usa la foto satelital de 4 MB, pero el visor ya la carga para el piso, así que durante la exportación se cambia por una imagen de 4 × 4 px y el visor la reasigna al cargar.
- **`models/assets.glb`:** los tres árboles y el poste, en el origen y con tamaño unitario.
- **Escena de trabajo:** se guarda en `blender/fes_aragon.blend`.

### `07_viewer_data.py`: datos ligeros para el visor

- **`data/viewer.json`:** huellas y alturas (para colisiones), reja, andadores (para los postes) y etiquetas.
- **Brillo de cada textura de piso:** el shader lo usa para mantener los colores de la foto satelital y agregar el detalle de la textura.
- **Minimapa:** `textures/satellite_small.jpg`.
- **Modelos en JSON:** convierte los `.glb` a glTF en JSON (`models/city.json` y `models/assets.json`), con el binario incrustado en base64. Así se pueden servir en hosts que no aceptan `.glb`.

---

## El visor web

Son dos archivos: [`index.html`](index.html) (interfaz) y [`app.js`](app.js) (≈800 líneas). No hay paso de compilación: three.js se carga desde jsDelivr con un *import map*.

### Carga

- **Un solo `Promise.all`** baja datos, texturas y modelos, con una barra de progreso.
- **Modelos:** se leen como JSON y se **reconstruye el GLB en memoria** para entregárselo a `GLTFLoader.parseAsync`.
- **Peso total:** unos 9 MB (≈7.7 MB con gzip).

### Piso

Es un solo plano con un shader propio (`onBeforeCompile` sobre `MeshStandardMaterial`):

- Mezcla las cinco texturas de piso según las máscaras `splat_a`/`splat_b`, repetidas a escala real.
- **Tiñe** cada textura con el color de la foto satelital en ese punto, con el brillo comprimido. Así se conserva el aspecto real (pasto seco, manchas, caminos de tierra) sin las sombras de árboles horneadas en la foto, que chocaban con las sombras en tiempo real.
- Decide entre pasto y tierra según el exceso de verde de la foto.
- **Se desvanece** a la foto satelital pura entre 90 y 380 m de la cámara: de lejos se ve la foto, de cerca la textura.

### Árboles y postes

- **Instancias:** `InstancedMesh`, un draw call por especie y por parte (tronco y copa).
- **Variación:** cada árbol toma su altura y radio de copa de los datos, con una rotación y un tono aleatorios pero estables.
- **Troncos:** se escalan aparte para que no engorden con la copa.
- **Postes:** uno cada 26 m a lo largo de los andadores del campus, alternando lados y sin duplicados cercanos.

### Luz y sombras

- **Cielo:** degradado propio convertido en mapa de entorno (PMREM) para los reflejos de las ventanas.
- **Sol:** luz direccional con sombras. La caja de sombra **sigue a la cámara** y se ajusta a la cuadrícula de texels del mapa de sombras, para que no tiemblen al moverse.
- **Niebla:** suave, a la distancia.

### Navegación

- **Vista aérea:** `MapControls`.
- **Caminar:**
  - La cámara está a 1.65 m de altura, con un leve vaivén al andar.
  - Velocidad: 3.4 m/s caminando y 8.5 m/s corriendo.
- **Colisiones:** una cuadrícula espacial con los polígonos de los edificios, los segmentos de la reja, los troncos y los postes. Al chocar, te deslizas a lo largo del obstáculo en lugar de quedarte trabado.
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
| Triángulos por cuadro | ≈280 mil |
| Draw calls | ≈210 |
| Cuadros por segundo en una laptop | 120 |
| Pixel ratio en celular | máximo 1.5 |
| Mapa de sombras en celular | 1024 px |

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
│   └── viewer.json         datos ligeros para el visor (paso 7)
├── models/
│   ├── city.glb / .json    edificios, casas y reja
│   └── assets.glb / .json  árboles y poste para instanciar
├── textures/               foto satelital, máscaras y texturas
├── blender/fes_aragon.blend  escena de trabajo
├── pipeline/               pasos 00 a 07 y common.py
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
python 04_textures.py
```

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

## Ajustar edificios

En [`pipeline/01_osm.py`](pipeline/01_osm.py), el diccionario `OVERRIDES` cambia, por nombre de edificio:

- la altura;
- el número de pisos y su altura;
- el tipo de ventanas: `bands` (franjas), `clerestory` (ventanas altas) o `none`;
- el color: `grey` o `tan`.

Después vuelve a correr los pasos 1, 2, 5, 6 y 7.

Si mejoras los datos directamente en OpenStreetMap (por ejemplo, agregando `building:levels` a un edificio), todos ganan. Luego basta con volver a correr el pipeline desde el paso 0.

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
- **Fachadas:** todas usan el mismo estilo. Se parecen al campus, pero no son copia exacta de cada edificio. El siguiente paso natural es dar estilo propio a los más reconocibles (Biblioteca, Teatro, CIMA, edificios A) a partir de fotos; ver [Cómo mejorarlo](#cómo-mejorarlo).
- **Estructuras faltantes:** unas 10 a 15 pequeñas (carpas, invernaderos, anexos) no están en OpenStreetMap. Solo se ven en la foto del piso.
- **Especies de árbol:** son aproximadas. La posición y la altura sí vienen del mapa del dosel.
- **Interiores:** no hay; los edificios son volúmenes cerrados.
- **Imagen satelital:** es de **Esri World Imagery** y está sujeta a sus términos de uso. Para un uso comercial o una redistribución amplia, conviene revisarlos o cambiar la imagen por una ortofoto propia (de dron, por ejemplo). El pipeline solo necesita una imagen georreferenciada del mismo recuadro.

---

## Cómo mejorarlo

Hoy el modelo se parece al campus pero se nota generado: todas las fachadas usan el mismo estilo, la foto del piso tiene 28 cm por píxel, hay tres modelos de árbol, el cielo es un degradado y no hay mobiliario. Esta tabla ordena las mejoras por lo que aportan contra lo que cuestan:

| # | Mejora | Impacto | Esfuerzo | Qué archivos toca |
|---|---|---|---|---|
| 1 | Fachadas con fotos de 5 o 6 edificios clave | Alto | Medio | `01_osm.py`, `05_blender_build.py` |
| 2 | Cielo HDRI, oclusión ambiental y ajuste de tono | Alto | Bajo | `app.js`, `05_blender_build.py` |
| 3 | Texturas de piso fotografiadas en el campus | Medio | Bajo | `textures/`, paso 7 |
| 4 | Ortofoto y alturas con dron | Alto | Medio, requiere permiso de vuelo | `02_imagery.py`, `01_osm.py` |
| 5 | Mobiliario urbano desde OpenStreetMap | Medio | Bajo | `01_osm.py`, `app.js` |
| 6 | Árboles por especie real y con niveles de detalle | Medio | Medio | `03_trees.py`, `05_blender_build.py` |
| 7 | Capturas 3D (Gaussian splatting) de 1 o 2 lugares emblemáticos | Muy alto en ese lugar | Alto | `app.js` |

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

Es el salto más grande en parecido. Hoy no existe en el pipeline; es el siguiente cambio natural. Hay dos formas:

- **Módulo repetible (recomendado para los edificios A, L y similares).** Casi todos repiten un mismo eje (muro, ventana, columna). Basta fotografiar y rectificar un eje, medir su ancho y alto, y declararlo en `OVERRIDES`:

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
- **Arbustos, setos y pasto.**
  - OpenStreetMap tiene `natural=scrub` y `barrier=hedge` para arbustos y setos.
  - Para el pasto, matas instanciadas solo cerca de la cámara.

### Mobiliario y detalle urbano

- **Desde OpenStreetMap:** `amenity=bench` (bancas), `amenity=waste_basket` (botes), `highway=street_lamp` (luminarias reales en lugar de las estimadas), `amenity=bicycle_parking` y `amenity=parking`.
  - El paso 1 puede extraer esos puntos.
  - El visor los instancia igual que hoy los postes, con modelos CC0 de Poly Haven, Kenney o Quaternius.
- **Si no están mapeados**, se agregan en OpenStreetMap con el editor iD. Mejora el mapa para todos, y el modelo los toma en la siguiente corrida.
- **Geometría que falta:** guarniciones, escalones, rampas, las cubiertas de los andadores, porterías y tableros en las canchas, y sus líneas pintadas (se pueden trazar desde la ortofoto).
- **Autos** estacionados al azar dentro de las áreas `amenity=parking`.

### Capturas 3D de lugares emblemáticos

- **Gaussian splatting.** Se graba un video caminando alrededor de un lugar (la explanada, la entrada principal), se entrena un *splat* con Postshot, Polycam, Luma o nerfstudio, y se muestra en three.js con [Spark](https://sparkjs.dev/) o [GaussianSplats3D](https://github.com/mkkellogg/GaussianSplats3D).
  - En ese punto se ve fotorrealista.
  - Cada captura pesa entre 20 y 100 MB, así que conviene cargarla solo al acercarse.
- **Google Photorealistic 3D Tiles** con [3DTilesRendererJS](https://github.com/NASA-AMMOS/3DTilesRendererJS) es otra vía. Requiere llave de Google Maps Platform y respetar sus términos: atribución visible, y no extraer ni guardar la geometría.

### Cuidar el rendimiento mientras mejora

- **Texturas comprimidas en GPU** (KTX2/Basis, con `gltf-transform` y `KTX2Loader`). Ocupan de 4 a 8 veces menos memoria de video. Es indispensable en celular si se agregan muchas fotos.
- **Geometría comprimida** con *meshopt* o Draco. En producción, nginx puede servir los `.glb` directamente: el `.json` en base64 existe solo para hosts que no aceptan `.glb`.
- **Presupuesto sugerido:**
  - menos de 15 MB de descarga;
  - menos de 300 *draw calls*;
  - 60 cuadros por segundo en un celular de gama media.

  Se mide con `renderer.info` y las herramientas del navegador.
- **Detalle por zonas:** carga lo más pesado (fachadas con foto, *splats*) solo cuando la cámara se acerca.

---

## Créditos y licencias

- **Código** (pipeline, visor y despliegue): licencia MIT, ver [`LICENSE`](LICENSE).
- **Datos del mapa:** © colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright), bajo la [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/). Los archivos de datos derivados (`data/osm_raw.json`, `data/campus.json` y `data/viewer.json`) se distribuyen bajo esa misma licencia.
- **Imagen satelital:** Esri World Imagery (fuentes: Esri, Maxar, Earthstar Geographics y la comunidad de usuarios de SIG), bajo los términos de uso de Esri.
- **Árboles:** Meta y World Resources Institute, *High Resolution Canopy Height Maps*, bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Texturas de piso, muro y corteza:** [Poly Haven](https://polyhaven.com/), bajo CC0.
- **Visor:** [three.js](https://threejs.org/), bajo licencia MIT.
- **Hecho con [Claude Code](https://claude.com/claude-code)**, usando servidores MCP para Blender y el navegador integrado.

Este es un proyecto independiente, sin afiliación oficial con la UNAM ni con la FES Aragón.
