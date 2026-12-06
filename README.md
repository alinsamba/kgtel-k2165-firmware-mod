# KGTEL K2165 (SC6531E) Firmware Mod Toolkit

Custom firmware teardown, animated boot/shutdown progress-bar logo, Main Menu debloating, and non-destructive NV password recovery notes for the **KGTEL K2165** keypad feature phone (Spreadtrum/Unisoc **SC6531E**, 4 MB SPI NOR).

> **Note:** `binaries/stock_fw_no_nv.bin` intentionally strips `0x3a0000`–`0x3fffff` (NV/IMEI/RF calibration and user data) so no device-specific identifiers or personal data are included.

## Preview

| Animated Boot / Shutdown | Frame Strip | Charging Animation | Charge Complete |
| :---: | :---: | :---: | :---: |
| ![NO EXCUSES Boot Animation](assets/no_excuses_anim_preview.gif) | ![NO EXCUSES Frame Strip](assets/no_excuses_frames.png) | ![Minimalist B&W Charging Animation](assets/charging_preview.gif) | ![Minimalist B&W Charge Complete](assets/charge_complete.png) |

---

## Prebuilt Binaries (`binaries/`)

| File | Flash Offset | Size | SHA-256 | Description |
| :--- | :--- | :--- | :--- | :--- |
| `binaries/stock_fw_no_nv.bin` | `0x000000`–`0x39ffff` | `3,801,088` (`0x3a0000`) | `501efacdecc4e0cfd33815e5140da9d72845e9dfdca37ba52fe5ce68bf1a15aa` | Original stock firmware (`W218_K2165_KGTEL_EnFrArRuPePoSwAm_V02_0_20241211`); **NV/IMEI (`0x3a0000`–`0x3fffff`) stripped** |
| `binaries/rsso_patch_v5.bin` | `fw+0x302000` | `593,920` (`0x91000`) | `6002ba151a419ec279829f003bbdedb7efa51dd1bb9223bdd13632ba8a444c0d` | Patched `rSso` slice with custom `"NO EXCUSES"` static splash + boot/shutdown progress-bar GIFs |
| `binaries/user_debloat_patch.bin` | `fw+0x85000` | `2,613,248` (`0x27e000`) | `39c2d2299f3589e4c786c032f70d09dda7ff678b50756add299def126b072df8` | Debloated `user` slice (Main Menu `28 → 23`, both `GUIMENU_GROUP_T` counts updated, v5 `rSso` boundary preserved) |
| `binaries/fw_v17_patch.bin` | `fw+0x85000` | `3,203,072` (`0x30e000`) | `41789cfa6f92501efc2f39d480a2f4608cafbbc5a2ce5dbbbf82b298ded30953` | v17 combined patch: B&W `"NO EXCUSES"` boot/shutdown + Desert Dune wallpaper + 23-icon debloated Main Menu + 3 centered page dots + stock icons/app UI |
| `binaries/rsso_v17.bin` | `fw+0x302000` | `593,920` (`0x91000`) | `5455dee52d250a249830b7140f035d1d3812d319f73165da2a6224f817b4ec78` | `rSso` v17 slice (preserves `user_debloated` `0x302000..0x302500` offset tail) |
| `binaries/fw_v19_patch.bin` | `fw+0x85000` | `3,203,072` (`0x30e000`) | `9b5c3c725e2134308b78227451915a00807332c1f75ea72a432a93bc833d53bf` | v19 combined patch: All v17 features + custom minimalist B&W power-off charging animation (`Logo 1`) + matching Charge Complete screen |
| `binaries/rsso_v19.bin` | `fw+0x302000` | `593,920` (`0x91000`) | `7677f289c829ac1b146423f3a8125640b0fbff2ec91a21b9c15199fcd419ae9a` | `rSso` v19 slice (custom charging animation + Charge Complete screen + v17 features; preserves `user_debloated` `0x302000..0x302500` offset tail) |
| `binaries/fw_v21_patch.bin` | `fw+0x85000` | `3,203,072` (`0x30e000`) | `25de5faff976878d280ab2d369eb6a84bdb18e2304ae5111d6de8f7bef70b8db` | **Recommended single-shot v21 patch:** All v19 features + Centered Side-by-Side Home Screen Clock (`C1`), vertical divider, stacked Weekday/Date, shifted SIM 1/2 (`y=82, 99`), and hidden bulky 12h AM/PM |

---

## Target Hardware & Firmware

