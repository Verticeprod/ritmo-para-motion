#!/usr/bin/env python3
"""ritmo.py — el pulso de una canción, para cortar y animar a tiempo (HyperFrames, Resolve).

Uso (necesita librosa: pip install -r requirements.txt):
  python3 -I ritmo.py analizar <canción> [-o ritmo.json] [--js]
      BPM, cada pulso, cada compás (4/4), las subidas de energía y si termina en fade o en seco.
  python3 -I ritmo.py ajustar <canción> <segundos> [-o musica.wav] [--subida S] [--js]
      Deja la canción del largo del video: conserva su inicio y su final propios y quita (o repite) pulsos del medio,
      uniendo siempre en la misma posición del compás. Rechaza uniones con un salto de volumen de más de 6 dB.
      --subida S intenta que una subida de la canción caiga en el segundo S del video (el golpe fuerte de la pieza).
      Escribe el WAV (48 kHz estéreo) y, al lado, <salida>.ritmo.json con la grilla en el tiempo del video.
  python3 -I ritmo.py pico <efecto.wav | carpeta> ...
      Segundo del golpe máximo de cada efecto: inicio del archivo = momento del video − pico.

--js imprime la grilla lista para pegar en la composición: const PULSOS = [...], COMPASES = [...], SUBIDAS = [...].
Ideas tomadas de huashu-motion (`om sound`, MIT): unir en compases, nunca a través de una subida, y tope de 6 dB.
"""
import json
import os
import sys

try:
    import numpy as np
    import librosa
    import soundfile as sf
except ImportError:
    sys.exit("Falta librosa, numpy o soundfile. Instala con: pip install -r requirements.txt")

SR_AN = 22050          # análisis en mono a 22 kHz
HOP = 512
SR_OUT = 48000
SALTO_MAX_DB = 6.0     # unión rechazada si el volumen cambia más que esto
FUNDIDO = 0.03         # fundido de potencia constante en la unión (s)


# ---------------------------------------------------------------- análisis

def analizar(ruta):
    y, sr = librosa.load(ruta, sr=SR_AN, mono=True)
    dur = len(y) / sr
    _, yp = librosa.effects.hpss(y)
    oenv = librosa.onset.onset_strength(y=yp, sr=sr, hop_length=HOP)
    tempo, beats = librosa.beat.beat_track(onset_envelope=oenv, sr=sr, hop_length=HOP, units="frames")
    t_beats = librosa.frames_to_time(beats, sr=sr, hop_length=HOP)
    if len(t_beats) < 8:
        sys.exit(f"{ruta}: muy pocos pulsos detectados ({len(t_beats)}); ¿es una pista sin ritmo?")
    # El pulso sale de una recta sobre todos los pulsos: cada uno se redondea a un cuadro de 23 ms, la recta no.
    pulso = float(np.polyfit(np.arange(len(t_beats)), t_beats, 1)[0])
    tempo = 60.0 / pulso
    # Al inicio (una intro suave) el detector suele partir tarde: la grilla se extiende hacia atrás con el mismo pulso.
    previos = np.arange(t_beats[0] - pulso, 0.05, -pulso)[::-1]
    if len(previos):
        t_beats = np.concatenate([previos, t_beats])
        beats = np.concatenate([librosa.time_to_frames(previos, sr=sr, hop_length=HOP), beats])
    # En una cola con fade casi no se detectan pulsos: la grilla sigue con el mismo pulso hasta el final.
    detectados = len(t_beats)
    extra = np.arange(t_beats[-1] + pulso, dur - 0.25, pulso)
    if len(extra):
        t_beats = np.concatenate([t_beats, extra])
        beats = np.concatenate([beats, librosa.time_to_frames(extra, sr=sr, hop_length=HOP)])
    # Primer tiempo del compás: la fase (0-3) cuyos pulsos tienen más graves (bombo).
    mel = librosa.feature.melspectrogram(y=y, sr=sr, hop_length=HOP, n_mels=64, fmax=8000)
    graves = librosa.onset.onset_strength(S=librosa.power_to_db(mel[:6]), sr=sr, hop_length=HOP)
    g = graves[np.clip(beats, 0, len(graves) - 1)]
    fase = int(np.argmax([g[p::4].mean() for p in range(4)]))
    # Energía por pulso (dB RMS) para subidas y para medir uniones.
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=HOP)[0]
    lim = list(beats) + [len(rms)]
    e_pulso = np.array([20 * np.log10(rms[a:max(a + 1, b)].mean() + 1e-9) for a, b in zip(lim[:-1], lim[1:])])
    compases = [i for i in range(fase, len(t_beats), 4)]
    e_comp = np.array([e_pulso[i:i + 4].mean() for i in compases])
    subidas = []
    for k in range(2, len(compases)):
        if compases[k] < detectados and e_comp[k] - max(e_comp[k - 2], e_comp[k - 1]) >= 3.0:
            subidas.append(compases[k])
    # Cromagrama por pulso, para unir donde la armonía se parece.
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=HOP)
    ch_pulso = librosa.util.sync(chroma, beats, aggregate=np.median)[:, 1:len(t_beats) + 1]
    # Final: fade si los últimos 3 s bajan más de 10 dB respecto de los 10 s anteriores.
    def db(a, b):
        s = y[int(a * sr):int(b * sr)]
        return 20 * np.log10(np.sqrt(np.mean(s ** 2)) + 1e-9) if len(s) else -120.0
    cola = db(dur - 3, dur) - db(dur - 13, dur - 3)
    final = "fade" if cola < -10 else ("en seco" if cola > -4 else "se apaga corto")
    return {
        "archivo": os.path.abspath(ruta), "duracion": round(dur, 3), "bpm": round(tempo, 2),
        "pulso_s": round(pulso, 4),
        "pulsos": t_beats, "fase_compas": fase, "compases": compases, "subidas": subidas,
        "e_pulso": e_pulso, "chroma": ch_pulso, "final": final,
        "detectados": detectados,
    }


