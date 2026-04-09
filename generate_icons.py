"""Gera ícones PNG para o PWA do JARVIS"""
import struct
import zlib
import os

def create_jarvis_icon(size, filepath):
    """Cria um ícone simples: círculo cyan em fundo escuro"""
    pixels = []
    center = size // 2
    radius = int(size * 0.35)
    glow_radius = int(size * 0.42)

    for y in range(size):
        row = []
        for x in range(size):
            dx = x - center
            dy = y - center
            dist = (dx*dx + dy*dy) ** 0.5

            if dist < radius:
                # Core: bright cyan
                intensity = 1.0 - (dist / radius) * 0.3
                r = int(14 * intensity)
                g = int(165 * intensity)
                b = int(233 * intensity)
                a = 255
            elif dist < glow_radius:
                # Glow
                t = (dist - radius) / (glow_radius - radius)
                intensity = (1.0 - t) ** 2
                r = int(14 * intensity)
                g = int(165 * intensity)
                b = int(233 * intensity)
                a = int(200 * intensity)
            else:
                # Background
                r, g, b, a = 5, 5, 8, 255

            row.extend([r, g, b, a])
        pixels.append(bytes(row))

    # Build PNG
    def make_png(width, height, rows):
        def chunk(ctype, data):
            c = ctype + data
            return struct.pack('>I', len(data)) + c + struct.pack('>I', zlib.crc32(c) & 0xffffffff)

        sig = b'\x89PNG\r\n\x1a\n'
        ihdr = chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
        raw = b''
        for row in rows:
            raw += b'\x00' + row
        idat = chunk(b'IDAT', zlib.compress(raw))
        iend = chunk(b'IEND', b'')
        return sig + ihdr + idat + iend

    png_data = make_png(size, size, pixels)
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, 'wb') as f:
        f.write(png_data)
    print(f"  Criado: {filepath} ({size}x{size})")

create_jarvis_icon(192, "frontend/public/icon-192.png")
create_jarvis_icon(512, "frontend/public/icon-512.png")
print("Ícones gerados!")
