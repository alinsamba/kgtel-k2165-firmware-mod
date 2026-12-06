import os, struct, subprocess, hashlib

base = os.environ.get("K2165_DIR", ".")
flash_stock = open(os.path.join(base, "flash_4mb.bin"), "rb").read()
user_stock  = open(os.path.join(base, "unpack/user.bin"), "rb").read()
rsrc_stock  = open(os.path.join(base, "unpack/rsrc.bin"), "rb").read()

# Start from clean user_debloated.bin and rsrc_v19.bin
user = bytearray(open(os.path.join(base, "user_debloated.bin"), "rb").read())
rsrc = bytearray(open(os.path.join(base, "rsrc_v19.bin"), "rb").read())

# Helper to encode Thumb-1 instructions
def enc_b(pc, target):
    off = (target - (pc + 4)) // 2
    assert -1024 <= off <= 1023, f"B out of range: {off}"
    return 0xe000 | (off & 0x7ff)

def enc_bcc(pc, target, cond):
    off = (target - (pc + 4)) // 2
    assert -128 <= off <= 127, f"Bcc out of range: {off}"
    return 0xd000 | (cond << 8) | (off & 0xff)

def enc_bl(pc, target):
    off = target - (pc + 4)
    assert -(1 << 22) <= off < (1 << 22) and (off % 2 == 0)
    hi = (off >> 12) & 0x7ff
    lo = (off >> 1) & 0x7ff
    return (0xf000 | hi, 0xf800 | lo)

# ============================================================
# 1. Patch OutputIdleTime (0x0a6c5a..0x0a6e22) for C1 layout:
#    H1: (20, 26), H2: (39, 26)
#    Divider (0x40000053, 1x11 ABMR): x=64, y=26,37,48,59,70 (26..80)
#    M1: (20, 55), M2: (39, 55)
#    AM/PM (12h mode only): (24, 84)
# ============================================================
# Verify original bytes before patching
assert user[0x0a6cb0:0x0a6cb4] == bytes.fromhex("002d04d1")
assert user[0x0a6d50:0x0a6d52] == bytes.fromhex("1926")  # MOVS R6, #25
assert user[0x0a6db0:0x0a6db8] == bytes.fromhex("059810ab9880de80")
assert user[0x0a6e06:0x0a6e0a] == bytes.fromhex("9880de80")

# 1a. Replace 0x0a6cb0..0x0a6d0e: set hardcoded C1 coordinates + mini-loops in dead space
patch_coords = [
    0x2614,  # 0x0a6cb0: MOVS R6, #20         (H1_x = 20)
    0x2727,  # 0x0a6cb2: MOVS R7, #39         (H2_x = 39)
    0x2040,  # 0x0a6cb4: MOVS R0, #64         (divider_x = 64)
    0x9006,  # 0x0a6cb6: STR  R0, [SP, #0x18] (colon_x = 64)
    0x9605,  # 0x0a6cb8: STR  R6, [SP, #0x14] (M1_x = 20)
    0x9704,  # 0x0a6cba: STR  R7, [SP, #0x10] (M2_x = 39)
    0x2018,  # 0x0a6cbc: MOVS R0, #24         (ampm_x = 24)
    0x9003,  # 0x0a6cbe: STR  R0, [SP, #0x0c] (ampm_x = 24)
    enc_b(0x0a6cc0, 0x0a6d0e),  # 0x0a6cc0: B 0x0a6d0e
    0x46c0,  # 0x0a6cc2: NOP
    0x46c0,  # 0x0a6cc4: NOP
    0x46c0,  # 0x0a6cc6: NOP
    # 0x0a6cc8: Divider loop + M1/M2 y=55 setup (branched from 0x0a6db0)
    0x360b,  # 0x0a6cc8: ADDS R6, #11         (y = 37, 48, 59, 70, 81)
    0x2e50,  # 0x0a6cca: CMP  R6, #80
    enc_bcc(0x0a6ccc, 0x0a6d92, 0xb),  # 0x0a6ccc: BLT 0x0a6d92 (draw next segment)
    0x9805,  # 0x0a6cce: LDR  R0, [SP, #0x14] (M1_x = 20)
    0xab10,  # 0x0a6cd0: ADD  R3, SP, #0x40
    0x2637,  # 0x0a6cd2: MOVS R6, #55         (M1 & M2 y = 55)
    0x8098,  # 0x0a6cd4: STRH R0, [R3, #0x4]
    0x80de,  # 0x0a6cd6: STRH R6, [R3, #0x6]
    enc_b(0x0a6cd8, 0x0a6db8),  # 0x0a6cd8: B 0x0a6db8
    0x46c0,  # 0x0a6cda: NOP
    # 0x0a6cdc: AM/PM y=84 setup (branched from 0x0a6e06)
    0x2654,  # 0x0a6cdc: MOVS R6, #84         (AM/PM y = 84)
    0x8098,  # 0x0a6cde: STRH R0, [R3, #0x4]
    0x80de,  # 0x0a6ce0: STRH R6, [R3, #0x6]
    enc_b(0x0a6ce2, 0x0a6e0a),  # 0x0a6ce2: B 0x0a6e0a
]
for i, hw in enumerate(patch_coords):
    struct.pack_into("<H", user, 0x0a6cb0 + i * 2, hw)

