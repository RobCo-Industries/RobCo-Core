#include <robco/crc32.h>
#include <robco/rimg.h>

#include "rc_test.h"

#define IMG_SIZE 0x200

static uint8_t img[IMG_SIZE + 0x100];

static rimg_header_t *hdr(void)
{
    return (rimg_header_t *)(img + RIMG_HDR_OFFSET);
}

static void reseal(void)
{
    uint32_t file_size = hdr()->file_size;

    hdr()->crc32 = 0;
    hdr()->crc32 = crc32(img, file_size <= sizeof(img) ? file_size : sizeof(img));
}

/* A sealed BOOT example image at 0x8000, IMG_SIZE bytes. */
static void build(void)
{
    rimg_header_t *h = hdr();
    size_t i;

    memset(img, 0, sizeof(img));
    img[0] = 0x16;
    img[3] = 0xea; /* b 0x60 */
    memcpy(h->magic, RIMG_MAGIC_BOOT, 8);
    h->hdr_version = RIMG_HDR_VERSION;
    h->hdr_size = RIMG_HDR_SIZE;
    h->load_addr = 0x8000;
    h->file_size = IMG_SIZE;
    h->mem_size = IMG_SIZE + 0x4000;
    h->abi_version = (2 << 16) | 3;
    h->subtype = RIMG_BOOT_EXAMPLE;
    memcpy(h->name, "test", 4);
    for (i = 0x60; i < IMG_SIZE; i++) {
        img[i] = (uint8_t)i;
    }
    reseal();
}

static int check(const rimg_expect_t *e)
{
    return rimg_validate(img, IMG_SIZE, e, NULL);
}

TEST(ok_default_slot)
{
    const rimg_header_t *out = NULL;

    build();
    CHECK_EQ(rimg_validate(img, IMG_SIZE, NULL, &out), RIMG_OK);
    CHECK(out == hdr());
}

TEST(ok_explicit_expect_and_crc_matches_zlib_rule)
{
    rimg_expect_t e = { RIMG_MAGIC_BOOT, 0x200000, 0x200000, 2, IMG_SIZE };

    build();
    hdr()->load_addr = 0x200000;
    hdr()->subtype = RIMG_BOOT_AGENT;
    reseal();
    CHECK_EQ(check(&e), RIMG_OK);
    /* Extra readable bytes after the file do not matter. */
    CHECK_EQ(rimg_validate(img, sizeof(img), &e, NULL), RIMG_OK);
}

TEST(io_short)
{
    build();
    CHECK_EQ(rimg_validate(img, 0x5f, NULL, NULL), RIMG_E_IO);
    CHECK_EQ(rimg_validate(NULL, IMG_SIZE, NULL, NULL), RIMG_E_IO);
}

TEST(magic)
{
    rimg_expect_t e = { RIMG_MAGIC_ROM1, 0, 0, 0, 0 };

    build();
    CHECK_EQ(check(&e), RIMG_E_MAGIC);
    memcpy(hdr()->magic, "BOGUS\0\0\0", 8);
    reseal();
    CHECK_EQ(check(NULL), RIMG_E_MAGIC);
    memset(img, 0, sizeof(img));
    CHECK_EQ(check(NULL), RIMG_E_MAGIC);
}

TEST(version)
{
    build();
    hdr()->hdr_version = 2;
    CHECK_EQ(check(NULL), RIMG_E_VERSION);
    build();
    hdr()->hdr_size = 60;
    CHECK_EQ(check(NULL), RIMG_E_VERSION);
    build();
    hdr()->flags = 4;
    CHECK_EQ(check(NULL), RIMG_E_VERSION);
    build();
    hdr()->reserved = 1;
    CHECK_EQ(check(NULL), RIMG_E_VERSION);
}

TEST(meta_follows_magic)
{
    /* A stage must not carry META. */
    build();
    hdr()->flags = RIMG_FLAG_META;
    reseal();
    CHECK_EQ(check(NULL), RIMG_E_VERSION);
    /* A ROM must. */
    build();
    memcpy(hdr()->magic, RIMG_MAGIC_ROM1, 8);
    hdr()->load_addr = 0x400000;
    hdr()->abi_version = 2 << 16;
    hdr()->subtype = RIMG_ROM1_SYSTEM;
    reseal();
    CHECK_EQ(check(NULL), RIMG_E_VERSION);
    hdr()->flags = RIMG_FLAG_META;
    reseal();
    CHECK_EQ(check(NULL), RIMG_OK);
}

