# Ritmo para motion graphics (en español)

Tres herramientas de línea de comandos para que los cortes, las animaciones y los efectos de sonido de un video **caigan justo en el ritmo de la música**, y para revisar el render antes de entregarlo. Pensadas para reels y motion graphics hechos con código ([HyperFrames](https://hyperframes.heygen.com), GSAP, Remotion o lo que uses), pero sirven para cualquier edición.

| Herramienta | Qué hace |
|---|---|
| `ritmo.py` | Mide el **BPM**, cada pulso, cada compás y las subidas de energía de una canción; **ajusta la canción al largo exacto del video** cortando en el pulso; mide el golpe de un efecto de sonido; y entrega la grilla lista para JavaScript |
| `sfx_linea.py` | Pone los **efectos de sonido en el cuadro exacto** donde aterriza cada elemento de la animación, leyendo la línea de tiempo (`data-sfx` en el HTML o un `momentos.json`), y puede acercar cada golpe al pulso de la música |
| `qa_corto.py` | **Control de calidad** de un video terminado: volumen (LUFS) y pico, silencios, destellos, saltos bruscos, tramos quietos y hojas de contacto |

Página con ejemplos y guía paso a paso: `[a confirmar: verticeprod.com/herramientas/ritmo-para-motion/]`

## Instalar

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Necesita Python 3.10 o más nuevo y [ffmpeg](https://ffmpeg.org/) (para `qa_corto.py`).

## Probar con los ejemplos

El repo no trae música ni efectos de terceros: `ejemplos/generar_ejemplos.py` los crea con código (una base a 90 BPM con una subida en el compás 5, y tres efectos: pop, whoosh y golpe). Son de dominio público.

```bash
python3 ejemplos/generar_ejemplos.py
python3 ritmo.py analizar ejemplos/base-90bpm.wav --js
python3 ritmo.py ajustar ejemplos/base-90bpm.wav 15 -o musica.wav
python3 sfx_linea.py ejemplos/composicion --html --linea ejemplos/momentos.json --pulso musica.ritmo.json --banco ejemplos/sfx --seco
```

## `ritmo.py`

```bash
python3 ritmo.py analizar cancion.wav [-o ritmo.json] [--js]
python3 ritmo.py ajustar cancion.wav 30 [-o musica.wav] [--subida 8] [--js]
python3 ritmo.py pico efecto.wav            # o una carpeta entera
```

- **analizar:** BPM (calculado con una recta sobre todos los pulsos, no redondeado a un cuadro), cada pulso, el primer tiempo de cada compás (4/4), las subidas de energía y si la canción termina en fade o en seco. La grilla se extiende con el mismo pulso donde el detector no ve golpes (una intro suave o una cola en fade).
- **ajustar:** deja la canción del largo del video. Conserva su inicio y su final propios y quita (o repite) pulsos del medio, uniendo siempre en la misma posición del compás. Rechaza uniones con un salto de volumen de más de 6 dB y evita cortar a través de una subida. Lo que sobra (menos de medio compás) sale de la cola si la canción termina en fade, o del inicio si termina en seco, para no perder el golpe final. Con `--subida S` intenta que una subida caiga en el segundo S del video. Escribe un WAV de 48 kHz y un `.ritmo.json` con la grilla en el tiempo del video.
- **pico:** el segundo del golpe máximo de un efecto; un sonido se pone en `momento − pico` para que el golpe caiga justo.
- **--js:** imprime `const PULSOS = [...]`, `COMPASES` y `SUBIDAS` para pegar en la animación.

## `sfx_linea.py`

```html
<div id="titulo" class="clip" data-start="1.2" data-sfx="whoosh" data-sfx-en="0.3" data-sfx-vol="1.2">…</div>
```

```bash
python3 sfx_linea.py mi-proyecto --html [--linea momentos.json] [--pulso musica.ritmo.json] [--banco mis-efectos] [--seco]
```

Lee los elementos con `data-sfx` (el golpe cae en `data-start + data-sfx-en`) y los momentos de un `momentos.json` (`[{"t": 2.4, "sonido": "pop", "vol": 1.0, "nota": "…"}]`). Busca cada sonido por nombre en `<banco>/nombres.json` o como ruta dentro del banco, mide su pico si no está anotado, y escribe en `index.html` un bloque `<!-- sfx -->` con un `<audio>` por golpe, cada uno un cuadro (0,033 s) después de su imagen. Correrlo de nuevo reemplaza el bloque anterior. Con `--seco` solo muestra la tabla.

## `qa_corto.py`

```bash
python3 qa_corto.py video.mp4 carpeta-de-salida [--fps 30] [--plan plan.json] [--quieto 3]
```

Escribe `informe.md` y hojas de contacto cada 2 s. Los destellos se miden **contra los cuadros vecinos**, así que un fondo blanco o negro no cuenta como error. Marca los tramos de imagen casi quieta de más de `--quieto` segundos, y compara el volumen con la meta de redes (−14 LUFS, pico de −1 dBTP o menos).

## Créditos y licencias

- **Código:** MIT (`LICENSE`), © Nico Amaya Garcés · Vértice Producciones.
- **`qa_corto.py`:** adaptado de `short_qa.py` de [claude-animated-shorts](https://github.com/mromidev/claude-animated-shorts) (MIT, © 2026 Mr omi, ver `LICENSE-claude-animated-shorts.txt`). Cambios: en español, cualquier formato, destellos relativos a los vecinos y umbral de tramos quietos.
- **Ideas:** unir canciones en compases con tope de 6 dB, de `om sound` de [huashu-motion](https://github.com/alchaincyf/huashu-motion) (MIT); un sonido por cada aterrizaje de la línea de tiempo, de [Blueprint](https://github.com/Nyxera0x/blueprint) (MIT). No se copió código de ninguno.
- **Audio de ejemplo:** generado con código, dominio público (CC0).
- **Análisis de audio:** [librosa](https://librosa.org) (ISC).

Hecho por **Nico Amaya Garcés · Vértice Producciones · Chile**.

## Contacto

Vértice Producciones · contacto@verticeprod.com · https://verticeprod.com/
