import os, struct, subprocess, hashlib

base = os.path.expanduser('~/k2165')
user_orig = open(os.path.join(base, 'unpack/user.bin'), 'rb').read()
user = bytearray(user_orig)
flash_v5 = open(os.path.join(base, 'flash_patched_v5.bin'), 'rb').read()

# 1. Check for ICON_EBOOK (0x4000006c) in any GUIMENU_ITEM_T in user.bin
ebook_hits = [i for i in range(0, len(user_orig) - 4, 4) if struct.unpack_from('<I', user_orig, i)[0] == 0x4000006c]
print('ICON_EBOOK (0x4000006c) hits in user.bin:', [hex(x) for x in ebook_hits[:10]])

# 2. Compact menu_mainmenu_icon[] @ 0x38c274..0x38c6d4 (28 x 40 bytes)
menu_off = 0x38c274
count_orig = 28
stride = 40
remove_icons = {0x4000006e, 0x40000070, 0x4000011e, 0x4000011f, 0x40000120, 0x40000121}

kept = []
removed_ids = []
for idx in range(count_orig):
    ent = user_orig[menu_off + idx * stride : menu_off + (idx + 1) * stride]
    menu_id, icon_id = struct.unpack_from('<I', ent, 0)[0], struct.unpack_from('<I', ent, 28)[0]
    if icon_id in remove_icons:
        removed_ids.append((idx, hex(menu_id), hex(icon_id)))
    else:
        kept.append(ent)

print(f'Removed {len(removed_ids)} entries: {removed_ids}')
new_count = len(kept)
assert new_count == 23, f'Expected 23, got {new_count}'

new_block = b''.join(kept) + b'\x00' * ((count_orig - new_count) * stride)
assert len(new_block) == count_orig * stride
user[menu_off : menu_off + count_orig * stride] = new_block

# Update GUIMENU_GROUP_T count at 0x190ca4 (28 -> 23)
assert struct.unpack_from('<I', user, 0x190ca4)[0] == 28
struct.pack_into('<I', user, 0x190ca4, new_count)

# Also update GUIMENU_GROUP_T count at 0x190cc0 (group_id=3, 28 -> 23)
assert struct.unpack_from('<I', user, 0x190cc0)[0] == 28
struct.pack_into('<I', user, 0x190cc0, new_count)

user_deb_path = os.path.join(base, 'user_debloated.bin')
open(user_deb_path, 'wb').write(user)

# 3. Rebuild user CAPN at 0x859ec (orig_data_size=0x27bbe0, num_pages=973, orig_colb_size=0x27cb14)
user_off = 0x859ec
magic, unk1, orig_data_size, num_pages = struct.unpack_from('<4sIII', flash_v5, user_off)
assert magic == b'CAPN' and num_pages == 973 and orig_data_size == 0x27bbe0
orig_colb_size = orig_data_size + num_pages * 4
assert orig_colb_size == 0x27cb14
orig_offs = list(struct.unpack_from(f'<{num_pages}I', flash_v5, user_off + orig_data_size))

changed_pages = [p for p in range(num_pages) if user_orig[p*4096:(p+1)*4096] != user[p*4096:(p+1)*4096]]
print('Changed 4KB pages in user.bin:', changed_pages)

capn_data = bytearray(flash_v5[user_off : user_off + 0x10])
new_offs = []
expected_hdr = bytes.fromhex('5a000000010010000000000000')

for p in range(num_pages):
    assert len(capn_data) % 4 == 0
    new_offs.append(len(capn_data))
    if p in changed_pages:
        pin, pout = f'/tmp/up{p}.bin', f'/tmp/up{p}.lzma'
        open(pin, 'wb').write(user[p*4096:(p+1)*4096])
        subprocess.check_call([os.path.join(base, 'sprd_lzma_enc'), pin, pout])
        chunk = open(pout, 'rb').read()
        assert chunk[:13] == expected_hdr
    else:
        start = orig_offs[p]
        end = orig_offs[p+1] if p + 1 < num_pages else orig_data_size
        chunk = flash_v5[user_off + start : user_off + end]
    capn_data.extend(chunk)
    while len(capn_data) % 4 != 0:
        capn_data.append(0)

print(f'user CAPN len=0x{len(capn_data):x} (orig=0x{orig_data_size:x}, saved={orig_data_size - len(capn_data)} bytes)')
assert len(capn_data) <= orig_data_size
if len(capn_data) < orig_data_size:
    capn_data.extend(b'\x00' * (orig_data_size - len(capn_data)))

struct.pack_into('<I', capn_data, 8, orig_data_size)
new_colb_blob = bytes(capn_data) + struct.pack(f'<{num_pages}I', *new_offs)
assert len(new_colb_blob) == orig_colb_size

flash_deb = bytearray(flash_v5)
flash_deb[user_off : user_off + orig_colb_size] = new_colb_blob

assert flash_deb[:0x859ec] == flash_v5[:0x859ec]
assert flash_deb[0x302500:] == flash_v5[0x302500:]

open(os.path.join(base, 'flash_debloat_v5.bin'), 'wb').write(flash_deb)
slice_data = flash_deb[0x85000:0x303000]
assert len(slice_data) == 0x27e000
open(os.path.join(base, 'user_debloat_patch.bin'), 'wb').write(slice_data)
print('user_debloat_patch.bin sha256:', hashlib.sha256(slice_data).hexdigest())