TEST(size)
{
    rimg_expect_t e = { NULL, 0, 0, 0, IMG_SIZE + 4 };

    build();
    CHECK_EQ(check(&e), RIMG_E_SIZE);
    CHECK_EQ(rimg_validate(img, IMG_SIZE - 1, NULL, NULL), RIMG_E_SIZE);
    hdr()->file_size = 0x5c;
    CHECK_EQ(check(NULL), RIMG_E_SIZE);
    build();
    memcpy(hdr()->magic, RIMG_MAGIC_ROM1, 8);
    hdr()->flags = RIMG_FLAG_META;
    hdr()->file_size = 0x100;
    CHECK_EQ(check(NULL), RIMG_E_SIZE);
}

TEST(bounds)
{
    rimg_expect_t e = { NULL, 0x200000, 0x200000, 0, 0 };

    build();
    CHECK_EQ(check(&e), RIMG_E_BOUNDS);
    hdr()->subtype = 1;
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);
    build();
    hdr()->load_addr = 0x9000;
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);
    build();
    hdr()->mem_size = IMG_SIZE - 1;
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);
    build();
    hdr()->mem_size = 0xf8001;
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);
    build();
    hdr()->mem_size = 0xfffffff0u; /* no 32-bit wrap */
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);
    build();
    memcpy(hdr()->magic, RIMG_MAGIC_ROBCO78, 8);
    hdr()->flags = RIMG_FLAG_META;
    hdr()->subtype = RIMG_HOLO_DATA;
    hdr()->load_addr = 0x800000;
    hdr()->abi_version = 2 << 16;
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);
}

/* A sealed image of `magic` with META, at load_addr, of ABI major `major`. */
static void build_meta(const char *magic, uint32_t subtype, uint32_t load_addr, uint32_t major)
{
    build();
    memcpy(hdr()->magic, magic, 8);
    hdr()->flags = RIMG_FLAG_META;
    hdr()->subtype = subtype;
    hdr()->load_addr = load_addr;
    hdr()->abi_version = major << 16;
    reseal();
}

/* Major 1 needs abi_major = 1, major 2 is the default. */
static void check_majors(const char *magic, uint32_t subtype, uint32_t load_addr)
{
    rimg_expect_t one = { NULL, 0, 0, 1, 0 };

    build_meta(magic, subtype, load_addr, 1);
    CHECK_EQ(check(NULL), RIMG_E_ABI);
    CHECK_EQ(rimg_check_header(img, IMG_SIZE, NULL), RIMG_E_ABI);
    CHECK_EQ(check(&one), RIMG_OK);
    build_meta(magic, subtype, load_addr, 2);
    CHECK_EQ(check(NULL), RIMG_OK);
    CHECK_EQ(check(&one), RIMG_E_ABI);
}

TEST(abi)
{
    rimg_expect_t e = { NULL, 0, 0, 3, 0 };

    build();
    CHECK_EQ(check(&e), RIMG_E_ABI);
    hdr()->abi_version = 1 << 16;
    reseal();
    CHECK_EQ(check(NULL), RIMG_E_ABI);
    check_majors(RIMG_MAGIC_ROM1, RIMG_ROM1_SYSTEM, 0x400000);
    check_majors(RIMG_MAGIC_ROBCO78, RIMG_HOLO_GAME, 0x800000);
}

TEST(crc)
{
    build();
    img[0x100] ^= 0x01;
    CHECK_EQ(check(NULL), RIMG_E_CRC);
    build();
    hdr()->crc32 ^= 1;
    CHECK_EQ(check(NULL), RIMG_E_CRC);
}

TEST(crc_ignores_its_own_field)
{
    uint32_t sealed;

    build();
    sealed = hdr()->crc32;
    CHECK_EQ(rimg_crc(img, IMG_SIZE), sealed);
    /* The value in the crc32 field does not change the result. */
    hdr()->crc32 = 0xdeadbeefu;
    CHECK_EQ(rimg_crc(img, IMG_SIZE), sealed);
    img[IMG_SIZE - 1] ^= 0x80;
    CHECK(rimg_crc(img, IMG_SIZE) != sealed);
    CHECK_EQ(rimg_crc(NULL, IMG_SIZE), 0);
    CHECK_EQ(rimg_crc(img, 0x3f), 0);
}

TEST(order)
{
    build();
    hdr()->hdr_version = 9;
    img[0x100] ^= 1;
    memcpy(hdr()->magic, "XXXX\0\0\0\0", 8);
    CHECK_EQ(check(NULL), RIMG_E_MAGIC);
    build();
    hdr()->load_addr = 0x9000;
    hdr()->abi_version = 5 << 16;
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);
}

