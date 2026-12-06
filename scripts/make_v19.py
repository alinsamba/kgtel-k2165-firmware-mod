import os, struct, subprocess, hashlib

base = os.path.expanduser("~/k2165")
flash_stock = open(os.path.join(base, "flash_4mb.bin"), "rb").read()
user_stock = open(os.path.join(base, "unpack/user.bin"), "rb").read()
rsrc_stock = open(os.path.join(base, "unpack/rsrc.bin"), "rb").read()

# 1. Use clean user_debloated.bin (no code hooks!)
user = open(os.path.join(base, "user_debloated.bin"), "rb").read()
assert user[0x01a208:0x01a20c] == bytes.fromhex("1b911990")

# 2. Start from rsrc_v18.bin, restore Wallpaper 1 to rsrc_v17 (dune_wp.jpg), and put charging_preview.gif in Logo 1 (0x014cdc)!
rsrc_v17 = open(os.path.join(base, "rsrc_v17.bin"), "rb").read()
rsrc = bytearray(open(os.path.join(base, "rsrc_v18.bin"), "rb").read())

# Restore Wallpaper 1 (0x15fc9c size + 0x162684..0x164fa0) from rsrc_v17
rsrc[0x15fc9c:0x15fca0] = rsrc_v17[0x15fc9c:0x15fca0]
rsrc[0x162684:0x164fa0] = rsrc_v17[0x162684:0x164fa0]

# Put charging_preview.gif in Logo 1 (0x014cdc, max 3783 bytes, size+12 @ 0x0dac)
chg_gif = open(os.path.join(base, "charging_preview.gif"), "rb").read()
logo1_off = 0x014cdc
logo1_max = 0x015ba3 - logo1_off  # 3783 bytes
assert len(chg_gif) <= logo1_max, f"Charging GIF too big for Logo 1: {len(chg_gif)} > {logo1_max}"
assert rsrc[0x014cd0:0x014cd4] == b"SGIF"
rsrc[logo1_off : logo1_off + len(chg_gif)] = chg_gif
if len(chg_gif) < logo1_max:
    rsrc[logo1_off + len(chg_gif) : logo1_off + logo1_max] = b"\x00" * (logo1_max - len(chg_gif))
struct.pack_into("<I", rsrc, 0x0dac, len(chg_gif) + 12)
print(f"Injected charging GIF ({len(chg_gif)} B) at Logo 1 (0x{logo1_off:x}), size+12={len(chg_gif)+12}")

open(os.path.join(base, "rsrc_v19.bin"), "wb").write(rsrc)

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
            pin, pout = f"/tmp/v19_{part_name}_p{p}.bin", f"/tmp/v19_{part_name}_p{p}.lzma"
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

flash_v19 = bytearray(flash_stock)
flash_v19[0x859ec : 0x859ec + 0x27cb14] = user_blob
flash_v19[0x302500 : 0x302500 + 0x90674] = rsso_blob
open(os.path.join(base, "flash_v19.bin"), "wb").write(flash_v19)

fw_patch = bytes(flash_v19[0x85000 : 0x393000])
open(os.path.join(base, "fw_v19_patch.bin"), "wb").write(fw_patch)
print("fw_v19_patch.bin len:", len(fw_patch), "sha256:", hashlib.sha256(fw_patch).hexdigest())
