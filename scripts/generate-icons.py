#!/usr/bin/env python3
"""Generate deterministic PNG app icons using only the Python standard library."""
from pathlib import Path
import struct
import zlib

ROOT = Path(__file__).resolve().parents[1] / "frontend" / "public"


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def png(width: int) -> bytes:
    height = width
    pixels = bytearray(width * height * 4)
    scale = width / 512

    def set_pixel(x: int, y: int, color: tuple[int, int, int, int]) -> None:
        if 0 <= x < width and 0 <= y < height:
            i = (y * width + x) * 4
            pixels[i:i + 4] = bytes(color)

    def rect(x1: int, y1: int, x2: int, y2: int, color: tuple[int, int, int, int]) -> None:
        for y in range(max(0, int(y1 * scale)), min(height, int(y2 * scale))):
            for x in range(max(0, int(x1 * scale)), min(width, int(x2 * scale))):
                set_pixel(x, y, color)

    def circle(cx: int, cy: int, radius: int, color: tuple[int, int, int, int]) -> None:
        r = radius * scale
        cx, cy = cx * scale, cy * scale
        for y in range(max(0, int(cy-r)), min(height, int(cy+r+1))):
            for x in range(max(0, int(cx-r)), min(width, int(cx+r+1))):
                if (x-cx)**2 + (y-cy)**2 <= r*r:
                    set_pixel(x, y, color)

    def polygon(points: list[tuple[int, int]], color: tuple[int, int, int, int]) -> None:
        pts = [(x * scale, y * scale) for x, y in points]
        for y in range(height):
            scan = y + 0.5
            crossings = []
            for i, (x1, y1) in enumerate(pts):
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= scan < y2) or (y2 <= scan < y1):
                    crossings.append(x1 + (scan-y1) * (x2-x1) / (y2-y1))
            crossings.sort()
            for left, right in zip(crossings[::2], crossings[1::2]):
                for x in range(max(0, int(left)), min(width, int(right)+1)):
                    set_pixel(x, y, color)

    # Base canvas and rounded panel.
    rect(0, 0, 512, 512, (11, 16, 32, 255))
    for y in range(int(92*scale), int(420*scale)):
        for x in range(int(92*scale), int(420*scale)):
            xx, yy = x/scale, y/scale
            radius = 84
            qx = max(92+radius-xx, 0, xx-(420-radius))
            qy = max(92+radius-yy, 0, yy-(420-radius))
            if qx*qx + qy*qy <= radius*radius or (176 <= xx <= 336) or (176 <= yy <= 336):
                set_pixel(x, y, (23, 35, 58, 255))
    # Timeline rails.
    rect(132, 154, 148, 358, (53, 199, 220, 255))
    rect(364, 154, 380, 358, (53, 199, 220, 255))
    rect(132, 154, 188, 170, (53, 199, 220, 255))
    rect(324, 342, 380, 358, (53, 199, 220, 255))
    # Play symbol and soft center disc.
    circle(256, 256, 92, (34, 48, 78, 255))
    polygon([(228, 190), (228, 322), (334, 256)], (169, 149, 255, 255))
    raw = b"".join(b"\x00" + pixels[y*width*4:(y+1)*width*4] for y in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    for size in (192, 512):
        (ROOT / f"uceng-icon-{size}.png").write_bytes(png(size))
    print("Generated UCENG TECH STUDIO PWA icons (192px, 512px).")


if __name__ == "__main__":
    main()