| Property | Value |
| :--- | :--- |
| **Device** | KGTEL K2165 |
| **SoC** | Spreadtrum / Unisoc **SC6531E** (`CHIP ID = 0x65620001`, ARM9) |
| **Flash / RAM** | 4 MB SPI NOR (`0x400000` bytes) / 4 MB RAM |
| **Display** | `128×160` RGB565 LCD |
| **Secure Boot** | OFF (`BSL_REP_VER: "SPRD3"`) |
| **USB IDs** | `1782:4d00` (BootROM Download Mode), `1782:3d00` (Normal/Diag) |
| **Boot Key** | Hold **Left Soft Key (`LSOFT`, top-left menu button)** while plugging in USB |
| **Firmware Build** | `W218_K2165_KGTEL_EnFrArRuPePoSwAm_V02_0_20241211` |

---

## 4 MB SPI NOR Flash Map

| Address Range | Region | Notes |
| :--- | :--- | :--- |
| `0x000000` – `0x0859db` | Bootloader / `ps.bin` / init | Uncompressed — **never overwrite** |
| `0x0859dc` – `0x392b9b` | `DRPS` (`size=0x30d198`) | Contains 2 `COLB` entries (`0x392b74`) |
| ↳ `0x0859ec` | `user` `CAPN` | `data_size=0x27bbe0`, 973 × 4 KB pages, `colb_size=0x27cb14` (VA `0x08000000`) |
| ↳ `0x302500` | `rSso` (`rsrc.bin`) `CAPN` | `data_size=0x900cc`, 362 × 4 KB pages, `colb_size=0x90674` |
| `0x392b9c` – `0x39ffff` | `kern` `DRPS` + slack | Kernel + ~53 KB trailing space |
| `0x3a0000` – `0x3fffff` | EFS / NVITEMs + FAT12 | **IMEI & RF calibration live here — never overwrite** |

> **Shared 4 KB Boundary Warning (`0x302000..0x302fff`):**
> `user` ends inside sector `0x302000` and `rSso` begins at `0x302500`. Always build `user` patches on top of your latest patched `rSso` image (e.g. `flash_patched_v5.bin`) so flashing `fw+0x85000` does not revert `rSso` back to stock.

---

## Key Technical Findings

### 1. SC6531E `CAPN` LZMA Requirements (`tools/sprd_lzma_enc.c`)
- MOCOR uses Spreadtrum's `LZMA_SPRD_HACK` (`lzma_sprd = 1`, which skips literal-after-match context).
- Every 4 KB page **must** be encoded with `lc=0, lp=0, pb=2` (`0x5a`) and `dictSize=0x01000000`, producing the exact 13-byte header `5a000000010010000000000000`.
- Every `CAPN` page offset and `data_size` **must** be 4-byte aligned (ARMv5 alignment). Pad the end of `capn_data` with `0x00` to preserve the original `data_size` and `colb_size`.

### 2. Boot / Shutdown Logo & Early Static Splash (`scripts/make_progress_v5.py`)
- **Early static splash BMP** (`rsrc.bin:0x165060..0x166394`, `u32` size @ `0x16639c`):
  Uses Spreadtrum `0x1003` **RLE16** bottom-up `128×160` RGB565 BMP (66-byte header + bitfields `00f80000 e0070000 1f000000`). Scanlines are encoded as `(raw_count: u8, run_count: u8)` pairs terminated by `(0, 0)`. Quantizing to 6 colors (`dither=NONE`) keeps RLE runs compact (3,702 bytes in a 4,916-byte slot).
- **Power-on GIF (`Logo 0`)**: `rsrc.bin:0x011f54..0x014cce` (`u32` size @ `0x0da0`), 10-frame `128×160` GIF filling a `64×3` progress bar from 15% → 100% (`120 ms`/frame, holds `3000 ms` at 100%).
- **Power-off GIF (`Logo 1`)**: `rsrc.bin:0x014cdc..0x015ba3` (`u32` size @ `0x0dac`), 8-frame `128×160` GIF draining 100% → 0%.

### 3. Main Menu Debloating (`scripts/debloat_user.py`)
- `menu_mainmenu_icon[]` lives at `user.bin:0x38c274..0x38c6d4` (28 × 40-byte `GUIMENU_ITEM_T` entries).
- Removed 5 entries (28 → 23 items):
  - `[5]` `0x4000006e` (`ICON_STK` / SIM Toolkit)
  - `[22]` `0x40000070` (`ICON_BROWSER` / Browser)
  - `[25]` `0x40000120` (`LINK_OPERAMINI` / Opera Mini)
  - `[26]` `0x4000011f` (`LINK_FACEBOOK` / Facebook)
  - `[27]` `0x40000121` (3rd web link)
- **Both** `GUIMENU_GROUP_T` `item_count` fields pointing to `0x0838c274` must be updated from `28` → `23`:
  - `user.bin:0x190ca4` (`style=3`)
  - `user.bin:0x190cc0` (`group_id=3`, `style=9`)
