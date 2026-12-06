"""Generate redistributable Cyrillic bitmap fonts from the bundled OFL fonts."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont

root = Path(__file__).resolve().parents[1]
font_dir = root / 'fonts'
characters = ''.join(chr(i) for i in range(32, 127)) + ''.join(chr(i) for i in range(0x410, 0x450)) + 'Ёё°↑↓−—…'
lines = ['// Generated from bundled Noto fonts; see fonts/OFL.txt.', '#pragma once', '#include <stdint.h>', '#include <pgmspace.h>',
         'struct UiGlyph { uint16_t code,offset; uint8_t width,advance; };',
         'struct UiFont { const UiGlyph* glyphs; const uint8_t* bits; uint16_t count; uint8_t height; };']
for size in (10, 12, 13, 15, 17, 22, 30):
    primary = font_dir / ('NotoSans-SemiBold.ttf' if size in (17, 22, 30) else 'NotoSans-Regular.ttf')
    faces = [primary, font_dir / 'NotoSansSymbols-Regular.ttf', font_dir / 'NotoSansMath-Regular.ttf']
    candidates = [(TTFont(face).getBestCmap(), ImageFont.truetype(str(face), size)) for face in faces]
    fonts = {}
    for char in characters:
        fonts[char] = next((font for cmap, font in candidates if ord(char) in cmap), None)
        assert fonts[char] is not None, f'Missing glyph: {char}'
    top = min(fonts[c].getbbox(c, anchor='ls')[1] for c in characters)
    height = max(fonts[c].getbbox(c, anchor='ls')[3] for c in characters) - top
    bits, glyphs = [], []
    for char in characters:
        font = fonts[char]
        width = max(1, int(font.getlength(char) + 1))
        image = Image.new('1', (width, height))
        ImageDraw.Draw(image).text((0, -top), char, font=font, fill=1, anchor='ls')
        offset = len(bits)
        for y in range(height):
            for byte in range((width + 7) // 8):
                bits.append(sum(128 >> bit for bit in range(8)
                                if byte * 8 + bit < width and image.getpixel((byte * 8 + bit, y))))
        glyphs.append((ord(char), offset, width, round(font.getlength(char))))
    assert len(bits) < 65536
    lines.append(f'static const uint8_t bits{size}[] PROGMEM={{' + ','.join(map(str, bits)) + '};')
    lines.append(f'static const UiGlyph glyphs{size}[] PROGMEM={{' + ','.join('{' + ','.join(map(str, g)) + '}' for g in glyphs) + '};')
    lines.append(f'static const UiFont font{size}={{glyphs{size},bits{size},{len(glyphs)},{height}}};')
(root / 'firmware/include/ui_fonts.h').write_text('\n'.join(lines) + '\n', encoding='utf-8')
print('Generated OFL Cyrillic fonts')
