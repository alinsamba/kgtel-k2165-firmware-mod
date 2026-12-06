import os, struct, subprocess, hashlib
from PIL import Image

base = os.path.expanduser("~/k2165")
flash_stock = open(os.path.join(base, "flash_4mb.bin"), "rb").read()
user_stock = open(os.path.join(base, "unpack/user.bin"), "rb").read()
rsrc_stock = open(os.path.join(base, "unpack/rsrc.bin"), "rb").read()

# 1. Patch user_debloated.bin -> user_debloated_v18.bin
user = bytearray(open(os.path.join(base, "user_debloated.bin"), "rb").read())
assert user[0x01a208:0x01a20c] == bytes.fromhex("1b911990"), f"Unexpected bytes at 0x1a208: {user[0x01a208:0x01a20c].hex()}"
cave = 0x1908b0
assert user[cave:cave+16] == b"\x00" * 16

# Thumb BL from 0x01a208 to 0x1908b0
off_bl = cave - (0x01a208 + 4)
imm22 = off_bl >> 1
hw1 = 0xf000 | ((imm22 >> 11) & 0x7ff)
hw2 = 0xf800 | (imm22 & 0x7ff)
# Verify decode
dec_imm = ((hw1 & 0x7ff) << 12) | ((hw2 & 0x7ff) << 1)
if dec_imm & 0x400000: dec_imm -= 0x800000
assert (0x01a208 + 4 + dec_imm) == cave
user[0x01a208:0x01a20c] = struct.pack("<HH", hw1, hw2)

# Stub at 0x1908b0:
#   STR R1, [SP, #0x6c]  (911b)
#   LDR R0, [PC, #4]     (4801) -> loads from 0x1908b8
#   STR R0, [SP, #0x64]  (9019)
#   BX  LR               (4770)
#   .word 0x40240002     (Wallpaper 1)
stub = struct.pack("<HHHHI", 0x911b, 0x4801, 0x9019, 0x4770, 0x40240002)
assert len(stub) == 12
user[cave:cave+12] = stub
open(os.path.join(base, "user_debloated_v18.bin"), "wb").write(user)
print(f"Patched user_debloated_v18.bin: BL @ 0x1a208 -> 0x{cave:x} ({hw1:04x} {hw2:04x})")

# 2. Patch rsrc_v17.bin -> rsrc_v18.bin
rsrc = bytearray(open(os.path.join(base, "rsrc_v17.bin"), "rb").read())

# 2a. Custom Charging GIF in Wallpaper 1 (0x162690, max 10512 bytes)
chg_gif = open(os.path.join(base, "charging_preview.gif"), "rb").read()
wp1_off = 0x162690
wp1_max = 0x164fa0 - wp1_off  # 10512 bytes (up to mod 37 at 0x164fa0)
assert len(chg_gif) <= wp1_max, f"Charging GIF too big: {len(chg_gif)} > {wp1_max}"
assert rsrc[0x162684:0x162688] == b"SGIF"
rsrc[wp1_off : wp1_off + len(chg_gif)] = chg_gif
if len(chg_gif) < wp1_max:
    rsrc[wp1_off + len(chg_gif) : wp1_off + wp1_max] = b"\x00" * (wp1_max - len(chg_gif))
struct.pack_into("<I", rsrc, 0x15fc9c, len(chg_gif) + 12)
print(f"Injected charging GIF ({len(chg_gif)} B) at 0x{wp1_off:x}, size+12={len(chg_gif)+12}")

# 2b. Custom Charge Complete ABMR at 0x015ba4 (128x160, slot_size = 0x016518 - 0x015ba4 = 0x974 = 2420 B)
slot_off = 0x015ba4
slot_size = 0x016518 - 0x015ba4  # 2420 bytes
im = Image.open(os.path.join(base, "charge_complete.png")).convert("RGB")
assert im.size == (128, 160)
# Map pixels to 3-bit (8 colors max, we only need 3: 0=black, 1=white, 2=silver, 3=dark)
def rgb_to_idx(r, g, b):
    lum = (r * 299 + g * 587 + b * 114) // 1000
    if lum > 225: return 1   # white (0xffff)
    if lum > 150: return 2   # silver (0xc618)
    if lum > 40:  return 3   # dark gray (0x4208)
    return 0                 # black (0x0000)

grid = [[rgb_to_idx(*im.getpixel((x, y))) for x in range(128)] for y in range(160)]