- If the phone's cached NV grid (`MMINV_MAINMENU_ITEM_NUM` `0x0200` / `MMINV_MAINMENU_ITEM_DATA` `0x0201`) still displays blank gaps after flashing, running **Settings → Restore Factory Settings** on the phone (safe for IMEI/RF) forces MOCOR to rebuild the 23-icon grid from `user.bin`.

### 4. Non-Destructive User Lock Password Lookup
- On stock K2165 firmware, the user lock code is stored in plain ASCII inside **NV item `0x0343`** (835) inside the `0x3a0000`–`0x3fffff` EFS region, allowing non-destructive recovery from a full 4 MB flash dump without wiping user data or risking IMEI.

### 5. Home Screen Wallpapers & 3-Page Centered Menu Dots (`scripts/make_v16.py`, `scripts/make_v17.py`)
- **Home Screen Wallpapers (`scripts/make_v16.py`)**: Real `128×160` GIF89a wallpaper slots live at `rsrc.bin:0x15fcb4` (max `10,704` B, `u32` size `len+12` @ `0x15fc90`) and `0x162690` (max `10,512` B, `u32` size `len+12` @ `0x15fc9c`).
- **3-Page Centered Menu Dots (`scripts/make_v17.py`)**: The Main Menu page indicator uses `48×5` `ABMR` RLE + 3-bit packed-index bitmaps at `rsrc.bin:0x01ac34`, `0x01acac`, `0x01ad28` (and `0x01ada4` for page 4). Removing the 4th dot and centering 3 dots at `x=7, 22, 37` matches the 23-icon 3-page grid.
- **Shared `0x302000..0x302500` Boundary**: `user`'s `CAPN` offset table ends at `0x302500`, so any `rSso`-only slice flashed at `fw+0x302000` must preserve the active `user` partition's `0x302000..0x302500` tail — or flash the combined `binaries/fw_v19_patch.bin` at `fw+0x85000`.

### 6. Power-Off Charging Animation & Charge Complete Screen (`scripts/make_v18.py`, `scripts/make_v19.py`)
- **Boot vs. Shutdown vs. Power-Off Charging (`user.bin`)**:
  - **Power-On (`0x01a256` → `0x01a178(1)`)** and **Power-Off (`0x01a594` → `0x01a178(0)`)** both load `Logo 0` (`0x400000d3`, `rsrc.bin:0x011f54`).
  - **Power-Off Charging (`0x019606` → `0x019678`)** loads `Logo 1` (`0x400000d4`, `rsrc.bin:0x014cdc`, `3,783` B max). Replacing `Logo 1` with a custom `128×160` GIF89a (`assets/charging_preview.gif`, `2,525` B) gives charging its own animation without any `user.bin` code hooks.
- **Charge Complete Screen (`0x0198ca`)**: Displays the static `128×160` `ABMR` image `0x400000d5` (`rsrc.bin:0x015ba4`, `2,420` B slot) with the stock `"Charging complete"` / `"Battery full"` text (`0x4000054e`) drawn on top. Encoded as a 3-bit (`nc=8, fl=1`) `ABMR` (`1,618` B).

### 7. Centered Side-by-Side Home Screen Clock (`scripts/make_v20.py`, `scripts/make_v21.py`)
- **`OutputIdleTime` (`user.bin:0x0a6c5a..0x0a6e22`)**: Draws `18×26` clock digit sprites (`0x40000049..0x40000052`) stacked vertically on the left (`H1`/`H2` at `x=20, 39, y=22`; `M1`/`M2` at `x=20, 39, y=50`), hides the oversized `29×26` 12-hour `AM`/`PM` sprite (`0x0a6e00`), and draws the repurposed colon sprite (`0x40000053`, replaced with a `1×11` `ABMR` silver-white bar at `rsrc.bin:0x007648`) 5 times at `x=64, y=22..76` as a crisp centered vertical divider.
- **`OutputIdleDate` (`user.bin:0x0a75dc..0x0a76e4`)**: Replaced single-line `"DD-MM-YYYY Sun"` with two left-aligned `GUISTR_DrawTextToLCDSingleLine` (`0x297eb6`) calls to the right of the divider: Weekday (`Sun`) at `(71, 32)` and compact Date (`06-12`, `wstr_len=5`) at `(71, 52)`.
- **`OutputIdleNetworkName` (`user.bin:0x0a6e22..0x0a7140`)**: Shifted hardcoded SIM 1 (`0x0a7058`: `y=75 → 82`) and SIM 2 (`0x0a7088`: `y=94 → 99`) baselines cleanly below the stacked clock (`y=22..76`) and above the FM/Audio status row.

---

## Reproducible Usage (Linux + `spd_dump`)

