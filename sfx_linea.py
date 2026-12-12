#!/usr/bin/env python3
"""sfx_linea.py — pone los efectos de sonido de una composición de HyperFrames a partir de su línea de tiempo.

Fuentes de los momentos (se pueden juntar):
  --html            lee los elementos con data-sfx en hf/index.html y hf/compositions/*.html:
                      <div id="titulo" class="clip" data-start="1.2" data-sfx="soft" data-sfx-en="0.3" data-sfx-vol="1.2">
                    el golpe cae en data-start + data-sfx-en (segundos; por defecto 0), es decir, cuando el elemento aterriza.
  --linea x.json    lista [{"t": 2.4, "sonido": "pop", "vol": 1.0, "nota": "llega la tarjeta"}, ...]
                    (el mismo formato que escribe una película de Blender con timeline.json).
Opciones:
  --pulso musica.ritmo.json   acerca cada golpe al pulso más cercano (de ritmo.py ajustar) si está a menos de --tolerancia s (0.12)
  --seco                       muestra la tabla y no escribe nada

«sonido» es un nombre corto de <banco>/nombres.json o una ruta dentro del banco. El banco es la carpeta de efectos:
--banco DIR, o la variable SFX_BANCO, o por defecto ./sfx junto a este script.
El pico (segundo del golpe máximo del archivo) se toma de nombres.json o se mide con ritmo.py.
Cada golpe cae un cuadro (0,033 s) después de su imagen, como en agregar_sfx.py: inicio = momento + 0,033 − pico.
Escribe el bloque <!-- sfx --> ... <!-- /sfx --> en hf/index.html (reemplaza el anterior) y copia los archivos a hf/assets/sfx/.

Uso:  python3 sfx_linea.py <carpeta-del-proyecto> --html [--linea momentos.json] [--pulso musica.ritmo.json] [--banco DIR] [--seco]
Idea tomada de Blueprint (timeline.json con cada aterrizaje y un sonido en su cuadro; MIT, Nyxera0x).
"""
import glob
import html
import json
import os
import re
import shutil
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
BANCO = os.environ.get("SFX_BANCO", os.path.join(AQUI, "sfx"))
UN_CUADRO = 0.033


def opcion(args, nombre, defecto=None):
    if nombre in args:
        k = args.index(nombre)
        v = args[k + 1]
        del args[k:k + 2]
        return v
    return defecto


def resolver(sonido, nombres, BANCO):
    if sonido in nombres:
        return os.path.join(BANCO, nombres[sonido]["archivo"]), nombres[sonido].get("pico"), sonido
    ruta = sonido if os.path.isabs(sonido) else os.path.join(BANCO, sonido)
    if not os.path.exists(ruta):
        sys.exit(f"No encuentro el sonido «{sonido}» (ni en nombres.json ni en {BANCO}).")
    nombre = re.sub(r"[^a-z0-9]+", "-", os.path.splitext(os.path.basename(ruta))[0].lower()).strip("-")
    return ruta, None, nombre


def medir_pico(ruta):
    r = subprocess.run([sys.executable, "-I", os.path.join(AQUI, "ritmo.py"), "pico", ruta], capture_output=True, text=True)
    m = re.search(r"^\s*([0-9.]+) s", r.stdout, re.M)
    if not m:
        sys.exit(f"ritmo.py no pudo medir el pico de {ruta}:\n{r.stderr[-400:]}")
    return float(m.group(1))


def desde_html(hf):
    momentos = []
    archivos = [os.path.join(hf, "index.html")] + sorted(glob.glob(os.path.join(hf, "compositions", "*.html")))
    for f in archivos:
        if not os.path.exists(f):
            continue
        for tag in re.findall(r"<[a-zA-Z][^>]*\bdata-sfx=[^>]*>", open(f, encoding="utf-8").read()):
            at = dict((k, html.unescape(v)) for k, v in re.findall(r'([\w-]+)="([^"]*)"', tag))
            if "data-start" not in at:
                print(f"aviso: {os.path.basename(f)}: un elemento con data-sfx no tiene data-start; se omite ({tag[:60]}…)")
                continue
            t = float(at["data-start"]) + float(at.get("data-sfx-en", 0))
            nota = at.get("id", "") or tag[1:tag.find(" ")]
            momentos.append({"t": t, "sonido": at["data-sfx"], "vol": float(at.get("data-sfx-vol", 1.0)),
                             "nota": f"{os.path.basename(f)} #{nota}"})
    return momentos


