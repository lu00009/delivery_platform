"""Ethiopian dishes, drawn as lit height maps seen from above."""
from __future__ import annotations

import numpy as np
from PIL import Image

N = 768  # rendered size; scaled down to the icon size, which also smooths edges
_axis = (np.arange(N) + 0.5) / N * 2 - 1
X, Y = np.meshgrid(_axis, _axis)
_freq = np.hypot(np.fft.fftfreq(N)[:, None], np.fft.fftfreq(N)[None, :])


def rgb(value: str) -> np.ndarray:
    return np.array([int(value[i : i + 2], 16) for i in (1, 3, 5)]) / 255


def blur(field: np.ndarray, sigma: float) -> np.ndarray:
    kernel = np.exp(-2 * (np.pi * _freq * sigma * N / 2) ** 2)
    return np.fft.ifft2(np.fft.fft2(field) * kernel).real


def step(low: float, high: float, field: np.ndarray) -> np.ndarray:
    t = np.clip((field - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


class Dish:
    def __init__(self, seed: int) -> None:
        self.rng = np.random.default_rng(seed)
        self.height = np.zeros((N, N))
        self.color = np.zeros((N, N, 3))
        self.alpha = np.zeros((N, N))
        self.gloss = np.zeros((N, N))

    def noise(self, scale: float) -> np.ndarray:
        """Smooth noise from -1 to 1 with features of about `scale`."""
        field = blur(self.rng.standard_normal((N, N)), scale)
        return np.clip(field / (2.5 * field.std()), -1, 1)

    def put(self, mask, height, color, gloss=0.2, mottle=0.0, scale=0.03) -> None:
        shade = 1 + mottle * self.noise(scale)
        m = mask[..., None]
        self.color = self.color * (1 - m) + np.clip(color * shade[..., None], 0, 1) * m
        self.height = self.height * (1 - mask) + height * mask
        self.gloss = self.gloss * (1 - mask) + gloss * mask
        self.alpha = np.maximum(self.alpha, mask)

    def injera(self, radius: float = 0.95) -> None:
        r = np.hypot(X, Y) * (1 + 0.012 * self.noise(0.12))
        eyes = step(0.25, 0.7, self.noise(0.007)) * step(radius, radius - 0.05, r)
        dome = 0.07 * np.sqrt(np.clip(1 - (r / radius) ** 8, 0, 1))
        self.put(step(radius, radius - 0.012, r), dome - 0.008 * eyes, rgb("#E3BE92"), 0.08, 0.10, 0.09)
        self.color *= (1 - 0.13 * eyes)[..., None]
        self.color *= (1 - 0.22 * step(radius - 0.09, radius, r))[..., None]

    def bowl(self, radius: float, rim: str, inside: str, depth: float = 0.12) -> None:
        r = np.hypot(X, Y)
        ring = np.sqrt(np.clip(1 - ((r - radius + 0.06) / 0.06) ** 2, 0, 1))
        self.put(step(radius, radius - 0.012, r), 0.1 + 0.09 * ring, rgb(rim), 0.55, 0.05)
        self.put(step(radius - 0.1, radius - 0.13, r), 0.1 - depth * np.ones_like(r), rgb(inside), 0.2)

    def handles(self, radius: float, color: str) -> None:
        for side in (-1, 1):
            d = np.hypot((X - side * radius) / 0.8, Y / 1.5)
            ring = np.abs(d - 0.12)
            self.put(step(0.05, 0.035, ring), 0.12 * np.sqrt(np.clip(1 - (ring / 0.05) ** 2, 0, 1)), rgb(color), 0.55)

    def stew(self, x, y, radius, color, *, rise=0.13, lumps=0.02, lump=0.02, gloss=0.5, mottle=0.12, squash=1.0) -> None:
        r = np.hypot(X - x, (Y - y) * squash) * (1 + 0.10 * self.noise(0.07))
        mask = step(radius, radius - 0.03, r)
        dome = rise * np.sqrt(np.clip(1 - (r / radius) ** 2.6, 0, 1))
        base = blur(self.height, 0.02)
        self.put(mask, base + dome + lumps * self.noise(lump), rgb(color), gloss, mottle, lump)

    def chunks(self, x, y, radius, colors, count, size, *, rise=0.10, gloss=0.45, aspect=1.4) -> None:
        for _ in range(count):
            a, d = self.rng.uniform(0, 2 * np.pi), radius * np.sqrt(self.rng.uniform())
            cx, cy, turn = x + d * np.cos(a), y + d * np.sin(a), self.rng.uniform(0, np.pi)
            s = size * self.rng.uniform(0.8, 1.2)
            u = (X - cx) * np.cos(turn) + (Y - cy) * np.sin(turn)
            v = (Y - cy) * np.cos(turn) - (X - cx) * np.sin(turn)
            r = ((np.abs(u) / (s * aspect)) ** 3 + (np.abs(v) / s) ** 3) ** (1 / 3)
            top = self.height[np.clip(int((cy + 1) * N / 2), 0, N - 1), np.clip(int((cx + 1) * N / 2), 0, N - 1)]
            body = top * 0.6 + rise * np.sqrt(np.clip(1 - np.clip(r, 0, 1) ** 3, 0, 1)) + 0.006 * self.noise(0.012)
            self.put(step(1, 0.93, r), body, rgb(colors[self.rng.integers(len(colors))]), gloss, 0.14, 0.02)

    def slice(self, x, y, radius, skin, flesh) -> None:
        """A ring of green pepper."""
        r = np.hypot(X - x, (Y - y) * 1.15)
        top = self.height[int((y + 1) * N / 2), int((x + 1) * N / 2)]
        self.put(step(radius, radius - 0.01, r), top + 0.05 * np.ones_like(r), rgb(skin), 0.6)
        self.put(step(radius * 0.8, radius * 0.7, r), top + 0.035 * np.ones_like(r), rgb(flesh), 0.4)
        self.put(step(radius * 0.42, radius * 0.3, r), top + 0.01 * np.ones_like(r), rgb(skin) * 0.75, 0.2)

    def egg(self, x, y, radius) -> None:
        r = np.hypot((X - x) * 0.85, Y - y)
        top = self.height[int((y + 1) * N / 2), int((x + 1) * N / 2)]
        dome = np.sqrt(np.clip(1 - (r / radius) ** 2, 0, 1))
        self.put(step(radius, radius - 0.015, r), top * 0.8 + 0.12 * dome, rgb("#FFF6E8"), 0.7)

    def render(self) -> Image.Image:
        h = blur(self.height, 0.004)
        gy, gx = np.gradient(h, 2 / N)
        n = np.dstack([-gx, -gy, np.ones_like(h)])
        n /= np.linalg.norm(n, axis=2, keepdims=True)
        light = np.array([-0.45, -0.62, 0.95])
        light /= np.linalg.norm(light)
        half = light + np.array([0, 0, 1])
        half /= np.linalg.norm(half)
        diffuse = np.clip(n @ light, 0, 1)
        shine = np.clip(n @ half, 0, 1) ** 42 * self.gloss
        hollow = np.clip((blur(h, 0.035) - h) * 5, 0, 0.45)
        lit = self.color ** 1.25 * (0.42 + 0.85 * diffuse)[..., None] * (1 - hollow)[..., None]
        # The violet bounce light of the Fluent set, from the lower right.
        bounce = np.clip(n @ np.array([0.6, 0.65, 0.35]), 0, 1) ** 2
        lit += bounce[..., None] * np.array([0.16, 0.06, 0.15]) + shine[..., None] * 0.7
        out = np.dstack([np.clip(lit, 0, 1) ** (1 / 1.15), self.alpha])
        return Image.fromarray((out * 255).round().astype(np.uint8), "RGBA")


def injera_combo() -> Image.Image:
    d = Dish(7)
    d.injera()
    d.stew(-0.50, -0.32, 0.30, "#F0B429", lumps=0.012)  # kik alicha
    d.stew(0.50, -0.32, 0.30, "#4F8A35", lumps=0.035, lump=0.012, gloss=0.3, mottle=0.25)  # gomen
    d.stew(-0.44, 0.49, 0.29, "#E8752A", lumps=0.01)  # shiro
    d.stew(0.0, -0.64, 0.24, "#FBF3E4", lumps=0.035, lump=0.013, gloss=0.15, mottle=0.04)  # ayib
    d.stew(0.45, 0.48, 0.29, "#8A4326", lumps=0.01)
    d.chunks(0.45, 0.48, 0.18, ["#9C5230", "#7F3D22", "#AD6238"], 9, 0.08)  # tibs
    d.stew(0.0, 0.06, 0.38, "#B8261A", rise=0.16, lumps=0.022, gloss=0.7)  # doro wat
    d.egg(-0.09, 0.02, 0.14)
    d.chunks(0.15, 0.14, 0.05, ["#A3401F"], 2, 0.10)
    return d.render()


def fasting_food() -> Image.Image:
    d = Dish(11)
    d.injera()
    ring = [
        ("#F2BE35", dict(lumps=0.014)),  # split peas
        ("#4F8A35", dict(lumps=0.035, lump=0.012, gloss=0.3, mottle=0.25)),  # gomen
        ("#A8295A", dict(lumps=0.03, lump=0.02)),  # beetroot
        ("#F4E3A0", dict(lumps=0.032, lump=0.017, gloss=0.3)),  # cabbage
        ("#8B5A2B", dict(lumps=0.028, lump=0.01)),  # brown lentils
    ]
    for i, (color, look) in enumerate(ring):
        a = -np.pi / 2 + i * 2 * np.pi / len(ring)
        d.stew(0.58 * np.cos(a), 0.58 * np.sin(a), 0.305, color, **look)
    d.chunks(0.58 * np.cos(-np.pi / 2 + 6 * np.pi / 5), 0.58 * np.sin(-np.pi / 2 + 6 * np.pi / 5), 0.13, ["#F08A2C"], 4, 0.05)
    d.stew(0.0, 0.0, 0.31, "#D8431F", rise=0.15, lumps=0.026, lump=0.011, gloss=0.6)  # misir
    return d.render()


def shiro_stew() -> Image.Image:
    d = Dish(3)
    d.handles(0.85, "#5A3A35")
    d.bowl(0.83, "#6B443C", "#3A2320")
    d.stew(0, 0, 0.73, "#EC7A22", rise=0.10, lumps=0.012, lump=0.035, gloss=0.7, mottle=0.10)
    for x, y, r in ((-0.36, 0.22, 0.075), (0.2, 0.42, 0.055), (0.42, -0.02, 0.06), (-0.12, 0.45, 0.045), (-0.42, -0.2, 0.05)):
        d.stew(x, y, r, "#F59A43", rise=0.04, lumps=0, gloss=0.9, mottle=0)
    for x, y, r in ((-0.1, -0.2, 0.15), (0.2, -0.3, 0.12), (0.1, 0.05, 0.13)):
        d.slice(x, y, r, "#4E9A2E", "#B9DB7A")
    return d.render()


def kitfo() -> Image.Image:
    d = Dish(5)
    d.injera()
    d.stew(-0.06, 0.16, 0.56, "#B5342B", rise=0.24, lumps=0.05, lump=0.014, gloss=0.55, mottle=0.22)
    d.stew(0.50, -0.44, 0.29, "#FBF3E4", lumps=0.04, lump=0.014, gloss=0.15, mottle=0.04)
    d.stew(-0.20, -0.60, 0.29, "#4A8432", lumps=0.035, lump=0.012, gloss=0.3, mottle=0.25)
    return d.render()


def tibs() -> Image.Image:
    d = Dish(9)
    d.handles(0.85, "#3E3A48")
    d.bowl(0.83, "#4A4556", "#2B2733")
    d.stew(0, 0, 0.72, "#7A3318", rise=0.06, lumps=0.01, gloss=0.6)
    d.chunks(0, 0, 0.56, ["#A4552C", "#8C4322", "#B9683A", "#7B391D"], 26, 0.13, rise=0.15)
    d.chunks(0, 0, 0.5, ["#5BA136", "#6DB23F"], 5, 0.05, rise=0.17, aspect=3.2, gloss=0.6)
    d.chunks(0, 0, 0.5, ["#F3D9C8", "#E7B9C6"], 5, 0.035, rise=0.17, aspect=4.0, gloss=0.6)
    d.chunks(0, 0, 0.5, ["#E23B25"], 4, 0.07, rise=0.17, gloss=0.7)
    return d.render()