def resumen(a, t_beats=None, fin=None):
    tb = a["pulsos"] if t_beats is None else t_beats
    fin = a["duracion"] if fin is None else fin
    ok = lambda i: i < len(tb) and 0 <= tb[i] < fin
    pulsos = [round(float(tb[i]), 3) for i in range(len(tb)) if ok(i)]
    return {
        "bpm": round(a["bpm"], 2), "pulso_s": a["pulso_s"], "final": a["final"],
        "primer_pulso": pulsos[0] if pulsos else None,
        "pulsos": pulsos,
        "compases": [round(float(tb[i]), 3) for i in a["compases"] if ok(i)],
        "subidas": [round(float(tb[i]), 3) for i in a["subidas"] if ok(i)],
    }


def js(r):
    f = lambda xs: "[" + ", ".join(f"{x:.3f}" for x in xs) + "]"
    return (f"// {r['bpm']} BPM, pulso {r['pulso_s']} s\n"
            f"const PULSOS = {f(r['pulsos'])};\nconst COMPASES = {f(r['compases'])};\nconst SUBIDAS = {f(r['subidas'])};")


# ---------------------------------------------------------------- ajuste al largo del video

def ajustar(a, objetivo, subida=None):
    """Busca una unión pulso i -> pulso j (misma posición en el compás) tal que
    [0, t_i) + [t_j, fin) dure lo más parecido al objetivo. j > i acorta; j < i repite."""
    tb, dur, fase = a["pulsos"], a["duracion"], a["fase_compas"]
    n = len(tb)
    if abs(dur - objetivo) < a["pulso_s"] / 2:
        return None
    e, ch = a["e_pulso"], a["chroma"]
    subidas = set(a["subidas"])
    cands = []
    for i in range(2, n - 1):
        for j in range(2, n - 1):
            if i == j or (i - j) % 4:
                continue
            largo = tb[i] + (dur - tb[j])
            # Quitar o repetir en la misma posición del compás mueve el largo de a compases enteros;
            # lo que sobra (menos de medio compás) se resuelve en render(). Sobrar es mejor que faltar.
            err = abs(largo - objetivo)
            if err > a["pulso_s"] * 2.05:
                continue
            err = err if largo >= objetivo else err * 2.5
            salto = abs(e[i - 1] - e[j])
            if salto > SALTO_MAX_DB:
                continue
            # nunca a través de una subida: no saltarse una subida ni cortar justo antes de ella
            cruza = any(min(i, j) < s <= max(i, j) for s in subidas) and j > i
            sim = float(np.dot(ch[:, i - 1], ch[:, j - 1]) /
                        (np.linalg.norm(ch[:, i - 1]) * np.linalg.norm(ch[:, j - 1]) + 1e-9))
            costo = err * 2 + salto * 0.3 + (1 - sim) * 3 + (1.5 if cruza else 0)
            costo += 0 if (i - fase) % 4 == 0 else 0.5          # preferir unir en el primer tiempo del compás
            if subida is not None and subidas:
                t_sub = [(tb[s] if s < i else tb[i] + tb[s] - tb[j]) for s in subidas if s < i or s >= j]
                if t_sub:
                    costo += min(abs(t - subida) for t in t_sub) * 1.0
            cands.append((costo, i, j, largo, salto, sim))
    if not cands:
        sys.exit("No hay una unión limpia (salto de volumen ≤ 6 dB) que deje la canción de ese largo. "
                 "Prueba otra pista o un largo distinto.")
    return min(cands)


