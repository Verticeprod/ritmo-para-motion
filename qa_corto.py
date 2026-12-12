"""Control de calidad de un corto ya renderizado, cuadro por cuadro, sin lista de cortes.

Uso: python3 qa_corto.py <video> <carpeta de salida> [--fps 30] [--plan plan.json] [--quieto 3]

Mide en el video entero:
  - formato: tamaño, cuadros por segundo, duración, audio;
  - volumen: LUFS integrados, rango y pico verdadero (meta del flujo: −14 LUFS ±1 y pico de −1 dBTP o menos);
  - silencios de más de 0,3 s bajo −45 dB;
  - destellos negros o blancos no planificados (un cuadro que se aparta de golpe del brillo de sus vecinos; un
    fondo claro u oscuro no cuenta) y saltos bruscos de imagen no planificados (un cuadro que cambia más de 3 veces
    lo normal a su alrededor);
  - tramos quietos: imagen casi detenida por más de --quieto segundos (regla del flujo: ninguno de más de 3 s);
  - cuánto del video está casi quieto, y el brillo, contraste y saturación de cada toma si hay plan;
  - hojas de contacto cada 2 s (10×6 cuadros, con su número), para revisar a ojo.

plan.json (opcional): {"tomas": [{"id": 1, "a": 0, "b": 130}, ...], "planificados": [[130, 134], ...]}
(a y b en cuadros; los «planificados» son destellos o fundidos a propósito, que no se cuentan como error).

Escribe <salida>/informe.md, <salida>/porcuadro.npz y <salida>/hoja_NNNN.jpg.
Adaptado de short_qa.py de claude-animated-shorts (MIT, © 2026 mromidev), 2026-12-12: en español, cualquier
formato (no solo vertical), umbral de tramos quietos según el flujo de Vértice, y sin rutas fijas.
"""
import argparse
import json
import os
import subprocess
import sys

try:
    import numpy as np
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("Falta numpy o Pillow. Instala con: pip install -r requirements.txt")


