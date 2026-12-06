import os, struct, subprocess, hashlib

base = os.environ.get("K2165_DIR", ".")
flash_stock = open(os.path.join(base, "flash_4mb.bin"), "rb").read()
user_stock  = open(os.path.join(base, "unpack/user.bin"), "rb").read()
rsrc_stock  = open(os.path.join(base, "unpack/rsrc.bin"), "rb").read()

# Start from clean user_debloated.bin and rsrc_v20.bin (already has the 1x11 silver divider!)
user = bytearray(open(os.path.join(base, "user_debloated.bin"), "rb").read())
rsrc = open(os.path.join(base, "rsrc_v20.bin"), "rb").read()

def enc_b(pc, target):
    off = (target - (pc + 4)) // 2
    assert -1024 <= off <= 1023
    return 0xe000 | (off & 0x7ff)

def enc_bcc(pc, target, cond):
    off = (target - (pc + 4)) // 2
    assert -128 <= off <= 127
    return 0xd000 | (cond << 8) | (off & 0xff)

def enc_bl(pc, target):
    off = target - (pc + 4)
    hi = (off >> 12) & 0x7ff
    lo = (off >> 1) & 0x7ff
    return (0xf000 | hi, 0xf800 | lo)

# ============================================================
# 1. Patch OutputIdleTime (0x0a6c5a..0x0a6e22) for C1 layout (shifted up 4px):
#    H1: (20, 22), H2: (39, 22)
#    Divider (0x40000053, 1x11 ABMR): x=64, y=22,33,44,55,66 (22..76)
#    M1: (20, 50), M2: (39, 50)
#    AM/PM (12h mode): hidden for clean minimalist C1 layout
# ============================================================
assert user[0x0a6cb0:0x0a6cb4] == bytes.fromhex("002d04d1")
assert user[0x0a6d50:0x0a6d52] == bytes.fromhex("1926")
assert user[0x0a6db0:0x0a6db8] == bytes.fromhex("059810ab9880de80")
assert user[0x0a6e00:0x0a6e02] == bytes.fromhex("0dd1")  # BNE 0x0a6e1e

patch_coords = [
    0x2614,  # 0x0a6cb0: MOVS R6, #20         (H1_x = 20)
    0x2727,  # 0x0a6cb2: MOVS R7, #39         (H2_x = 39)
    0x2040,  # 0x0a6cb4: MOVS R0, #64         (divider_x = 64)
    0x9006,  # 0x0a6cb6: STR  R0, [SP, #0x18] (colon_x = 64)
    0x9605,  # 0x0a6cb8: STR  R6, [SP, #0x14] (M1_x = 20)
    0x9704,  # 0x0a6cba: STR  R7, [SP, #0x10] (M2_x = 39)
    0x2018,  # 0x0a6cbc: MOVS R0, #24
    0x9003,  # 0x0a6cbe: STR  R0, [SP, #0x0c]
    enc_b(0x0a6cc0, 0x0a6d0e),  # 0x0a6cc0: B 0x0a6d0e
    0x46c0,  # 0x0a6cc2: NOP
    0x46c0,  # 0x0a6cc4: NOP
    0x46c0,  # 0x0a6cc6: NOP
    # 0x0a6cc8: Divider loop (22, 33, 44, 55, 66 -> stops at 77) + M1/M2 y=50
    0x360b,  # 0x0a6cc8: ADDS R6, #11
    0x2e4c,  # 0x0a6cca: CMP  R6, #76
    enc_bcc(0x0a6ccc, 0x0a6d92, 0xb),  # 0x0a6ccc: BLT 0x0a6d92
    0x9805,  # 0x0a6cce: LDR  R0, [SP, #0x14] (M1_x = 20)
    0xab10,  # 0x0a6cd0: ADD  R3, SP, #0x40
    0x2632,  # 0x0a6cd2: MOVS R6, #50         (M1 & M2 y = 50!)
    0x8098,  # 0x0a6cd4: STRH R0, [R3, #0x4]
    0x80de,  # 0x0a6cd6: STRH R6, [R3, #0x6]
    enc_b(0x0a6cd8, 0x0a6db8),  # 0x0a6cd8: B 0x0a6db8
]
for i, hw in enumerate(patch_coords):
    struct.pack_into("<H", user, 0x0a6cb0 + i * 2, hw)

# H1/H2/Divider start y = 22
struct.pack_into("<H", user, 0x0a6d50, 0x2616)  # MOVS R6, #22