TEST(strerror)
{
    CHECK_STR(rimg_strerror(RIMG_OK), "ok");
    CHECK_STR(rimg_strerror(RIMG_E_NOFILE), "nofile");
    CHECK_STR(rimg_strerror(RIMG_E_MAGIC), "magic");
    CHECK_STR(rimg_strerror(RIMG_E_CRC), "crc");
    CHECK_STR(rimg_strerror(9), "unknown");
    CHECK_STR(rimg_strerror(-1), "unknown");
}

static int self_scan(uint32_t *n)
{
    return rimg_self_scan(hdr(), RIMG_MAGIC_BOOT, 0x8000, IMG_SIZE, n);
}

TEST(self_scan_ok)
{
    uint32_t n = 0;

    build();
    CHECK_EQ(self_scan(&n), RIMG_OK);
    CHECK_EQ(n, IMG_SIZE);
}

TEST(self_scan_size)
{
    uint32_t n = 7;

    build();
    hdr()->file_size = IMG_SIZE + 4;
    CHECK_EQ(self_scan(&n), RIMG_E_SIZE);
    CHECK_EQ(n, 7);
    hdr()->file_size = 0xfffffff0u;
    CHECK_EQ(self_scan(&n), RIMG_E_SIZE);
    hdr()->file_size = IMG_SIZE - 4;
    CHECK_EQ(self_scan(&n), RIMG_E_SIZE);
    hdr()->file_size = 0;
    CHECK_EQ(self_scan(&n), RIMG_E_SIZE);
    CHECK_EQ(n, 7);
}

TEST(self_scan_header_fields)
{
    build();
    hdr()->magic[0] = 'X';
    CHECK_EQ(self_scan(NULL), RIMG_E_MAGIC);
    build();
    hdr()->hdr_version = 2;
    CHECK_EQ(self_scan(NULL), RIMG_E_VERSION);
    build();
    hdr()->hdr_size = 32;
    CHECK_EQ(self_scan(NULL), RIMG_E_VERSION);
    build();
    hdr()->load_addr = 0x9000;
    CHECK_EQ(self_scan(NULL), RIMG_E_BOUNDS);
    CHECK_EQ(rimg_self_scan(NULL, RIMG_MAGIC_BOOT, 0x8000, IMG_SIZE, NULL), RIMG_E_MAGIC);
}

TEST(self_scan_order)
{
    build();
    hdr()->load_addr = 0x9000;
    hdr()->file_size = 0;
    hdr()->hdr_version = 9;
    hdr()->magic[0] = 'X';
    CHECK_EQ(self_scan(NULL), RIMG_E_MAGIC);
    memcpy(hdr()->magic, RIMG_MAGIC_BOOT, 8);
    CHECK_EQ(self_scan(NULL), RIMG_E_VERSION);
    hdr()->hdr_version = RIMG_HDR_VERSION;
    CHECK_EQ(self_scan(NULL), RIMG_E_SIZE);
    hdr()->file_size = IMG_SIZE;
    CHECK_EQ(self_scan(NULL), RIMG_E_BOUNDS);
}

/* ---- Data items, ROBCO78 subtypes 2 to 5 ---- */

static rimg_data_t *blk(void)
{
    return (rimg_data_t *)(img + RIMG_DATA_OFFSET);
}

/* A sealed data item of IMG_SIZE bytes. Its payload starts at 0x140. */
static void build_data(uint32_t subtype)
{
    build();
    img[0] = 0xfe;
    img[1] = 0xff;
    img[2] = 0xff;
    img[3] = 0xea; /* b . */
    memcpy(hdr()->magic, RIMG_MAGIC_ROBCO78, 8);
    hdr()->flags = RIMG_FLAG_META;
    hdr()->subtype = subtype;
    hdr()->load_addr = 0;
    hdr()->mem_size = IMG_SIZE;
    hdr()->abi_version = 2 << 16;
    memset(img + RIMG_META_OFFSET, 0, RIMG_META_SIZE + RIMG_DATA_SIZE);
    blk()->data_offset = RIMG_DATA_END;
    blk()->data_size = IMG_SIZE - RIMG_DATA_END;
    reseal();
}

TEST(data_item_ok)
{
    const rimg_header_t *out;
    uint32_t kind;

    for (kind = RIMG_HOLO_DATA; kind <= RIMG_HOLO_LABEL; kind++) {
        build_data(kind);
        out = NULL;
        CHECK_EQ(rimg_validate(img, IMG_SIZE, NULL, &out), RIMG_OK);
        CHECK(out == hdr());
    }
}