### 1. Install USB udev Rule & Dump Stock 4 MB Backup
```bash
sudo cp udev/80-spd-mtk.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
```

Hold **Left Soft Key (`LSOFT`)**, plug in USB, and dump the full 4 MB flash (note: `nor_fdl1.bin` does not implement `power_off`):
```bash
~/spreadtrum_flash/spd_dump --wait 300 \
  fdl ~/spreadtrum_flash/nor_fdl1.bin 0x40004000 \
  read_flash 0x80000003 0 0x400000 flash_4mb.bin
```

### 2. Unpack Firmware & Build `sprd_lzma_enc`
```bash
# Unpack DRPS partitions (ps.bin, user.bin, rsrc.bin, kern.bin)
fphelper flash_4mb.bin unpack ./unpack

# Build standalone Spreadtrum LZMA encoder against bzpwork
git clone https://github.com/ilyazx/bzpwork.git
gcc -O2 -Wall -Ibzpwork/LZMA tools/sprd_lzma_enc.c \
  bzpwork/LZMA/Alloc.c bzpwork/LZMA/LzFind.c bzpwork/LZMA/LzmaEnc.c \
  -o tools/sprd_lzma_enc
```

### 3. Generate & Verify Patches
Run `scripts/make_progress_v5.py` first (produces `flash_patched_v5.bin` + `rsso_patch_v5.bin`), then `scripts/debloat_user.py` on top of `flash_patched_v5.bin` (produces `flash_debloat_v5.bin` + `user_debloat_patch.bin`).

Always verify bit-exact `CAPN` decompression before flashing:
```bash
fphelper flash_debloat_v5.bin drps_dec 0x859dc 0 verify_user.bin
cmp verify_user.bin user_debloated.bin && echo 'USER_BIT_EXACT_OK'

fphelper flash_debloat_v5.bin drps_dec 0x859dc 1 verify_rsrc.bin
cmp verify_rsrc.bin rsrc_patched_v5.bin && echo 'RSSO_STILL_INTACT_OK'

fphelper flash_debloat_v5.bin scan > /dev/null && echo 'SCAN_OK'
```

### 4. Surgical Flash (`spd_dump write_data`)
Flash **only** the modified slices (never touch `0x000000`–`0x084fff` or `0x3a0000`–`0x3fffff`):

```bash
# Recommended: single-shot v21 combined patch (C1 Home Screen Clock + v19 features @ 0x85000, size 0x30e000)
~/spreadtrum_flash/spd_dump --verbose 0 --wait 300 \
  fdl ~/spreadtrum_flash/nor_fdl1.bin 0x40004000 \
  write_data fw+0x85000 0 0x30e000 binaries/fw_v21_patch.bin

# Custom boot/shutdown logo (rSso @ 0x302000, size 0x91000)
~/spreadtrum_flash/spd_dump --verbose 0 --wait 300 \
  fdl ~/spreadtrum_flash/nor_fdl1.bin 0x40004000 \
  write_data fw+0x302000 0 0x91000 rsso_patch_v5.bin

# Debloated Main Menu (user @ 0x85000, size 0x27e000, includes v5 rSso boundary)
~/spreadtrum_flash/spd_dump --verbose 0 --wait 300 \
  fdl ~/spreadtrum_flash/nor_fdl1.bin 0x40004000 \
  write_data fw+0x85000 0 0x27e000 user_debloat_patch.bin
```

### 5. Restore Stock Firmware (If Needed)
Extract the original slice from your `flash_4mb.bin` backup and flash it back to `fw+0x85000` or `fw+0x302000`:
```bash
dd if=flash_4mb.bin of=stock_user_rsso.bin bs=4096 skip=133 count=782
~/spreadtrum_flash/spd_dump --verbose 0 --wait 300 \
  fdl ~/spreadtrum_flash/nor_fdl1.bin 0x40004000 \
  write_data fw+0x85000 0 0x30e000 stock_user_rsso.bin
```

---

## Hidden Dial Codes (`user.bin`)
- `#*8378#1#` — Engineering Menu
- `#*8378#2#` — Firmware Version
- `#*8378#3#` / `####1111#` — Production Info
- `#*8378#4#` — Phone Info
- `#*8378#5#` — Chip Test
- `*#37*#` — Hardware Tests

## Credits & Upstream Tools
- [ilyakurdyukov/spreadtrum_flash](https://github.com/ilyakurdyukov/spreadtrum_flash) (`spd_dump` & `nor_fdl1.bin`)
- `fphelper` (Spreadtrum `DRPS`/`COLB`/`CAPN` unpacker & scanner)
- [ilyazx/bzpwork](https://github.com/ilyazx/bzpwork) (`LZMA_SPRD_HACK` LZMA encoder sources)
