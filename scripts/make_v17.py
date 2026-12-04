import os, struct, subprocess, hashlib

base = os.path.expanduser("~/k2165")
flash_stock = open(os.path.join(base, "flash_4mb.bin"), "rb").read()
flash_v15 = bytearray(open(os.path.join(base, "flash_v15.bin"), "rb").read())
rsrc_stock = open(os.path.join(base, "unpack/rsrc.bin"), "rb").read()
rsrc = bytearray(open(os.path.join(base, "rsrc_v16.bin"), "rb").read())

header_prefix = bytes(rsrc_stock[0x01ac34 : 0x01ac34 + 0x24])
assert header_prefix[:4] == b"ABMR" and header_prefix[-1] == 0xff

inactive_dot = [
    [7, 4, 4, 7],
    [4, 2, 2, 4],
    [4, 2, 2, 3],
    [6, 3, 5, 6],
]

def make_3dot_grid(active_idx):
    grid = [[0] * 48 for _ in range(5)]
    xs = [7, 22, 37]
    for di, x0 in enumerate(xs):
        if di == active_idx:
            for y in range(5):
                for dx in range(5):
                    grid[y][x0 + dx] = 1
        else:
            for y_off in range(4):
                for dx in range(4):
                    grid[1 + y_off][x0 + dx] = inactive_dot[y_off][dx]
    return grid

def encode_abmr_48x5(grid, prefix, slot_size):
    rle = bytearray()
    indices = []
    for row in grid:
        i = 0
        n = len(row)
        while i < n:
            # Find run of identical values starting at i
            j = i + 1
            while j < n and row[j] == row[i]:
                j += 1
            if j - i >= 3:
                rle.extend([0, j - i])
                indices.append(row[i])
                i = j
            else:
                # Collect literals until a run of >=2 starts or end of row
                lit_start = i
                while i < n:
                    if i + 1 < n and i + 2 < n and row[i] == row[i + 1] == row[i + 2]:
                        break
                    i += 1
                lit_len = i - lit_start
                # Check if followed immediately by a run of >=2
                if i < n:
                    j = i + 1
                    while j < n and row[j] == row[i]:
                        j += 1
                    rep_len = j - i
                    rle.extend([lit_len, rep_len])
                    indices.extend(row[lit_start:i])
                    indices.append(row[i])
                    i = j
                else:
                    rle.extend([lit_len, 0])
                    indices.extend(row[lit_start:i])
        rle.extend([0, 0])

    val = 0
    for k, idx in enumerate(indices):
        val |= (idx & 7) << (3 * k)
    bit_bytes_len = (len(indices) * 3 + 7) // 8
    bit_bytes = val.to_bytes(bit_bytes_len, "little")

    blob = bytearray(prefix)
    blob.extend(struct.pack("<I", len(rle)))
    blob.extend(rle)
    blob.extend(bit_bytes)
    assert len(blob) <= slot_size, f"Encoded size {len(blob)} exceeds slot_size {slot_size}"
    blob.extend(b"\xad" * (slot_size - len(blob)))
    return bytes(blob)

def decode_abmr_48x5(blob):
    w, h, nc, fl = struct.unpack_from(">HHHH", blob, 4)
    total_pal = nc + max(0, fl - 1)
    rle_len_off = 16 + total_pal * 2 + fl + 1
    rle_len = struct.unpack_from("<I", blob, rle_len_off)[0]
    rle = blob[rle_len_off + 4 : rle_len_off + 4 + rle_len]
    bits = blob[rle_len_off + 4 + rle_len :]
    val = int.from_bytes(bits, "little")
    bi = 0
    grid = []
    p = 0
    for y in range(h):
        row = []
        while p < len(rle):
            lit, rep = rle[p], rle[p + 1]
            p += 2
            if lit == 0 and rep == 0:
                break
            for _ in range(lit):
                row.append((val >> (3 * bi)) & 7)
                bi += 1
            if rep > 0:
                v = (val >> (3 * bi)) & 7
                bi += 1
                row.extend([v] * rep)
        assert len(row) == w, f"Row {y} len {len(row)} != {w}"
        grid.append(row)
    return grid

chars = ".#234567"
slots = [(0, 0x01ac34, 0x78), (1, 0x01acac, 0x7c), (2, 0x01ad28, 0x7c)]
for active_idx, off, slot_size in slots:
    target = make_3dot_grid(active_idx)
    encoded = encode_abmr_48x5(target, header_prefix, slot_size)
    decoded = decode_abmr_48x5(encoded)
    assert decoded == target, f"Round-trip mismatch for active_idx={active_idx}"
    rsrc[off : off + slot_size] = encoded
    print(f"=== Page {active_idx+1} @ 0x{off:06x} (slot=0x{slot_size:x}) ===")
    for row in decoded:
        print("  " + "".join(chars[c] for c in row))

open(os.path.join(base, "rsrc_v17.bin"), "wb").write(rsrc)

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
        pin, pout = f"/tmp/r17_p{p}.bin", f"/tmp/r17_p{p}.lzma"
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

flash_v17 = bytearray(flash_v15)
flash_v17[rSso_off : rSso_off + orig_colb_size] = new_colb_blob
open(os.path.join(base, "flash_v17.bin"), "wb").write(flash_v17)
rsso_slice = bytes(flash_v17[0x302000:0x393000])
open(os.path.join(base, "rsso_v17.bin"), "wb").write(rsso_slice)
print("rsso_v17.bin len:", len(rsso_slice), "sha256:", hashlib.sha256(rsso_slice).hexdigest())