# 1b. H1/H2/Divider start y = 26 (was 25)
struct.pack_into("<H", user, 0x0a6d50, 0x261a)  # MOVS R6, #26

# 1c. At 0x0a6db0 (after divider draw), jump to 0x0a6cc8
struct.pack_into("<HHHH", user, 0x0a6db0, enc_b(0x0a6db0, 0x0a6cc8), 0x46c0, 0x46c0, 0x46c0)

# 1d. At 0x0a6e06 (AM/PM draw), jump to 0x0a6cdc
struct.pack_into("<HH", user, 0x0a6e06, enc_b(0x0a6e06, 0x0a6cdc), 0x46c0)

# ============================================================
# 2. Patch OutputIdleDate (0x0a75dc..0x0a76e4) for C1 right column:
#    Line 1: Weekday ("Sun") at (71, 36)
#    Line 2: Date ("06-12", wstr_len=5) at (71, 56)
# ============================================================
assert user[0x0a7686:0x0a768a] == bytes.fromhex("2aa80a90")
assert user[0x0a76dc:0x0a76e0] == bytes.fromhex("f0f1ebfb")  # BL 0x297eb6

date_patch = []
pc = 0x0a7686
def emit(hw):
    global pc
    date_patch.append(hw)
    pc += 2
def emit_bl(target):
    global pc
    h1, h2 = enc_bl(pc, target)
    date_patch.extend([h1, h2])
    pc += 4

# Set style.align = 0 (ALIGN_LEFT)
emit(0xab10)  # ADD  R3, SP, #0x40
emit(0x801c)  # STRH R4, [R3, #0x0]  (R4 == 0)

# Line 1: Draw Weekday (SP+0x64) at (x=71, y=36)
emit(0xab40)  # ADD  R3, SP, #0x100
emit(0x2047)  # MOVS R0, #71
emit(0x8098)  # STRH R0, [R3, #0x4]  (point.x = 71)
emit(0x2024)  # MOVS R0, #36
emit(0x80d8)  # STRH R0, [R3, #0x6]  (point.y = 36)
emit(0xaa19)  # ADD  R2, SP, #0x64   (&weekday_str)
emit(0xa941)  # ADD  R1, SP, #0x104  (&point)
emit(0xa817)  # ADD  R0, SP, #0x5c   (&lcd_dev)
emit(0xab0c)  # ADD  R3, SP, #0x30   (&style)
emit(0x9500)  # STR  R5, [SP, #0x0]  (state = 0x1005)
emit_bl(0x297eb6)  # GUISTR_DrawTextToLCDSingleLine

# Line 2: Draw Date (SP+0x6c, wstr_len=5 -> "06-12") at (x=71, y=56)
emit(0xa81b)  # ADD  R0, SP, #0x6c   (date UTF-16 buffer)
emit(0x900a)  # STR  R0, [SP, #0x28] (date_str.wstr_ptr)
emit(0xab0a)  # ADD  R3, SP, #0x28
emit(0x2005)  # MOVS R0, #5          (5 chars: "06-12")
emit(0x8098)  # STRH R0, [R3, #0x4]  (date_str.wstr_len = 5)
emit(0xab40)  # ADD  R3, SP, #0x100
emit(0x2047)  # MOVS R0, #71
emit(0x8098)  # STRH R0, [R3, #0x4]  (point.x = 71)
emit(0x2038)  # MOVS R0, #56
emit(0x80d8)  # STRH R0, [R3, #0x6]  (point.y = 56)
emit(0xaa0a)  # ADD  R2, SP, #0x28   (&date_str)
emit(0xa941)  # ADD  R1, SP, #0x104  (&point)
emit(0xa817)  # ADD  R0, SP, #0x5c   (&lcd_dev)
emit(0xab0c)  # ADD  R3, SP, #0x30   (&style)
emit(0x9500)  # STR  R5, [SP, #0x0]  (state = 0x1005)
emit_bl(0x297eb6)  # GUISTR_DrawTextToLCDSingleLine
emit(enc_b(pc, 0x0a76e0))  # B 0x0a76e0 (epilogue)

assert pc <= 0x0a76e0, f"OutputIdleDate patch overflow: 0x{pc:x}"
for i, hw in enumerate(date_patch):
    struct.pack_into("<H", user, 0x0a7686 + i * 2, hw)
print(f"OutputIdleDate patched: {len(date_patch)*2} / {0x0a76e0 - 0x0a7686} bytes")