def encode_abmr_128x160(grid, slot_size):
    rle = bytearray()
    indices = []
    for row in grid:
        i = 0
        n = len(row)
        while i < n:
            j = i + 1
            while j < n and row[j] == row[i]:
                j += 1
            if j - i >= 3:
                rle.extend([0, j - i])
                indices.append(row[i])
                i = j
            else:
                lit_start = i
                while i < n:
                    if i + 2 < n and row[i] == row[i + 1] == row[i + 2]:
                        break
                    i += 1
                lit_len = i - lit_start
                if i < n:
                    j = i + 1
                    while j < n and row[j] == row[i]:
                        j += 1
                    rle.extend([lit_len, j - i])
                    indices.extend(row[lit_start:i])
                    indices.append(row[i])
                    i = j
                else:
                    rle.extend([lit_len, 0])
                    indices.extend(row[lit_start:i])
        rle.extend([0, 0])

    # 3-bit packing (nc=8, fl=1 -> bpp=3)
    val = 0
    for k, idx in enumerate(indices):
        val |= (idx & 7) << (3 * k)
    bit_bytes = val.to_bytes((len(indices) * 3 + 7) // 8, "little")

    pal = [0x0000, 0xffff, 0xc618, 0x4208, 0x0000, 0x0000, 0x0000, 0x0000]
    blob = bytearray()
    blob.extend(b"ABMR")
    blob.extend(struct.pack(">HHHH", 128, 160, 8, 1))
    blob.extend(b"\x00\x00\x00\x00")
    blob.extend(struct.pack(">8H", *pal))
    blob.append(0xfc)  # alpha byte (matching stock 0x015ba4)
    blob.append(0xff)
    blob.extend(struct.pack("<I", len(rle)))
    blob.extend(rle)
    blob.extend(bit_bytes)
    print(f"Charge Complete ABMR encoded size: {len(blob)} / {slot_size} bytes (rle={len(rle)}, bits={len(bit_bytes)})")
    assert len(blob) <= slot_size
    blob.extend(b"\xad" * (slot_size - len(blob)))
    return bytes(blob)

abmr_blob = encode_abmr_128x160(grid, slot_size)
# Round-trip verify
rle_off = 16 + 8*2 + 1 + 1
rle_len = struct.unpack_from("<I", abmr_blob, rle_off)[0]
rle = abmr_blob[rle_off+4 : rle_off+4+rle_len]
bits = abmr_blob[rle_off+4+rle_len:]
val = int.from_bytes(bits, "little")
bi = 0; p = 0; dec = []
for y in range(160):
    row = []
    while p < len(rle):
        lit, rep = rle[p], rle[p+1]; p += 2
        if lit == 0 and rep == 0: break
        for _ in range(lit):
            row.append((val >> (3*bi)) & 7); bi += 1
        if rep > 0:
            v = (val >> (3*bi)) & 7; bi += 1
            row.extend([v]*rep)
    assert len(row) == 128
    dec.append(row)
assert dec == grid, "ABMR round-trip mismatch!"
print("Charge Complete ABMR round-trip pixel-verified!")

rsrc[slot_off : slot_off + slot_size] = abmr_blob
open(os.path.join(base, "rsrc_v18.bin"), "wb").write(rsrc)

# 3. Rebuild BOTH user and rSso CAPNs directly from stock flash_4mb.bin
expected_hdr = bytes.fromhex("5a000000010010000000000000")
def repack_capn(part_name, part_off, orig_colb_size, orig_data_size, num_pages, stock_bin, new_bin):
    orig_offs = list(struct.unpack_from(f"<{num_pages}I", flash_stock, part_off + orig_data_size))
    changed = [p for p in range(num_pages) if stock_bin[p*4096:(p+1)*4096] != new_bin[p*4096:(p+1)*4096]]
    capn_data = bytearray(flash_stock[part_off : part_off + 0x10])
    new_offs = []
    for p in range(num_pages):
        assert len(capn_data) % 4 == 0
        new_offs.append(len(capn_data))
        if p in changed:
            pin, pout = f"/tmp/v18_{part_name}_p{p}.bin", f"/tmp/v18_{part_name}_p{p}.lzma"
            open(pin, "wb").write(new_bin[p*4096:(p+1)*4096])
            subprocess.check_call([os.path.join(base, "sprd_lzma_enc"), pin, pout])
            chunk = open(pout, "rb").read()
            assert chunk[:13] == expected_hdr
        else:
            start = orig_offs[p]
            end = orig_offs[p+1] if p + 1 < num_pages else orig_data_size
            chunk = flash_stock[part_off + start : part_off + end]
        assert len(chunk) <= 4200, f"{part_name} page {p} chunk too large: {len(chunk)}"
        capn_data.extend(chunk)
        while len(capn_data) % 4 != 0:
            capn_data.append(0)
    print(f"{part_name}: len=0x{len(capn_data):x} (orig=0x{orig_data_size:x}, diff={orig_data_size - len(capn_data)}, changed={len(changed)})")
    assert len(capn_data) <= orig_data_size
    if len(capn_data) < orig_data_size:
        capn_data.extend(b"\x00" * (orig_data_size - len(capn_data)))
    struct.pack_into("<I", capn_data, 8, orig_data_size)
    blob = bytes(capn_data) + struct.pack(f"<{num_pages}I", *new_offs)
    assert len(blob) == orig_colb_size
    return blob

user_blob = repack_capn("user", 0x859ec, 0x27cb14, 0x27bbe0, 973, user_stock, user)
rsso_blob = repack_capn("rSso", 0x302500, 0x90674, 0x900cc, 362, rsrc_stock, rsrc)

flash_v18 = bytearray(flash_stock)
flash_v18[0x859ec : 0x859ec + 0x27cb14] = user_blob
flash_v18[0x302500 : 0x302500 + 0x90674] = rsso_blob
open(os.path.join(base, "flash_v18.bin"), "wb").write(flash_v18)

fw_patch = bytes(flash_v18[0x85000 : 0x393000])
open(os.path.join(base, "fw_v18_patch.bin"), "wb").write(fw_patch)
print("fw_v18_patch.bin len:", len(fw_patch), "sha256:", hashlib.sha256(fw_patch).hexdigest())
