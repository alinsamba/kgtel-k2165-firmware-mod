#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include "bzpwork/LZMA/Alloc.h"
#include "bzpwork/LZMA/LzmaEnc.h"

int lzma_sprd = 1;

static void *SzAlloc(void *p, size_t size) { (void)p; return MyAlloc(size); }
static void SzFree(void *p, void *address) { (void)p; MyFree(address); }
static ISzAlloc g_Alloc = { SzAlloc, SzFree };

int main(int argc, char **argv) {
    if (argc != 3) { fprintf(stderr, "usage: %s <in.bin> <out.lzma>\n", argv[0]); return 1; }
    FILE *fi = fopen(argv[1], "rb");
    if (!fi) return 1;
    fseek(fi, 0, SEEK_END);
    size_t srcLen = ftell(fi);
    fseek(fi, 0, SEEK_SET);
    uint8_t *src = (uint8_t*)malloc(srcLen);
    if (fread(src, 1, srcLen, fi) != srcLen) return 1;
    fclose(fi);

    size_t outCap = srcLen * 2 + 4096;
    uint8_t *dest = (uint8_t*)malloc(outCap);
    CLzmaEncProps props;
    LzmaEncProps_Init(&props);
    props.level = 9;
    props.lc = 0;
    props.lp = 0;
    props.pb = 2;
    props.fb = 32;
    props.mc = 32;
    props.dictSize = 0x01000000;
    lzma_sprd = 1;

    SizeT propsSize = 5;
    SizeT destLen = outCap - 13;
    uint64_t sz64 = (uint64_t)srcLen;
    memcpy(dest + 5, &sz64, 8);

    SRes res = LzmaEncode(dest + 13, &destLen, src, srcLen, &props, dest, &propsSize, 0, NULL, &g_Alloc, &g_Alloc);
    if (res != SZ_OK) { fprintf(stderr, "LzmaEncode failed: %d\n", res); return 1; }

    FILE *fo = fopen(argv[2], "wb");
    if (!fo) return 1;
    fwrite(dest, 1, 13 + destLen, fo);
    fclose(fo);
    return 0;
}
