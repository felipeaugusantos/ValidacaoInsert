import math
import struct
import zlib
from pathlib import Path


SIZES = (16, 24, 32, 48, 64, 128, 256)


def clamp(v: int) -> int:
    return max(0, min(255, int(v)))


class Canvas:
    def __init__(self, size: int):
        self.size = size
        self.pixels = bytearray(size * size * 4)

    def set_pixel(self, x: int, y: int, color: tuple[int, int, int, int]) -> None:
        if x < 0 or y < 0 or x >= self.size or y >= self.size:
            return
        idx = (y * self.size + x) * 4
        sr, sg, sb, sa = color
        if sa >= 255:
            self.pixels[idx:idx + 4] = bytes((sr, sg, sb, 255))
            return
        if sa <= 0:
            return
        dr, dg, db, da = self.pixels[idx:idx + 4]
        alpha = sa / 255
        out_a = alpha + (da / 255) * (1 - alpha)
        if out_a == 0:
            return
        self.pixels[idx] = clamp((sr * alpha + dr * (da / 255) * (1 - alpha)) / out_a)
        self.pixels[idx + 1] = clamp((sg * alpha + dg * (da / 255) * (1 - alpha)) / out_a)
        self.pixels[idx + 2] = clamp((sb * alpha + db * (da / 255) * (1 - alpha)) / out_a)
        self.pixels[idx + 3] = clamp(out_a * 255)

    def rect(self, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int, int]) -> None:
        for y in range(y0, y1):
            for x in range(x0, x1):
                self.set_pixel(x, y, color)

    def rounded_rect(self, x0: int, y0: int, x1: int, y1: int, r: int, color: tuple[int, int, int, int]) -> None:
        for y in range(y0, y1):
            for x in range(x0, x1):
                dx = max(x0 + r - x, 0, x - (x1 - r - 1))
                dy = max(y0 + r - y, 0, y - (y1 - r - 1))
                if dx * dx + dy * dy <= r * r:
                    self.set_pixel(x, y, color)

    def line(self, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int, int], width: int = 1) -> None:
        dx = x1 - x0
        dy = y1 - y0
        steps = max(abs(dx), abs(dy), 1)
        radius = max(0, width // 2)
        for i in range(steps + 1):
            t = i / steps
            x = round(x0 + dx * t)
            y = round(y0 + dy * t)
            for yy in range(y - radius, y + radius + 1):
                for xx in range(x - radius, x + radius + 1):
                    if (xx - x) ** 2 + (yy - y) ** 2 <= radius * radius + 0.5:
                        self.set_pixel(xx, yy, color)

    def ellipse_outline(
        self,
        cx: int,
        cy: int,
        rx: int,
        ry: int,
        color: tuple[int, int, int, int],
        width: int = 1,
    ) -> None:
        samples = max(48, self.size * 3)
        for i in range(samples + 1):
            a = 2 * math.pi * i / samples
            x = round(cx + math.cos(a) * rx)
            y = round(cy + math.sin(a) * ry)
            self.line(x, y, x, y, color, width)


def add_gradient_background(canvas: Canvas) -> None:
    n = canvas.size
    r = max(3, n // 6)
    for y in range(n):
        for x in range(n):
            t = (x + y) / max(1, 2 * (n - 1))
            blue = (
                clamp(12 + 14 * t),
                clamp(83 + 55 * t),
                clamp(153 + 65 * t),
                255,
            )
            canvas.set_pixel(x, y, blue)
    canvas.rounded_rect(0, 0, n, n, r, (15, 98, 169, 255))
    inset = max(1, n // 18)
    canvas.rounded_rect(inset, inset, n - inset, n - inset, max(2, r - inset), (18, 112, 190, 255))


def add_database(canvas: Canvas) -> None:
    n = canvas.size
    stroke = max(1, n // 18)
    cx = n // 2
    top = n // 4
    rx = max(4, n // 4)
    ry = max(2, n // 12)
    bottom = int(n * 0.68)
    white = (245, 249, 255, 235)
    shadow = (6, 45, 82, 100)
    canvas.line(cx - rx, top + 1, cx - rx, bottom, shadow, stroke)
    canvas.line(cx + rx, top + 1, cx + rx, bottom, shadow, stroke)
    for y in (top, int(n * 0.45), int(n * 0.60), bottom):
        canvas.ellipse_outline(cx, y, rx, ry, white, stroke)
    canvas.line(cx - rx, top, cx - rx, bottom, white, stroke)
    canvas.line(cx + rx, top, cx + rx, bottom, white, stroke)


def add_code_marks(canvas: Canvas) -> None:
    n = canvas.size
    if n < 32:
        return
    yellow = (252, 211, 77, 235)
    w = max(2, n // 22)
    y = int(n * 0.33)
    canvas.line(int(n * 0.25), y, int(n * 0.17), int(n * 0.41), yellow, w)
    canvas.line(int(n * 0.17), int(n * 0.41), int(n * 0.25), int(n * 0.49), yellow, w)
    canvas.line(int(n * 0.75), y, int(n * 0.83), int(n * 0.41), yellow, w)
    canvas.line(int(n * 0.83), int(n * 0.41), int(n * 0.75), int(n * 0.49), yellow, w)


def add_check(canvas: Canvas) -> None:
    n = canvas.size
    green = (34, 197, 94, 255)
    dark = (4, 90, 55, 230)
    white = (255, 255, 255, 255)
    cx = int(n * 0.72)
    cy = int(n * 0.72)
    r = max(4, n // 5)
    canvas.rounded_rect(cx - r, cy - r, cx + r, cy + r, max(2, r // 2), dark)
    canvas.rounded_rect(cx - r + 1, cy - r + 1, cx + r - 1, cy + r - 1, max(2, r // 2), green)
    w = max(2, n // 16)
    canvas.line(cx - r // 2, cy, cx - r // 8, cy + r // 3, white, w)
    canvas.line(cx - r // 8, cy + r // 3, cx + r // 2, cy - r // 3, white, w)


def make_png(size: int) -> bytes:
    canvas = Canvas(size)
    add_gradient_background(canvas)
    add_database(canvas)
    add_code_marks(canvas)
    add_check(canvas)
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        start = y * size * 4
        raw.extend(canvas.pixels[start:start + size * 4])
    compressed = zlib.compress(bytes(raw), 9)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", compressed)
        + chunk(b"IEND", b"")
    )


def make_ico(path: Path) -> None:
    images = [(size, make_png(size)) for size in SIZES]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + len(images) * 16
    entries = []
    blobs = []
    for size, data in images:
        width = 0 if size >= 256 else size
        height = 0 if size >= 256 else size
        entries.append(struct.pack("<BBBBHHII", width, height, 0, 0, 1, 32, len(data), offset))
        blobs.append(data)
        offset += len(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + b"".join(entries) + b"".join(blobs))


if __name__ == "__main__":
    make_ico(Path("assets") / "icone.ico")