def correr(*a):
    return subprocess.run(a, capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("salida")
    ap.add_argument("--fps", type=float, default=30.0, help="cuadros por segundo para el análisis (por defecto 30)")
    ap.add_argument("--plan", help="JSON con tomas y momentos planificados")
    ap.add_argument("--quieto", type=float, default=3.0, help="segundos de imagen casi quieta que se marcan (3)")
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    plan = json.load(open(a.plan)) if a.plan else {}
    planificados = set()
    for x, y in plan.get("planificados", []):
        planificados.update(range(x - 1, y + 1))

    R = []
    pr = json.loads(correr("ffprobe", "-v", "error", "-show_entries",
                           "stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels:format=duration",
                           "-of", "json", a.video).stdout)
    v = next(s for s in pr["streams"] if s["codec_type"] == "video")
    au = [s for s in pr["streams"] if s["codec_type"] == "audio"]
    W, H = int(v["width"]), int(v["height"])
    R.append(f"# Control de calidad: {os.path.basename(a.video)}\n")
    R.append(f"FORMATO {W}×{H}, {v['r_frame_rate']} cps, {float(pr['format']['duration']):.3f} s; audio: "
             + (", ".join(f"{s['codec_name']} {s['sample_rate']} Hz {s['channels']} canales" for s in au) if au else "NINGUNO"))
    if au:
        e = correr("ffmpeg", "-hide_banner", "-nostats", "-i", a.video, "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-").stderr
        cola = e[e.rfind("Summary:"):]
        lineas = [l.strip() for l in cola.splitlines() if l.strip().startswith(("I:", "LRA:", "Peak:"))]
        R.append("VOLUMEN " + " | ".join(lineas) + "   (meta: −14 LUFS ±1, pico ≤ −1 dBTP)")
        e = correr("ffmpeg", "-hide_banner", "-nostats", "-i", a.video, "-map", "0:a:0", "-af", "silencedetect=n=-45dB:d=0.3", "-f", "null", "-").stderr
        sil = [l.split("] ")[-1] for l in e.splitlines() if "silence_" in l]
        R.append("SILENCIOS " + ("; ".join(sil) if sil else "ninguno"))

    # cuadros a baja resolución, manteniendo la proporción
    w = 180 if W >= H else 108
    h = int(round(w * H / W / 2)) * 2
    crudo = subprocess.run(["ffmpeg", "-v", "error", "-i", a.video, "-vf", f"fps={a.fps},scale={w}:{h}:flags=area",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    F = np.frombuffer(crudo, np.uint8).reshape(-1, h, w, 3)
    n = len(F)
    f32 = F.astype(np.float32) / 255
    luma = f32 @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    mx, mn = f32.max(-1), f32.min(-1)
    sat = np.where(mx > 0.06, (mx - mn) / np.maximum(mx, 1e-6), 0)
    L = luma.reshape(n, -1)
    est = {"brillo": L.mean(1), "contraste": L.std(1), "p2": np.percentile(L, 2, 1), "p98": np.percentile(L, 98, 1),
           "saturacion": sat.reshape(n, -1).mean(1)}
    dif = np.abs(np.diff(F.astype(np.int16), axis=0)).mean(axis=(1, 2, 3))
    med = np.array([np.median(dif[max(0, i - 8):i + 9]) for i in range(len(dif))])
    saltos = [i + 1 for i in range(len(dif)) if dif[i] > 3 * med[i] + 1.0 and (i + 1) not in planificados]
    # destello = un cuadro que se aparta de golpe del brillo de sus vecinos (un fondo claro u oscuro no cuenta)
    b = est["brillo"]
    vecinos = np.array([np.median(np.concatenate([b[max(0, i - 8):i], b[i + 1:i + 9]])) if n > 1 else b[i] for i in range(n)])
    negros = [i for i in range(n) if b[i] < 0.04 and vecinos[i] > 0.15 and i not in planificados]
    blancos = [i for i in range(n) if b[i] > 0.93 and vecinos[i] < 0.80 and i not in planificados]
    tramo_negro = int((b < 0.04).sum())
    minimo = int(round(a.quieto * a.fps))
    quietos, ini = [], None
    for i in range(len(dif)):
        if dif[i] < 0.3:
            ini = i if ini is None else ini
        else:
            if ini is not None and i - ini >= minimo:
                quietos.append((ini, i))
            ini = None
    if ini is not None and len(dif) - ini >= minimo:
        quietos.append((ini, len(dif)))
    seg = lambda c: f"{c / a.fps:.2f}"
    R.append(f"\nCUADROS {n} a {a.fps:g} cps")
    R.append(f"DESTELLOS NEGROS {len(negros)}: " + (", ".join(seg(c) + " s" for c in negros[:20]) or "ninguno")
             + f"   (cuadros negros en total: {tramo_negro})")
    R.append(f"DESTELLOS BLANCOS NO PLANIFICADOS {len(blancos)}: " + (", ".join(seg(c) + " s" for c in blancos[:20]) or "ninguno"))
    R.append(f"SALTOS BRUSCOS NO PLANIFICADOS {len(saltos)}: " + (", ".join(seg(c) + " s" for c in saltos[:30]) or "ninguno")
             + "   (un corte a propósito también cuenta: revisar cada uno en la hoja)")
    R.append(f"TRAMOS QUIETOS de más de {a.quieto:g} s: " + (", ".join(f"{seg(x)}–{seg(y)} s" for x, y in quietos) or "ninguno"))
    R.append(f"MOVIMIENTO diferencia media {dif.mean():.2f}; cuadros casi quietos: {int((dif < 0.3).sum())} "
             f"({(dif < 0.3).mean() * 100:.0f} %)")
    R.append("\nPOR TOMA (medianas: brillo / contraste / p2 / p98 / saturación)")
    for s in plan.get("tomas") or [{"id": 0, "a": 0, "b": n}]:
        x, y = s["a"], min(s["b"], n)
        if x < y:
            R.append(f"  toma {s['id']:>2} c{x}-{y - 1}: " + " / ".join(f"{np.median(est[k][x:y]):.3f}" for k in est))
    np.savez(os.path.join(a.salida, "porcuadro.npz"), dif=dif, **est)

    # hojas de contacto cada 2 s
    paso = int(round(2 * a.fps))
    cols = 10
    filas = (paso + cols - 1) // cols
    for k in range(0, n, paso):
        hoja = Image.new("RGB", (w * cols, h * filas), "black")
        d = ImageDraw.Draw(hoja)
        for j in range(min(paso, n - k)):
            x, y = (j % cols) * w, (j // cols) * h
            hoja.paste(Image.fromarray(F[k + j]), (x, y))
            d.rectangle([x, y, x + 38, y + 12], fill="black")
            d.text((x + 2, y + 1), str(k + j), fill="yellow")
        hoja.save(os.path.join(a.salida, f"hoja_{k:04d}.jpg"), quality=85)
    texto = "\n".join(R) + "\n"
    open(os.path.join(a.salida, "informe.md"), "w", encoding="utf-8").write(texto)
    print(texto)


if __name__ == "__main__":
    main()
