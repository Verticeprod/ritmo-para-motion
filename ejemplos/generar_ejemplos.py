#!/usr/bin/env python3
"""Genera los audios de ejemplo con código, para que el repo no traiga música ni efectos de terceros.

  python3 ejemplos/generar_ejemplos.py

Escribe en ejemplos/:
  base-90bpm.wav   32 s a 90 BPM: 4 compases tranquilos, subida en el compás 5 (entra la batería completa) y cierre en fade
  sfx/pop.wav, sfx/whoosh.wav, sfx/golpe.wav   tres efectos cortos
  sfx/nombres.json                              nombres cortos para sfx_linea.py

Todo lo generado aquí se entrega como dominio público (CC0).
"""
import json
import os

import numpy as np
import soundfile as sf

SR = 44100
AQUI = os.path.dirname(os.path.abspath(__file__))
rng = np.random.default_rng(7)


def env(n, ataque, caida):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(ataque, 1e-4)) * np.exp(-t / caida)


def bombo():
    n = int(0.35 * SR); t = np.arange(n) / SR
    f = 110 * np.exp(-t * 18) + 45
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.002, 0.12)


def caja():
    n = int(0.25 * SR)
    return (rng.standard_normal(n) * 0.6 + np.sin(2 * np.pi * 190 * np.arange(n) / SR) * 0.4) * env(n, 0.001, 0.06)


def hihat():
    n = int(0.06 * SR); x = rng.standard_normal(n)
    x = np.diff(x, prepend=0)  # agudo
    return x * env(n, 0.0005, 0.015) * 0.5


def acorde(seg, notas):
    n = int(seg * SR); t = np.arange(n) / SR
    x = sum(np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t) for f in notas) / len(notas)
    return x * np.minimum(1, t / 0.08) * np.minimum(1, (seg - t) / 0.3)


def base():
    bpm, compases = 90, 12
    pulso = 60 / bpm
    dur = compases * 4 * pulso
    y = np.zeros(int((dur + 1) * SR))

    def poner(sonido, t, g):
        i = int(t * SR); y[i:i + len(sonido)] += sonido[: len(y) - i] * g

    progresion = [(220, 277.2, 329.6), (196, 246.9, 293.7), (174.6, 220, 261.6), (196, 246.9, 293.7)]
    for c in range(compases):
        t0 = c * 4 * pulso
        lleno = c >= 4  # subida en el compás 5
        poner(acorde(4 * pulso, progresion[c % 4]), t0, 0.18 if lleno else 0.12)
        for p in range(4):
            tp = t0 + p * pulso
            if p in (0, 2) or lleno:
                poner(bombo(), tp, 0.9 if p in (0, 2) else 0.5)
            if lleno and p in (1, 3):
                poner(caja(), tp, 0.55)
            for k in range(2 if not lleno else 4):
                poner(hihat(), tp + k * pulso / (2 if not lleno else 4), 0.35)
    fade = int(4 * pulso * SR)
    fin = int(dur * SR)
    y[fin - fade:fin] *= np.linspace(1, 0, fade) ** 2
    y = y[:fin]
    return y / np.max(np.abs(y)) * 0.8


def pop():
    n = int(0.25 * SR); t = np.arange(n) / SR
    f = 900 * np.exp(-t * 30) + 500
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.003, 0.05)
    return np.concatenate([np.zeros(int(0.05 * SR)), x])  # golpe a los ~0,05 s


def whoosh():
    n = int(0.7 * SR); t = np.arange(n) / SR
    ruido = rng.standard_normal(n)
    # suavizado variable: sube y baja con el «paso» del objeto
    curva = np.exp(-((t - 0.32) ** 2) / (2 * 0.09 ** 2))
    x = np.convolve(ruido, np.ones(12) / 12, mode="same") * curva
    return x


def golpe():
    n = int(0.6 * SR); t = np.arange(n) / SR
    f = 70 * np.exp(-t * 6) + 35
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.002, 0.18) + rng.standard_normal(n) * env(n, 0.0005, 0.01) * 0.3
    return np.concatenate([np.zeros(int(0.02 * SR)), x])


def guardar(ruta, x):
    x = x / np.max(np.abs(x)) * 0.8
    sf.write(ruta, x.astype(np.float32), SR, subtype="PCM_16")


def main():
    os.makedirs(os.path.join(AQUI, "sfx"), exist_ok=True)
    guardar(os.path.join(AQUI, "base-90bpm.wav"), base())
    guardar(os.path.join(AQUI, "sfx", "pop.wav"), pop())
    guardar(os.path.join(AQUI, "sfx", "whoosh.wav"), whoosh())
    guardar(os.path.join(AQUI, "sfx", "golpe.wav"), golpe())
    json.dump({"_nota": "Nombres cortos de efectos. pico = segundo del golpe máximo; null = lo mide ritmo.py.",
               "sonidos": {"pop": {"archivo": "pop.wav", "pico": None},
                           "whoosh": {"archivo": "whoosh.wav", "pico": None},
                           "golpe": {"archivo": "golpe.wav", "pico": None}}},
              open(os.path.join(AQUI, "sfx", "nombres.json"), "w"), ensure_ascii=False, indent=1)
    print("listo: ejemplos/base-90bpm.wav y ejemplos/sfx/")


if __name__ == "__main__":
    main()