TEST(data_item_size)
{
    build_data(RIMG_HOLO_AUDIO);
    hdr()->file_size = 0x13f;
    hdr()->mem_size = 0x13f;
    reseal();
    CHECK_EQ(rimg_validate(img, IMG_SIZE, NULL, NULL), RIMG_E_SIZE);
    if (sizeof(size_t) >= 8) {
        build_data(RIMG_HOLO_AUDIO);
        hdr()->file_size = 0x80000000u;
        hdr()->mem_size = 0x80000000u;
        CHECK_EQ(rimg_check_header(img, (size_t)0x80000000u, NULL), RIMG_E_SIZE);
    }
}

TEST(data_item_bounds)
{
    build_data(RIMG_HOLO_TEXT);
    hdr()->load_addr = 4;
    reseal();
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);

    build_data(RIMG_HOLO_TEXT);
    hdr()->mem_size = IMG_SIZE + 1;
    reseal();
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);

    build_data(RIMG_HOLO_TEXT);
    blk()->data_offset = 0x13c;
    reseal();
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);

    build_data(RIMG_HOLO_TEXT);
    blk()->data_size = 0;
    reseal();
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);

    build_data(RIMG_HOLO_TEXT);
    blk()->data_size = IMG_SIZE - RIMG_DATA_END + 1;
    reseal();
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);

    build_data(RIMG_HOLO_TEXT);
    blk()->data_offset = 0xfffffff0u;
    blk()->data_size = 0x200;
    reseal();
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);
}

TEST(data_item_slot_given)
{
    rimg_expect_t e = { NULL, 0, IMG_SIZE, 0, 0 };

    build_data(RIMG_HOLO_DATA);
    CHECK_EQ(check(NULL), RIMG_OK);
    CHECK_EQ(check(&e), RIMG_E_BOUNDS);
    CHECK_EQ(rimg_check_header(img, IMG_SIZE, &e), RIMG_E_BOUNDS);
}

TEST(data_item_not_judged)
{
    build_data(RIMG_HOLO_AUDIO);
    blk()->format = 7;
    blk()->flags = 0xffff;
    blk()->rate = 12345;
    memset(blk()->reserved, 0xff, sizeof(blk()->reserved));
    reseal();
    CHECK_EQ(check(NULL), RIMG_OK);
}

TEST(data_item_order)
{
    /* Step 3 before step 4. */
    build_data(RIMG_HOLO_AUDIO);
    hdr()->file_size = 0x13f;
    hdr()->mem_size = 0x13f;
    hdr()->load_addr = 0x800000;
    reseal();
    CHECK_EQ(check(NULL), RIMG_E_SIZE);
    /* Step 4 before step 5. */
    build_data(RIMG_HOLO_AUDIO);
    blk()->data_size = 0;
    hdr()->abi_version = 1 << 16;
    reseal();
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);
    /* Step 5 before step 6. */
    build_data(RIMG_HOLO_AUDIO);
    hdr()->abi_version = 1 << 16;
    reseal();
    img[0x180] ^= 1;
    CHECK_EQ(check(NULL), RIMG_E_ABI);
}

TEST(data_item_check_header)
{
    uint8_t *head = malloc(RIMG_HDR_OFFSET + RIMG_HDR_SIZE);

    CHECK(head != NULL);
    if (head == NULL) {
        return;
    }
    build_data(RIMG_HOLO_LABEL);
    memcpy(head, img, RIMG_HDR_OFFSET + RIMG_HDR_SIZE);
    CHECK_EQ(rimg_check_header(head, IMG_SIZE, NULL), RIMG_OK);
    free(head);

    blk()->data_size = 0;
    reseal();
    CHECK_EQ(rimg_check_header(img, IMG_SIZE, NULL), RIMG_OK);
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);

    build_data(RIMG_HOLO_LABEL);
    hdr()->load_addr = 4;
    reseal();
    CHECK_EQ(rimg_check_header(img, IMG_SIZE, NULL), RIMG_E_BOUNDS);
    CHECK_EQ(check(NULL), RIMG_E_BOUNDS);
}

TEST(unknown_kind)
{
    static const uint32_t kinds[] = { 6, 255, 256 };
    size_t i;

    for (i = 0; i < sizeof(kinds) / sizeof(kinds[0]); i++) {
        build_data(kinds[i]);
        CHECK_EQ(check(NULL), RIMG_E_BOUNDS);
    }
}