def main(argv):
    args = list(argv)
    if not args or args[0].startswith("-"):
        print(__doc__)
        return 1
    proyecto = os.path.abspath(args.pop(0))
    linea = opcion(args, "--linea")
    pulso = opcion(args, "--pulso")
    banco = os.path.abspath(opcion(args, "--banco", BANCO))
    tol = float(opcion(args, "--tolerancia", "0.12"))
    seco = "--seco" in args
    hf = os.path.join(proyecto, "hf") if os.path.isdir(os.path.join(proyecto, "hf")) else proyecto
    idx = os.path.join(hf, "index.html")
    archivo_nombres = os.path.join(banco, "nombres.json")
    nombres = json.load(open(archivo_nombres))["sonidos"] if os.path.exists(archivo_nombres) else {}

    momentos = desde_html(hf) if "--html" in args else []
    if linea:
        momentos += [dict(m, vol=m.get("vol", 1.0), nota=m.get("nota", "")) for m in json.load(open(linea))]
    if not momentos:
        sys.exit("No hay momentos: usa --html (elementos con data-sfx) o --linea momentos.json.")
    pulsos = json.load(open(pulso))["pulsos"] if pulso else []

    filas, tags, picos = [], ["\n      <!-- sfx -->"], {}
    os.makedirs(os.path.join(hf, "assets", "sfx"), exist_ok=True)
    for k, m in enumerate(sorted(momentos, key=lambda x: x["t"])):
        ruta, pico, nombre = resolver(m["sonido"], nombres, banco)
        if pico is None:
            pico = picos.get(ruta) or medir_pico(ruta)
            picos[ruta] = pico
        t = m["t"]
        if pulsos:
            cerca = min(pulsos, key=lambda p: abs(p - t))
            if abs(cerca - t) <= tol:
                t = cerca
        ini = max(0.0, t + UN_CUADRO - pico)
        ext = os.path.splitext(ruta)[1]
        dst = f"assets/sfx/{nombre}{ext}"
        if not seco:
            shutil.copy(ruta, os.path.join(hf, dst))
        nota = m.get("nota", "").replace("--", "–")
        tags.append(f'      <audio id="sfx{k}" class="clip" data-start="{ini:.3f}" data-track-index="{40 + k}" '
                    f'data-volume="{m["vol"]}" src="{dst}"></audio> <!-- {t:.2f} s · {nombre} · {nota} -->')
        filas.append((t, m["t"], nombre, pico, ini, m["vol"], nota))
    tags.append("      <!-- /sfx -->")

    print(f"{'golpe':>7} {'pedido':>7}  {'sonido':<14} {'pico':>6} {'inicio':>7}  vol  nota")
    for t, t0, n, p, i, v, nota in filas:
        movido = "*" if abs(t - t0) > 1e-6 else " "
        print(f"{t:7.3f}{movido}{t0:7.3f}  {n:<14} {p:6.3f} {i:7.3f}  {v:<4} {nota}")
    if pulsos:
        print("* = se acercó al pulso de la música")
    if seco:
        print("(--seco: no se escribió nada)")
        return 0
    s = open(idx, encoding="utf-8").read()
    s = re.sub(r"\n\s*<!-- sfx -->.*?<!-- /sfx -->", "", s, flags=re.S)
    marca = "    </div>\n\n    <script>"
    if marca in s:
        s = s.replace(marca, "\n".join(tags) + "\n" + marca, 1)
    else:
        cierre = s.rfind("</div>")
        if cierre < 0:
            sys.exit("No encontré dónde insertar el bloque de sonidos en index.html.")
        s = s[:cierre] + "\n".join(tags) + "\n" + s[cierre:]
    open(idx, "w", encoding="utf-8").write(s)
    print(f"ok: {len(filas)} sonidos en {idx}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