def render(a, union, objetivo, salida):
    y, sr = librosa.load(a["archivo"], sr=SR_OUT, mono=False)
    if y.ndim == 1:
        y = np.stack([y, y])
    if union is None:
        out = y
        i = j = None
    else:
        _, i, j, _, _, _ = union
        ti, tj = int(a["pulsos"][i] * sr), int(a["pulsos"][j] * sr)
        f = int(FUNDIDO * sr)
        cab, cola = y[:, :ti + f], y[:, tj:]
        x = np.linspace(0, np.pi / 2, f)
        mezcla = cab[:, -f:] * np.cos(x) + cola[:, :f] * np.sin(x)
        out = np.concatenate([cab[:, :-f], mezcla, cola[:, f:]], axis=1)
    n = int(round(objetivo * sr))
    salto_inicio = 0.0
    if out.shape[1] > n:
        sobra = out.shape[1] - n
        if a["final"] == "en seco":          # el golpe final se respeta: lo que sobra sale del inicio
            out = out[:, sobra:]
            salto_inicio = sobra / sr
            f = min(int(0.25 * sr), n)
            out[:, :f] *= np.linspace(0, 1, f)
        else:                                # termina en fade: se acorta la cola con un fade
            out = out[:, :n]
            f = min(int(1.5 * sr), n)
            out[:, -f:] *= np.linspace(1, 0, f) ** 2
    elif out.shape[1] < n:                   # falta un poco: silencio al final
        out = np.pad(out, ((0, 0), (0, n - out.shape[1])))
    sf.write(salida, out.T, sr, subtype="PCM_24")
    # grilla en el tiempo del video
    tb = np.asarray(a["pulsos"])
    if union is None:
        t_video = tb
    else:
        t_video = np.concatenate([tb[:i], tb[j:] - tb[j] + tb[i]])
        a = dict(a)
        idx = list(range(i)) + list(range(j, len(tb)))
        mapa = {orig: k for k, orig in enumerate(idx)}
        a["compases"] = [mapa[c] for c in a["compases"] if c in mapa]
        a["subidas"] = [mapa[s] for s in a["subidas"] if s in mapa]
    t_video = t_video - salto_inicio
    a = dict(a)
    a["salto_inicio"] = salto_inicio
    # Se conservan los índices: los pulsos que quedan antes del 0 o después del final salen al armar el resumen.
    return a, t_video


# ---------------------------------------------------------------- pico de un efecto

def pico(ruta):
    y, sr = librosa.load(ruta, sr=SR_AN, mono=True)
    rms = librosa.feature.rms(y=y, frame_length=256, hop_length=64)[0]
    return round(float(librosa.frames_to_time(int(np.argmax(rms)), sr=sr, hop_length=64)), 3), round(len(y) / sr, 3)


