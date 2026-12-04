import os, struct, subprocess, hashlib, io
from PIL import Image, ImageOps

base = os.path.expanduser("~/k2165")
flash_stock = open(os.path.join(base, "flash_4mb.bin"), "rb").read()
rsrc_stock = open(os.path.join(base, "unpack/rsrc.bin"), "rb").read()
rsrc = bytearray(open(os.path.join(base, "rsrc_mono_v6.bin"), "rb").read())

# Sanity check: rsrc_mono_v6.bin must have zero ABMR changes relative to rsrc_stock
assert rsrc[0x004e0c:0x004e0c+16] == rsrc_stock[0x004e0c:0x004e0c+16], "Unexpected ABMR change at 0x004e0c"
assert rsrc[0x008c9c:0x008c9c+64] == rsrc_stock[0x008c9c:0x008c9c+64], "Unexpected ABMR change at 0x008c9c"

# Install ONLY crisp 32-color Desert Dune GIF into both Home Screen Wallpaper slots (0x15fcb4 & 0x162690)
wp_src = Image.open(os.path.join(base, "dune_wp.jpg")).convert("L")
wp_fit = ImageOps.fit(wp_src, (128, 160), method=Image.LANCZOS).convert("RGB")
wp_gif = None
for n_colors in (32, 24, 16, 12):
    q = wp_fit.quantize(colors=n_colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    buf = io.BytesIO()
    q.save(buf, format="GIF", optimize=True)
    data = buf.getvalue()
    if len(data) <= 10500:
        wp_gif = data
        break
assert wp_gif is not None
rsrc[0x15fcb4 : 0x15fcb4 + 10704] = wp_gif + b"\x00" * (10704 - len(wp_gif))
struct.pack_into("<I", rsrc, 0x15fc90, len(wp_gif) + 12)
rsrc[0x162690 : 0x162690 + 10512] = wp_gif + b"\x00" * (10512 - len(wp_gif))
struct.pack_into("<I", rsrc, 0x15fc9c, len(wp_gif) + 12)
print(f"Installed crisp Dune GIF ({len(wp_gif)} bytes)")

open(os.path.join(base, "rsrc_v16.bin"), "wb").write(rsrc)

# Rebuild rSso CAPN (0x302500) directly from flash_4mb.bin
rSso_off, orig_colb_size, orig_data_size, num_pages = 0x302500, 0x90674, 0x900cc, 362
orig_offs = list(struct.unpack_from(f"<{num_pages}I", flash_stock, rSso_off + orig_data_size))
changed = [p for p in range(num_pages) if rsrc_stock[p*4096:(p+1)*4096] != rsrc[p*4096:(p+1)*4096]]
capn_data = bytearray(flash_stock[rSso_off : rSso_off + 0x10])
new_offs = []
expected_hdr = bytes.fromhex("5a000000010010000000000000")
for p in range(num_pages):
    assert len(capn_data) % 4 == 0
    new_offs.append(len(capn_data))
    if p in changed:
        pin, pout = f"/tmp/r16_p{p}.bin", f"/tmp/r16_p{p}.lzma"
        open(pin, "wb").write(rsrc[p*4096:(p+1)*4096])
        subprocess.check_call([os.path.join(base, "sprd_lzma_enc"), pin, pout])
        chunk = open(pout, "rb").read()
        assert chunk[:13] == expected_hdr
    else:
        start = orig_offs[p]
        end = orig_offs[p+1] if p + 1 < num_pages else orig_data_size
        chunk = flash_stock[rSso_off + start : rSso_off + end]
    assert len(chunk) <= 4200, f"rSso page {p} chunk too large: {len(chunk)}"
    capn_data.extend(chunk)
    while len(capn_data) % 4 != 0:
        capn_data.append(0)
print(f"rSso CAPN len=0x{len(capn_data):x} (orig=0x{orig_data_size:x}, diff={orig_data_size - len(capn_data)}, changed_pages={len(changed)})")
assert len(capn_data) <= orig_data_size
if len(capn_data) < orig_data_size:
    capn_data.extend(b"\x00" * (orig_data_size - len(capn_data)))
struct.pack_into("<I", capn_data, 8, orig_data_size)
new_colb_blob = bytes(capn_data) + struct.pack(f"<{num_pages}I", *new_offs)
assert len(new_colb_blob) == orig_colb_size

flash_v16 = bytearray(flash_stock)
flash_v16[rSso_off : rSso_off + orig_colb_size] = new_colb_blob
assert flash_v16[:0x302500] == flash_stock[:0x302500]
assert flash_v16[0x392b74:] == flash_stock[0x392b74:]

open(os.path.join(base, "flash_v16.bin"), "wb").write(flash_v16)
rsso_slice = bytes(flash_v16[0x302000:0x393000])
open(os.path.join(base, "rsso_v16.bin"), "wb").write(rsso_slice)
print("rsso_v16.bin len:", len(rsso_slice), "sha256:", hashlib.sha256(rsso_slice).hexdigest())