# After divider draw, jump to 0x0a6cc8
struct.pack_into("<HHHH", user, 0x0a6db0, enc_b(0x0a6db0, 0x0a6cc8), 0x46c0, 0x46c0, 0x46c0)

# Skip giant 29x26 AM/PM sprite in 12h mode (BNE -> B 0x0a6e1e)
struct.pack_into("<H", user, 0x0a6e00, enc_b(0x0a6e00, 0x0a6e1e))

# ============================================================
# 2. Patch OutputIdleDate (0x0a75dc..0x0a76e4) for C1 right column:
#    Line 1: Weekday ("Sun") at (71, 32)
#    Line 2: Date ("06-12", wstr_len=5) at (71, 52)
# ============================================================
assert user[0x0a7686:0x0a768a] == bytes.fromhex("2aa80a90")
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

emit(0xab10)  # ADD  R3, SP, #0x40
emit(0x801c)  # STRH R4, [R3, #0x0]  (style.align = 0)
# Line 1: Weekday at (71, 32)
emit(0xab40)
emit(0x2047)  # x = 71
emit(0x8098)
emit(0x2020)  # y = 32
emit(0x80d8)
emit(0xaa19)  # &weekday_str
emit(0xa941)  # &point
emit(0xa817)  # &lcd_dev
emit(0xab0c)  # &style
emit(0x9500)  # state
emit_bl(0x297eb6)
# Line 2: Date ("06-12") at (71, 52)
emit(0xa81b)  # SP+0x6c
emit(0x900a)
emit(0xab0a)
emit(0x2005)  # wstr_len = 5
emit(0x8098)
emit(0xab40)
emit(0x2047)  # x = 71
emit(0x8098)
emit(0x2034)  # y = 52
emit(0x80d8)
emit(0xaa0a)  # &date_str
emit(0xa941)  # &point
emit(0xa817)  # &lcd_dev
emit(0xab0c)  # &style
emit(0x9500)  # state
emit_bl(0x297eb6)
emit(enc_b(pc, 0x0a76e0))
assert pc <= 0x0a76e0
for i, hw in enumerate(date_patch):
    struct.pack_into("<H", user, 0x0a7686 + i * 2, hw)

# ============================================================
# 3. Shift SIM 1 & SIM 2 cleanly below clock in OutputIdleNetworkName:
#    0x0a7058: SIM 1 y = 75 -> 82 (6px clear below clock y=22..76)
#    0x0a7088: SIM 2 y = 94 -> 99 (17px below SIM 1, cleanly above FM y=118)
# ============================================================
assert user[0x0a7058:0x0a705a] == bytes.fromhex("4b21")  # MOVS R1, #75
assert user[0x0a7088:0x0a708a] == bytes.fromhex("5e21")  # MOVS R1, #94
struct.pack_into("<H", user, 0x0a7058, 0x2152)  # MOVS R1, #82
struct.pack_into("<H", user, 0x0a7088, 0x2163)  # MOVS R1, #99

open(os.path.join(base, "user_debloated_v21.bin"), "wb").write(user)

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
            assert len(chunk) <= 4200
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
rsso_blob = repack_capn("rSso", 0x302500, 0x90674, 0x900cc, 362, rsrc_stock, rsrc)

flash_v21 = bytearray(flash_stock)
flash_v21[0x859ec : 0x859ec + 0x27cb14] = user_blob
flash_v21[0x302500 : 0x302500 + 0x90674] = rsso_blob

out_flash = os.path.join(base, "flash_v21.bin")
open(out_flash, "wb").write(flash_v21)

patch_slice = bytes(flash_v21[0x85000 : 0x85000 + 0x30e000])
out_patch = os.path.join(base, "fw_v21_patch.bin")
open(out_patch, "wb").write(patch_slice)
print("fw_v21_patch.bin SHA256:", hashlib.sha256(patch_slice).hexdigest())

os.makedirs("/tmp/verify_v21", exist_ok=True)
subprocess.check_call([os.path.join(base, "fphelper/fphelper"), out_flash, "drps_dec", "0x859dc", "0", "/tmp/verify_v21/user.bin"])
subprocess.check_call([os.path.join(base, "fphelper/fphelper"), out_flash, "drps_dec", "0x859dc", "1", "/tmp/verify_v21/rsrc.bin"])
assert open("/tmp/verify_v21/user.bin", "rb").read() == bytes(user), "USER V21 MISMATCH!"
assert open("/tmp/verify_v21/rsrc.bin", "rb").read() == rsrc, "RSSO V21 MISMATCH!"
print("USER_V21_BIT_EXACT_OK")
print("RSSO_V21_BIT_EXACT_OK")
