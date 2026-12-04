import os, struct, subprocess, hashlib
from PIL import Image, ImageDraw, ImageFont

base = os.path.expanduser("~/k2165")
prev_dir = os.path.join(base, "previews")
os.makedirs(prev_dir, exist_ok=True)

font_bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
font_mono = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

S = 4
W, H = 128 * S, 160 * S

c = Image.new("RGB", (W, H), (0, 0, 0))
d = ImageDraw.Draw(c)

font_size = 18 * S
while font_size > 8 * S:
    font = ImageFont.truetype(font_bold, font_size)
    eb = d.textbbox((0, 0), "EXCUSES", font=font)
    ew, eh = eb[2] - eb[0], eb[3] - eb[1]
    if ew <= 102 * S:
        break
    font_size -= 1

nb = d.textbbox((0, 0), "NO", font=font)
nw, nh = nb[2] - nb[0], nb[3] - nb[1]

pad_x, pad_y, gap = 6 * S, 5 * S, 5 * S
no_box_w = ((nw + 2 * pad_x + S - 1) // S) * S
no_box_h = ((nh + 2 * pad_y + S - 1) // S) * S
ex_box_w = ((ew + 2 * pad_x + S - 1) // S) * S
ex_box_h = ((eh + 2 * pad_y + S - 1) // S) * S

left_x = ((W - ex_box_w) // 2 // S) * S
top_y = 46 * S
ex_y = top_y + no_box_h + gap

# Monochrome: "NO" in crisp white box with black text
d.rectangle([left_x, top_y, left_x + no_box_w - 1, top_y + no_box_h - 1], fill=(255, 255, 255))
d.text((left_x + (no_box_w - nw) // 2 - nb[0], top_y + (no_box_h - nh) // 2 - nb[1]), "NO", font=font, fill=(0, 0, 0))

# Monochrome: "EXCUSES" in black box with crisp white 1px border & white text (zero red)
d.rectangle([left_x, ex_y, left_x + ex_box_w - 1, ex_y + ex_box_h - 1], fill=(0, 0, 0), outline=(255, 255, 255), width=S)
d.text((left_x + (ex_box_w - ew) // 2 - eb[0], ex_y + (ex_box_h - eh) // 2 - eb[1] - (S // 2)), "EXCUSES", font=font, fill=(255, 255, 255))

sig_font = ImageFont.truetype(font_mono, 11 * S)
sig_text = "a l i"
sb = d.textbbox((0, 0), sig_text, font=sig_font)
sw, sh = sb[2] - sb[0], sb[3] - sb[1]
sx = (W - sw) // 2 - sb[0]
sy = 137 * S - sb[1]
d.text((sx, sy), sig_text, font=sig_font, fill=(175, 175, 175))

hero_base = c.resize((128, 160), Image.LANCZOS)

# 64x3 px monochrome progress bar at x=32..95, y=129..131
bar_x, bar_y, bar_w, bar_h = 32, 129, 64, 3

def draw_progress_frame(fill_px, show_tip=True):
    f = hero_base.copy()
    sd = ImageDraw.Draw(f)
    sd.rectangle([bar_x, bar_y, bar_x + bar_w - 1, bar_y + bar_h - 1], fill=(38, 38, 38))
    if fill_px > 0:
        sd.rectangle([bar_x, bar_y, bar_x + fill_px - 1, bar_y + bar_h - 1], fill=(220, 220, 220))
        if show_tip and fill_px < bar_w and fill_px >= 2:
            sd.rectangle([bar_x + fill_px - 2, bar_y, bar_x + fill_px - 1, bar_y + bar_h - 1], fill=(255, 255, 255))
    return f

# Splash screen: 10% (6px filled), 6-color quantized for compact RLE16
splash_img = draw_progress_frame(6, show_tip=True).convert("L").point(lambda v: 255 if v >= 110 else (40 if v >= 30 else 0)).convert("RGB")

# Boot GIF (Logo 0): 10 frames filling 10 -> 64px, hold 3000ms at 100%
boot_fills = [10, 16, 22, 28, 34, 40, 46, 52, 58, 64]
boot_durs  = [120]*9 + [3000]
boot_rgb   = [draw_progress_frame(px, show_tip=(px < 64)) for px in boot_fills]

pal_img = boot_rgb[0].quantize(colors=32, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
boot_q  = [f.quantize(palette=pal_img, dither=Image.Dither.NONE) for f in boot_rgb]
boot_gif = os.path.join(prev_dir, "no_excuses_boot_v6_mono.gif")
boot_q[0].save(boot_gif, format="GIF", save_all=True, append_images=boot_q[1:], duration=boot_durs, loop=0, disposal=1, optimize=True)
boot_sz = os.path.getsize(boot_gif)
print(f"Boot GIF (Logo 0): {boot_sz} bytes (limit 11642)")
assert boot_sz <= 11642

# Shutdown GIF (Logo 1): 8 frames draining 64 -> 0px, hold 2000ms at 0%
shut_fills = [64, 54, 44, 34, 24, 14, 6, 0]
shut_durs  = [120]*7 + [2000]
shut_rgb   = [draw_progress_frame(px, show_tip=(0 < px < 64)) for px in shut_fills]
shut_q     = [f.quantize(palette=pal_img, dither=Image.Dither.NONE) for f in shut_rgb]
shut_gif   = os.path.join(prev_dir, "no_excuses_shut_v6_mono.gif")
shut_q[0].save(shut_gif, format="GIF", save_all=True, append_images=shut_q[1:], duration=shut_durs, loop=0, disposal=1, optimize=True)
shut_sz = os.path.getsize(shut_gif)
print(f"Shutdown GIF (Logo 1): {shut_sz} bytes (limit 3783)")
assert shut_sz <= 3783

def rgb_to_565(r, g, b):
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)

def decode_rle16(rle_bytes, w=128, h=160):
    rows, pos = [], 0
    for y in range(h):
        row = []
        while pos < len(rle_bytes):
            raw_c, run_c = rle_bytes[pos], rle_bytes[pos + 1]
            pos += 2
            if raw_c == 0 and run_c == 0:
                break
            for _ in range(raw_c):
                px, = struct.unpack_from("<H", rle_bytes, pos); pos += 2; row.append(px)
            if run_c > 0:
                px, = struct.unpack_from("<H", rle_bytes, pos); pos += 2; row.extend([px] * run_c)
        assert len(row) == w
        rows.append(row)
    assert pos == len(rle_bytes)
    return rows

def encode_rle16(img_rgb):
    w, h = img_rgb.size
    px = img_rgb.load()
    out = bytearray()
    for y in range(h - 1, -1, -1):
        row = [rgb_to_565(*px[x, y]) for x in range(w)]
        i = 0
        while i < w:
            j = i + 1
            while j < w and row[j] == row[i] and (j - i) < 255:
                j += 1
            run_len = j - i
            if run_len >= 2:
                out.append(0); out.append(run_len); out.extend(struct.pack("<H", row[i])); i = j
            else:
                raw = []
                while i < w and len(raw) < 255:
                    if i + 2 < w and row[i] == row[i+1] == row[i+2]:
                        break
                    raw.append(row[i]); i += 1
                out.append(len(raw)); out.append(0)
                for p in raw: out.extend(struct.pack("<H", p))
        out.append(0); out.append(0)
    return bytes(out)

rle_splash = encode_rle16(splash_img)
dec_splash = decode_rle16(rle_splash, 128, 160)
s_px = splash_img.load()
for y_bmp in range(160):
    for x in range(128):
        assert dec_splash[y_bmp][x] == rgb_to_565(*s_px[x, 159 - y_bmp])

rsrc_orig = open(os.path.join(base, "unpack/rsrc.bin"), "rb").read()
rsrc = bytearray(rsrc_orig)
boot_bytes = open(boot_gif, "rb").read()
shut_bytes = open(shut_gif, "rb").read()

rsrc[0x011f54:0x014cce] = boot_bytes + b"\x00" * (11642 - len(boot_bytes))
struct.pack_into("<I", rsrc, 0x0da0, len(boot_bytes) + 12)
rsrc[0x014cdc:0x015ba3] = shut_bytes + b"\x00" * (3783 - len(shut_bytes))
struct.pack_into("<I", rsrc, 0x0dac, len(shut_bytes) + 12)

hdr = bytearray(rsrc_orig[0x165060:0x1650a2])
new_bmp_size = 66 + len(rle_splash)
assert new_bmp_size <= 4916, f"Splash BMP too large: {new_bmp_size}"
struct.pack_into("<I", hdr, 2, new_bmp_size)
struct.pack_into("<I", hdr, 34, len(rle_splash))
new_bmp = bytes(hdr) + rle_splash
print(f"Splash BMP: {new_bmp_size} bytes (slot 4916)")
rsrc[0x165060:0x166394] = new_bmp + b"\x00" * (4916 - new_bmp_size)
struct.pack_into("<I", rsrc, 0x16639c, new_bmp_size)

open(os.path.join(base, "rsrc_mono_v6.bin"), "wb").write(rsrc)

# Build on top of flash_debloat_v5.bin so debloated user.bin is preserved!
flash_base = open(os.path.join(base, "flash_debloat_v5.bin"), "rb").read()
rSso_off, orig_colb_size, orig_data_size, num_pages = 0x302500, 0x90674, 0x900cc, 362
orig_offs = list(struct.unpack_from(f"<{num_pages}I", flash_base, rSso_off + orig_data_size))
changed_pages = [p for p in range(num_pages) if rsrc_orig[p*4096:(p+1)*4096] != rsrc[p*4096:(p+1)*4096]]
print("Changed 4KB pages:", changed_pages)

capn_data = bytearray(flash_base[rSso_off : rSso_off + 0x10])
new_offs = []
expected_hdr = bytes.fromhex("5a000000010010000000000000")
for p in range(num_pages):
    assert len(capn_data) % 4 == 0
    new_offs.append(len(capn_data))
    if p in changed_pages:
        pin, pout = f"/tmp/p{p}_v6.bin", f"/tmp/p{p}_v6.lzma"
        open(pin, "wb").write(rsrc[p*4096:(p+1)*4096])
        subprocess.check_call([os.path.join(base, "sprd_lzma_enc"), pin, pout])
        chunk = open(pout, "rb").read()
        assert chunk[:13] == expected_hdr
    else:
        start = orig_offs[p]
        end = orig_offs[p+1] if p + 1 < num_pages else orig_data_size
        chunk = flash_base[rSso_off + start : rSso_off + end]
    capn_data.extend(chunk)
    while len(capn_data) % 4 != 0:
        capn_data.append(0)

print(f"rSso CAPN len=0x{len(capn_data):x} (orig=0x{orig_data_size:x})")
assert len(capn_data) <= orig_data_size
if len(capn_data) < orig_data_size:
    capn_data.extend(b"\x00" * (orig_data_size - len(capn_data)))
struct.pack_into("<I", capn_data, 8, orig_data_size)
new_colb_blob = bytes(capn_data) + struct.pack(f"<{num_pages}I", *new_offs)
assert len(new_colb_blob) == orig_colb_size

flash_v6 = bytearray(flash_base)
flash_v6[rSso_off : rSso_off + orig_colb_size] = new_colb_blob
assert flash_v6[:0x302500] == flash_base[:0x302500]
assert flash_v6[0x392b74:] == flash_base[0x392b74:]

open(os.path.join(base, "flash_mono_v6.bin"), "wb").write(flash_v6)
slice_data = flash_v6[0x302000:0x393000]
open(os.path.join(base, "rsso_mono_v6.bin"), "wb").write(slice_data)
print("rsso_mono_v6.bin sha256:", hashlib.sha256(slice_data).hexdigest())