# ---------------------------------------------------------------- CLI

def main(argv):
    if len(argv) < 2 or argv[0] not in ("analizar", "ajustar", "pico"):
        print(__doc__)
        return 1
    cmd, args = argv[0], argv[1:]
    quiere_js = "--js" in args
    args = [x for x in args if x != "--js"]
    def opcion(nombre, defecto=None):
        if nombre in args:
            k = args.index(nombre)
            v = args[k + 1]
            del args[k:k + 2]
            return v
        return defecto

    if cmd == "pico":
        rutas = []
        for r in args:
            if os.path.isdir(r):
                for raiz, _, archivos in os.walk(r):
                    rutas += [os.path.join(raiz, f) for f in sorted(archivos) if f.lower().endswith((".wav", ".mp3", ".aif", ".aiff", ".flac", ".ogg"))]
            else:
                rutas.append(r)
        for r in rutas:
            p, d = pico(r)
            print(f"{p:7.3f} s  (dura {d:.2f} s)  {r}")
        return 0

    if cmd == "analizar":
        salida = opcion("-o")
        a = analizar(args[0])
        r = resumen(a)
        print(f"{os.path.basename(args[0])}: {a['duracion']:.2f} s, {r['bpm']} BPM (pulso {r['pulso_s']} s), "
              f"primer pulso {r['primer_pulso']} s, {len(r['compases'])} compases, final {r['final']}")
        print("subidas (s):", ", ".join(f"{t:.2f}" for t in r["subidas"]) or "ninguna clara")
        if salida:
            json.dump({"archivo": a["archivo"], "duracion": a["duracion"], **r}, open(salida, "w"), indent=1)
            print("escrito", salida)
        if quiere_js:
            print(js(r))
        return 0

    # ajustar
    salida = opcion("-o", "musica.wav")
    sub = opcion("--subida")
    sub = float(sub) if sub is not None else None
    ruta, objetivo = args[0], float(args[1])
    a = analizar(ruta)
    union = ajustar(a, objetivo, sub)
    a2, t_video = render(a, union, objetivo, salida)
    r = resumen(a2, t_video, objetivo)
    if union is None:
        print(f"La canción ya dura {a['duracion']:.2f} s: solo se recorta o rellena a {objetivo} s.")
    else:
        _, i, j, largo, salto, sim = union
        accion = "se quitan" if j > i else "se repiten"
        print(f"Unión en {a['pulsos'][i]:.2f} s → {a['pulsos'][j]:.2f} s de la canción ({accion} {abs(j - i)} pulsos), "
              f"cae en el segundo {a['pulsos'][i]:.2f} del video; salto {salto:.1f} dB, parecido armónico {sim:.2f}; "
              f"largo natural {largo:.2f} s → {objetivo} s.")
    print(f"Subidas en el video (s): {', '.join(f'{t:.2f}' for t in r['subidas']) or 'ninguna'}")
    if a2.get("salto_inicio"):
        print(f"La canción termina en seco: se recortaron {a2['salto_inicio']:.2f} s del inicio para no perder el golpe final.")
    if sub is not None:
        if r["subidas"]:
            mas_cerca = min(r["subidas"], key=lambda t: abs(t - sub))
            print(f"Subida pedida en {sub:.2f} s: la más cercana cae en {mas_cerca:.2f} s "
                  f"({mas_cerca - sub:+.2f} s). Si no calza, mueve el golpe de la pieza a ese segundo.")
        else:
            print(f"Subida pedida en {sub:.2f} s: ninguna subida de la canción sobrevive a este largo; "
                  "prueba otra pista o pon el golpe en un primer tiempo de compás (COMPASES).")
    meta = os.path.splitext(salida)[0] + ".ritmo.json"
    json.dump({"origen": a["archivo"], "duracion": objetivo, **r}, open(meta, "w"), indent=1)
    print("escrito", salida, "y", meta)
    if quiere_js:
        print(js(r))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