# ============================================================
# 3. Patch rsrc_v19.bin -> rsrc_v20.bin:
#    Replace idx 82 (0x40000053, colon at 0x007648, gap=96 B)
#    with a 1x11 crisp silver-white ABMR (nc=8, fl=1, proven format!)
# ============================================================
def encode_abmr_solid(w, h, color565, slot_size):
    # Every row is literal w pixels of index 1 (color565)
    rle = bytearray()
    indices = []
    for _ in range(h):
        rle.extend([w, 0, 0, 0])
        indices.extend([1] * w)
    val = 0
    for k, idx in enumerate(indices):
        val |= (idx & 7) << (3 * k)
    bit_bytes = val.to_bytes((len(indices) * 3 + 7) // 8, "little")
    pal = [0x0000, color565, 0xffff, 0xc618, 0x0000, 0x0000, 0x0000, 0x0000]
    blob = bytearray()
    blob.extend(b"ABMR")
    blob.extend(struct.pack(">HHHH", w, h, 8, 1))
    blob.extend(b"\x00\x00\x00\x00")
    blob.extend(struct.pack(">8H", *pal))
    blob.append(0xfc)
    blob.append(0xff)
    blob.extend(struct.pack("<I", len(rle)))
    blob.extend(rle)
    blob.extend(bit_bytes)
    print(f"Divider ABMR ({w}x{h}) encoded: {len(blob)} / {slot_size} bytes")
    assert len(blob) <= slot_size
    return bytes(blob)

div_blob = encode_abmr_solid(1, 11, 0xCE79, 96)
div_off = 0x007648
assert rsrc[div_off:div_off+4] == b"ABMP"
rsrc[div_off:div_off+96] = div_blob + b"\xad" * (96 - len(div_blob))
# Update idx 82 metadata: wh @ 0x0798 = (11 << 16) | 1, sz @ 0x07a0 = len(div_blob)
assert struct.unpack_from("<III", rsrc, 0x0798) == (0x001a0008, 0x00000316, 0x0000005e)
struct.pack_into("<III", rsrc, 0x0798, (11 << 16) | 1, 0x00000316, len(div_blob))

open(os.path.join(base, "user_debloated_v20.bin"), "wb").write(user)
open(os.path.join(base, "rsrc_v20.bin"), "wb").write(rsrc)

# ============================================================
# 4. Repack BOTH user and rSso CAPNs from stock flash_4mb.bin
# ============================================================
def repack_capn(part_name, part_off, orig_colb_size, orig_data_size, num_pages, stock_bin, new_bin):
    orig_offs = list(struct.unpack_from(f"<{num_pages}I", flash_stock, part_off + orig_data_size))
    capn_data = bytearray(flash_stock[part_off : part_off + orig_offs[0]])
    new_offs = []
    changed = []
    for p in range(num_pages):
        new_offs.append(len(capn_data))
        s_pg = stock_bin[p*4096:(p+1)*4096]
        n_pg = new_bin[p*4096:(p+1)*4096]
        if s_pg == n_pg:
            end = orig_offs[p+1] if p + 1 < num_pages else orig_data_size
            chunk = flash_stock[part_off + orig_offs[p] : part_off + end]
        else:
            changed.append(p)
            pin = f"/tmp/{part_name}_p{p}.bin"
            pout = f"/tmp/{part_name}_p{p}.lz"
            open(pin, "wb").write(n_pg)
            subprocess.check_call([os.path.join(base, "sprd_lzma_enc"), pin, pout])
            chunk = open(pout, "rb").read()
            assert len(chunk) <= 4200, f"Page {p} chunk too big: {len(chunk)}"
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

user_blob = repack_capn("user", 0x859ec, 0x27cb14, 0x27bbe0, 973, user_stock, bytes(user))
rsso_blob = repack_capn("rSso", 0x302500, 0x90674, 0x900cc, 362, rsrc_stock, bytes(rsrc))

flash_v20 = bytearray(flash_stock)
flash_v20[0x859ec : 0x859ec + 0x27cb14] = user_blob
flash_v20[0x302500 : 0x302500 + 0x90674] = rsso_blob

out_flash = os.path.join(base, "flash_v20.bin")
open(out_flash, "wb").write(flash_v20)

patch_slice = bytes(flash_v20[0x85000 : 0x85000 + 0x30e000])
out_patch = os.path.join(base, "fw_v20_patch.bin")
open(out_patch, "wb").write(patch_slice)
print("fw_v20_patch.bin SHA256:", hashlib.sha256(patch_slice).hexdigest())

# ============================================================
# 5. Bit-exact fphelper verification of BOTH user & rSso!
# ============================================================
os.makedirs("/tmp/verify_v20", exist_ok=True)
subprocess.check_call([os.path.join(base, "fphelper/fphelper"), out_flash, "drps_dec", "0x859dc", "0"], cwd="/tmp/verify_v20")
subprocess.check_call([os.path.join(base, "fphelper/fphelper"), out_flash, "drps_dec", "0x859dc", "1"], cwd="/tmp/verify_v20")
dec_user = open("/tmp/verify_v20/user.bin", "rb").read()
dec_rsrc = open("/tmp/verify_v20/rsrc.bin", "rb").read()
assert dec_user == bytes(user), "USER V20 MISMATCH!"
assert dec_rsrc == bytes(rsrc), "RSSO V20 MISMATCH!"
print("USER_V20_BIT_EXACT_OK")
print("RSSO_V20_BIT_EXACT_OK")
