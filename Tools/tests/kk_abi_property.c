/*
 * kk_abi_property.c — deterministic seeded C99 property/mutation/concurrency
 * harness for the KeyKeyMac C ABI (include/keykey_engine_ffi.h).
 *
 * Usage: kk_abi_property <repo_data_dir> <writable_temp_user_dir>
 *
 * Environment:
 *   KK_FUZZ_SEED             uint64 seed (decimal or 0x hex)
 *                            default 0x4B4B4D3200000001
 *   KK_FUZZ_ITERATIONS       total randomized iterations (default 2000,
 *                            hard cap 100000)
 *   KK_FUZZ_REGRESSION_ONLY  "1" to run only fixed table/regression cases
 *
 * The harness is offline, writes only under <writable_temp_user_dir> (plus
 * engine-internal temp files under TMPDIR which it removes), frees every
 * returned KkBytes, and exits nonzero printing a reproducible
 *   [FAIL] seed=0x... iter=N symbol=kk_... case=... input_hex=...
 * line on failure.
 */

#define _POSIX_C_SOURCE 200809L

#include "keykey_engine_ffi.h"

#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <inttypes.h>
#include <limits.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define KK_EXPECTED_SYMBOLS 61u
#define KK_MAX_INPUT 65536u
#define KK_MAX_PATH 2048u
#define KK_DEFAULT_SEED 0x4B4B4D3200000001ULL
#define KK_DEFAULT_ITERATIONS 2000ULL
#define KK_MAX_ITERATIONS 100000ULL
#define KK_REGRESSION_ITERS_PER_SEED 24u

static const uint64_t KK_REGRESSION_SEEDS[] = {
    0x4B4B4D3200000001ULL,
    0x0000000000000001ULL,
    0x9E3779B97F4A7C15ULL,
    0xDEADBEEFCAFEBABEULL,
};

#define KK_REGRESSION_SEED_COUNT \
    (sizeof(KK_REGRESSION_SEEDS) / sizeof(KK_REGRESSION_SEEDS[0]))

static const uint8_t kk_len_isize_max_plus_1_bytes[1] = {0};
static const size_t KK_LEN_ISIZE_MAX = (size_t)PTRDIFF_MAX;
static const size_t KK_LEN_ISIZE_MAX_PLUS_1 = (size_t)PTRDIFF_MAX + 1u;
static const size_t KK_LEN_SIZE_MAX = (size_t)-1;

/* ------------------------------------------------------------------------- */
/* Deterministic PRNG: xorshift64*                                           */
/* ------------------------------------------------------------------------- */

typedef struct {
    uint64_t state;
} KkRng;

static uint64_t kk_rng_next(KkRng *rng) {
    uint64_t x = rng->state;
    if (x == 0) {
        x = 0x9E3779B97F4A7C15ULL;
    }
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    rng->state = x;
    return x * 0x2545F4914F6CDD1DULL;
}

static size_t kk_rng_below(KkRng *rng, size_t bound) {
    if (bound == 0) {
        return 0;
    }
    return (size_t)(kk_rng_next(rng) % (uint64_t)bound);
}

/* ------------------------------------------------------------------------- */
/* Corpus                                                                    */
/* ------------------------------------------------------------------------- */

typedef struct {
    const char *name;
    const uint8_t *data;
    size_t len;
    int valid_utf8;
} KkCorpus;

static uint8_t g_long_valid[KK_MAX_INPUT];
static uint8_t g_long_path[1000];

static const uint8_t kk_bytes_hkscs[] = {0xF0, 0xA8, 0xAB, 0xA2, 0xE8, 0x87, 0x89, 0xE5, 0xAD, 0x97};
static const uint8_t kk_bytes_combining[] = {'e', 0xCC, 0x81, 'a', 0xCC, 0x88, 'o', 0xCC, 0x83};
static const uint8_t kk_bytes_embedded_nul[] = {'a', 0x00, 'b', 'c', 0x00};
static const uint8_t kk_bytes_invalid_ff[] = {0xFF, 0xFE, 0x80, 0x81};
static const uint8_t kk_bytes_truncated_utf8[] = {0xE4, 0xB8};
static const uint8_t kk_bytes_truncated_emoji[] = {0xF0, 0x9F, 0x98};
static const uint8_t kk_bytes_overlong2[] = {0xC0, 0xAF};
static const uint8_t kk_bytes_overlong3[] = {0xE0, 0x80, 0xAF};
static const uint8_t kk_bytes_lone_surrogate[] = {0xED, 0xA0, 0x80};
static const uint8_t kk_bytes_lone_continuation[] = {0x80, 0xBF, 0xB0};
static const uint8_t kk_bytes_path_nul[] = {'d', 'i', 'r', 0x00, '/', 'f', 'i', 'l', 'e'};
static const uint8_t kk_bytes_wire_truncated[] = {0x01, 0x00, 0x00, 0x00, 0x41, 0x42};
static const uint8_t kk_bytes_wire_count_gt[] = {0xFF, 0xFF, 0xFF, 0xFF, 0x00, 0x01, 0x02};
static const uint8_t kk_bytes_wire_trailing[] = {0x03, 0x00, 0x00, 0x00, 'a', 'b', 'c', 0xDE, 0xAD};
static const uint8_t kk_bytes_wire_huge_len[] = {0x00, 0x00, 0x00, 0x80, 0x7F, 0xFF, 0xFF, 0xFF};
static const uint8_t kk_bytes_malformed_cin[] = {
    'a', ' ', 'b', ' ', 'c', '\n', '%', '%', ' ', 0x00, 'b', 'r', 'o', 'k', 'e', 'n', '\n'};

static const KkCorpus kk_corpus[] = {
    {"empty", (const uint8_t *)"", 0, 1},
    {"ascii", (const uint8_t *)"abcXYZ 123 !@#", sizeof("abcXYZ 123 !@#") - 1u, 1},
    {"cjk", (const uint8_t *)"中文測試粵語輸入", sizeof("中文測試粵語輸入") - 1u, 1},
    {"hkscs_plane2", kk_bytes_hkscs, sizeof(kk_bytes_hkscs), 1},
    {"emoji_surrogates", (const uint8_t *)"😀🚀𨋢", sizeof("😀🚀𨋢") - 1u, 1},
    {"combining_marks", kk_bytes_combining, sizeof(kk_bytes_combining), 1},
    {"embedded_nul", kk_bytes_embedded_nul, sizeof(kk_bytes_embedded_nul), 1},
    {"long_ascii", g_long_valid, KK_MAX_INPUT, 1},
    {"invalid_ff", kk_bytes_invalid_ff, sizeof(kk_bytes_invalid_ff), 0},
    {"truncated_utf8", kk_bytes_truncated_utf8, sizeof(kk_bytes_truncated_utf8), 0},
    {"truncated_emoji", kk_bytes_truncated_emoji, sizeof(kk_bytes_truncated_emoji), 0},
    {"overlong2", kk_bytes_overlong2, sizeof(kk_bytes_overlong2), 0},
    {"overlong3", kk_bytes_overlong3, sizeof(kk_bytes_overlong3), 0},
    {"lone_surrogate", kk_bytes_lone_surrogate, sizeof(kk_bytes_lone_surrogate), 0},
    {"lone_continuation", kk_bytes_lone_continuation, sizeof(kk_bytes_lone_continuation), 0},
    {"embedded_nul_path", kk_bytes_path_nul, sizeof(kk_bytes_path_nul), 0},
    {"path_weird", (const uint8_t *)"path with spaces/中文/😀/../percent%2F/back\\slash//",
     sizeof("path with spaces/中文/😀/../percent%2F/back\\slash//") - 1u, 0},
    {"path_traversal", (const uint8_t *)"../../../etc/../tmp//..",
     sizeof("../../../etc/../tmp//..") - 1u, 0},
    {"long_path", g_long_path, sizeof(g_long_path), 0},
    {"wire_truncated_len", kk_bytes_wire_truncated, sizeof(kk_bytes_wire_truncated), 0},
    {"wire_count_gt_remaining", kk_bytes_wire_count_gt, sizeof(kk_bytes_wire_count_gt), 0},
    {"wire_trailing_bytes", kk_bytes_wire_trailing, sizeof(kk_bytes_wire_trailing), 0},
    {"wire_huge_u32_len", kk_bytes_wire_huge_len, sizeof(kk_bytes_wire_huge_len), 0},
    {"malformed_plist", (const uint8_t *)"<?xml version=\"1.0\"?><plist><dict><key>Broken</key><string>unterminated",
     sizeof("<?xml version=\"1.0\"?><plist><dict><key>Broken</key><string>unterminated") - 1u, 0},
    {"malformed_cin", kk_bytes_malformed_cin, sizeof(kk_bytes_malformed_cin), 0},
    {"malformed_custom_phrase", (const uint8_t *)"測試\t\t\t\n@CANTO_CONVERT:bad\n<<<>>>",
     sizeof("測試\t\t\t\n@CANTO_CONVERT:bad\n<<<>>>") - 1u, 0},
    {"malformed_english", (const uint8_t *)"key\t\tvalue\tunterminated\nk2\x00v2",
     sizeof("key\t\tvalue\tunterminated\nk2\x00v2") - 1u, 0},
};

static const size_t kk_corpus_count = sizeof(kk_corpus) / sizeof(kk_corpus[0]);

static void kk_init_corpus(void) {
    size_t i;
    const char *prefix = "SmartCantonese 粵語 ";
    size_t prefix_len = strlen(prefix);
    memset(g_long_valid, 'a', sizeof(g_long_valid));
    memcpy(g_long_valid, prefix, prefix_len);
    memset(g_long_path, 'p', sizeof(g_long_path));
    for (i = 0; i < sizeof(g_long_path); i += 7u) {
        g_long_path[i] = (uint8_t)('/');
    }
}

/* ------------------------------------------------------------------------- */
/* Paths, temporary files, cleanup                                           */
/* ------------------------------------------------------------------------- */

static int kk_pathf(char *dst, size_t cap, const char *fmt, ...) {
    va_list ap;
    int n;
    va_start(ap, fmt);
    n = vsnprintf(dst, cap, fmt, ap);
    va_end(ap);
    return n > 0 && (size_t)n < cap;
}

static int kk_write_file(const char *path, const uint8_t *data, size_t len) {
    FILE *f = fopen(path, "wb");
    size_t wrote;
    int closed;
    if (f == NULL) {
        return 0;
    }
    wrote = len == 0 ? 0 : fwrite(data, 1, len, f);
    closed = fclose(f);
    return wrote == len && closed == 0;
}

static void kk_rm_rf(const char *path) {
    struct stat st;
    if (lstat(path, &st) != 0) {
        return;
    }
    if (S_ISDIR(st.st_mode)) {
        DIR *dir = opendir(path);
        if (dir != NULL) {
            struct dirent *ent;
            while ((ent = readdir(dir)) != NULL) {
                char child[KK_MAX_PATH];
                if (strcmp(ent->d_name, ".") == 0 || strcmp(ent->d_name, "..") == 0) {
                    continue;
                }
                if (kk_pathf(child, sizeof(child), "%s/%s", path, ent->d_name)) {
                    kk_rm_rf(child);
                }
            }
            closedir(dir);
        }
        rmdir(path);
    } else {
        unlink(path);
    }
}

/* ------------------------------------------------------------------------- */
/* Context, failure reporting, helpers                                       */
/* ------------------------------------------------------------------------- */

typedef struct KkHarnessCtx KkHarnessCtx;

struct KkHarnessCtx {
    const char *data_dir;
    char work_dir[KK_MAX_PATH];
    char scratch_user_dir[KK_MAX_PATH];
    char phrase_db[KK_MAX_PATH];
    char weird_db[KK_MAX_PATH];
    char dir_path[KK_MAX_PATH];
    char missing_db_path[KK_MAX_PATH];
    char weird_export_file[KK_MAX_PATH];
    char plist_path[KK_MAX_PATH];
    char weird_plist_path[KK_MAX_PATH];
    char malformed_plist_file[KK_MAX_PATH];
    char import_valid_file[KK_MAX_PATH];
    char malformed_import_file[KK_MAX_PATH];
    char generated_import_file[KK_MAX_PATH];
    char sys_db[KK_MAX_PATH];

    uint64_t seed;
    uint64_t iterations;
    uint64_t iter;
    const char *symbol;
    const char *case_name;
    KkRng rng;
    uint8_t *input_buf;
    size_t input_len;
    int failed;
    int regression_only;

    KkRuntime *rt;
    KkSession *session;
};

static void kk_fail(KkHarnessCtx *ctx, const char *case_name, const uint8_t *data, size_t len) {
    size_t i;
    if (ctx->failed) {
        return;
    }
    ctx->failed = 1;
    fprintf(stderr,
            "[FAIL] seed=0x%016" PRIx64 " iter=%" PRIu64 " symbol=%s case=%s input_hex=",
            ctx->seed, ctx->iter, ctx->symbol != NULL ? ctx->symbol : "unknown",
            case_name != NULL ? case_name : (ctx->case_name != NULL ? ctx->case_name : "case"));
    if (data != NULL) {
        for (i = 0; i < len; i++) {
            fprintf(stderr, "%02x", (unsigned)data[i]);
        }
    }
    fprintf(stderr, "\n");
    fflush(stderr);
}

static int kk_bytes_struct_ok(KkBytes b) {
    if (b.len == 0) {
        return 1;
    }
    return b.ptr != NULL && b.cap >= b.len;
}

static int kk_expect_bytes_struct(KkHarnessCtx *ctx, KkBytes b, const char *case_name) {
    int ok = kk_bytes_struct_ok(b);
    kk_bytes_free(b);
    if (!ok) {
        kk_fail(ctx, case_name, ctx->input_buf, ctx->input_len);
        return 0;
    }
    return 1;
}

static int kk_expect_nonempty(KkHarnessCtx *ctx, KkBytes b, const char *case_name) {
    int ok = kk_bytes_struct_ok(b) && b.len > 0;
    kk_bytes_free(b);
    if (!ok) {
        kk_fail(ctx, case_name, ctx->input_buf, ctx->input_len);
        return 0;
    }
    return 1;
}

static int kk_expect_empty(KkHarnessCtx *ctx, KkBytes b, const char *case_name) {
    int ok = kk_bytes_struct_ok(b) && b.len == 0;
    kk_bytes_free(b);
    if (!ok) {
        kk_fail(ctx, case_name, ctx->input_buf, ctx->input_len);
        return 0;
    }
    return 1;
}

static int kk_expect_bytes_eq(KkHarnessCtx *ctx, KkBytes b, const char *expected,
                              size_t expected_len, const char *case_name) {
    int ok = kk_bytes_struct_ok(b) && b.len == expected_len &&
             (expected_len == 0 || (b.ptr != NULL && memcmp(b.ptr, expected, expected_len) == 0));
    kk_bytes_free(b);
    if (!ok) {
        kk_fail(ctx, case_name, (const uint8_t *)expected, expected_len);
        return 0;
    }
    return 1;
}

#define KK_CHECK(ctx, cond, case_name)                                     \
    do {                                                                   \
        if (!(cond)) {                                                     \
            kk_fail((ctx), (case_name), (ctx)->input_buf, (ctx)->input_len); \
            return 1;                                                      \
        }                                                                  \
    } while (0)

/* ------------------------------------------------------------------------- */
/* Input generation and mutation                                             */
/* ------------------------------------------------------------------------- */

static void kk_gen_valid_input(KkHarnessCtx *ctx) {
    size_t tries;
    size_t pick;
    int use_long = (kk_rng_below(&ctx->rng, 32) == 0);
    if (use_long) {
        memcpy(ctx->input_buf, kk_corpus[7].data, kk_corpus[7].len);
        ctx->input_len = kk_corpus[7].len;
        return;
    }
    for (tries = 0; tries < 64; tries++) {
        pick = kk_rng_below(&ctx->rng, kk_corpus_count);
        if (!kk_corpus[pick].valid_utf8 || kk_corpus[pick].len > 1024) {
            continue;
        }
        if (kk_corpus[pick].len > 0) {
            memcpy(ctx->input_buf, kk_corpus[pick].data, kk_corpus[pick].len);
        }
        ctx->input_len = kk_corpus[pick].len;
        return;
    }
    memcpy(ctx->input_buf, "abc", 3);
    ctx->input_len = 3;
}

static void kk_gen_malformed_input(KkHarnessCtx *ctx) {
    static const uint8_t interesting[] = {
        0x00, 0x01, 0x7F, 0x80, 0xBF, 0xC0, 0xE0, 0xF0, 0xFE, 0xFF,
        '/', '\\', '.', '%', '\t', '\n', ' ', 'a'};
    size_t pick = kk_rng_below(&ctx->rng, kk_corpus_count);
    size_t len = kk_corpus[pick].len;
    size_t mutations = 1u + kk_rng_below(&ctx->rng, 3u);
    size_t m;
    if (len > KK_MAX_INPUT) {
        len = KK_MAX_INPUT;
    }
    if (len > 0) {
        memcpy(ctx->input_buf, kk_corpus[pick].data, len);
    }
    for (m = 0; m < mutations; m++) {
        size_t kind = kk_rng_below(&ctx->rng, 6u);
        if (len == 0) {
            ctx->input_buf[0] = 0xFF;
            len = 1;
            continue;
        }
        if (kind == 0) {
            size_t pos = kk_rng_below(&ctx->rng, len);
            ctx->input_buf[pos] ^= (uint8_t)(1u << kk_rng_below(&ctx->rng, 8u));
        } else if (kind == 1) {
            size_t pos = kk_rng_below(&ctx->rng, len);
            ctx->input_buf[pos] = interesting[kk_rng_below(&ctx->rng, sizeof(interesting))];
        } else if (kind == 2) {
            len = kk_rng_below(&ctx->rng, len);
        } else if (kind == 3) {
            if (len < KK_MAX_INPUT) {
                size_t start = kk_rng_below(&ctx->rng, len);
                size_t max_chunk = len - start;
                size_t room = KK_MAX_INPUT - len;
                size_t chunk = 1u + kk_rng_below(&ctx->rng, max_chunk);
                if (chunk > room) {
                    chunk = room;
                }
                if (chunk > 0) {
                    memcpy(ctx->input_buf + len, ctx->input_buf + start, chunk);
                    len += chunk;
                }
            }
        } else if (kind == 4) {
            size_t src = kk_rng_below(&ctx->rng, kk_corpus_count);
            size_t src_len = kk_corpus[src].len;
            if (src_len > 0 && len > 0) {
                size_t src_off = kk_rng_below(&ctx->rng, src_len);
                size_t dst_off = kk_rng_below(&ctx->rng, len);
                size_t avail_src = src_len - src_off;
                size_t avail_dst = len - dst_off;
                size_t n = avail_src < avail_dst ? avail_src : avail_dst;
                if (n > 64) {
                    n = 64;
                }
                if (n > 0) {
                    memcpy(ctx->input_buf + dst_off, kk_corpus[src].data + src_off, n);
                }
            }
        } else {
            if (len < KK_MAX_INPUT) {
                size_t add = 1u + kk_rng_below(&ctx->rng, 4u);
                size_t i;
                for (i = 0; i < add && len < KK_MAX_INPUT; i++) {
                    ctx->input_buf[len++] = interesting[kk_rng_below(&ctx->rng, sizeof(interesting))];
                }
            }
        }
    }
    ctx->input_len = len;
}

/* ------------------------------------------------------------------------- */
/* Memory & diagnostics callbacks                                            */
/* ------------------------------------------------------------------------- */

static int kk_memory_valid(KkHarnessCtx *ctx) {
    const char *sym = ctx->symbol;
    if (strcmp(sym, "kk_bytes_free") == 0) {
        KkBytes b = kk_sqlite_runtime_version();
        if (!kk_bytes_struct_ok(b)) {
            kk_fail(ctx, "bytes_free_live_struct_invalid", ctx->input_buf, ctx->input_len);
            return 1;
        }
        kk_bytes_free(b);
        memset(&b, 0, sizeof(b));
        kk_bytes_free(b);
        return 0;
    }
    if (strcmp(sym, "kk_sqlite_runtime_version") == 0) {
        KkBytes b = kk_sqlite_runtime_version();
        int ok = kk_bytes_struct_ok(b) && b.len > 0;
        size_t i;
        if (ok) {
            for (i = 0; i < b.len; i++) {
                if (b.ptr[i] < 0x20 || b.ptr[i] > 0x7e) {
                    ok = 0;
                    break;
                }
            }
        }
        kk_bytes_free(b);
        if (!ok) {
            kk_fail(ctx, "sqlite_version_nonprintable_or_empty", ctx->input_buf, ctx->input_len);
            return 1;
        }
        return 0;
    }
    if (strcmp(sym, "kk_compose_bopomofo_keys") == 0) {
        KkBytes b = kk_compose_bopomofo_keys((const uint8_t *)"Standard", 8,
                                             ctx->input_buf, ctx->input_len);
        return kk_expect_bytes_struct(ctx, b, "compose_valid_bytes_struct") ? 0 : 1;
    }
    kk_fail(ctx, "memory_valid_unhandled_symbol", ctx->input_buf, ctx->input_len);
    return 1;
}

static int kk_memory_malformed(KkHarnessCtx *ctx) {
    const char *sym = ctx->symbol;
    if (strcmp(sym, "kk_bytes_free") == 0) {
        uint8_t stack_byte = 1;
        KkBytes z;
        KkBytes invalid;
        KkBytes live;
        KkBytes copy;
        memset(&z, 0, sizeof(z));
        kk_bytes_free(z);
        memset(&invalid, 0, sizeof(invalid));
        invalid.ptr = NULL;
        invalid.len = 10;
        invalid.cap = 20;
        kk_bytes_free(invalid);
        invalid.ptr = &stack_byte;
        invalid.len = 10;
        invalid.cap = 1;
        kk_bytes_free(invalid);
        invalid.ptr = &stack_byte;
        invalid.len = 1;
        invalid.cap = KK_LEN_ISIZE_MAX_PLUS_1;
        kk_bytes_free(invalid);
        live = kk_sqlite_runtime_version();
        copy = live;
        kk_bytes_free(live);
        kk_bytes_free(copy);
        return 0;
    }
    if (strcmp(sym, "kk_sqlite_runtime_version") == 0) {
        KkBytes a = kk_sqlite_runtime_version();
        KkBytes b = kk_sqlite_runtime_version();
        int ok = kk_bytes_struct_ok(a) && kk_bytes_struct_ok(b) && a.len > 0 && b.len > 0;
        kk_bytes_free(a);
        kk_bytes_free(b);
        if (!ok) {
            kk_fail(ctx, "sqlite_version_repeated_bytes_invalid", ctx->input_buf, ctx->input_len);
            return 1;
        }
        return 0;
    }
    if (strcmp(sym, "kk_compose_bopomofo_keys") == 0) {
        KkBytes b;
        b = kk_compose_bopomofo_keys(NULL, 16, (const uint8_t *)"su3", 3);
        if (!kk_expect_bytes_struct(ctx, b, "compose_null_layout")) {
            return 1;
        }
        b = kk_compose_bopomofo_keys(NULL, KK_LEN_SIZE_MAX, NULL, KK_LEN_SIZE_MAX);
        if (!kk_expect_empty(ctx, b, "compose_null_huge_lengths")) {
            return 1;
        }
        b = kk_compose_bopomofo_keys(NULL, KK_LEN_ISIZE_MAX, NULL, KK_LEN_ISIZE_MAX);
        if (!kk_expect_empty(ctx, b, "compose_null_isize_max")) {
            return 1;
        }
        b = kk_compose_bopomofo_keys(NULL, KK_LEN_ISIZE_MAX_PLUS_1, NULL, KK_LEN_ISIZE_MAX_PLUS_1);
        if (!kk_expect_empty(ctx, b, "compose_null_isize_max_plus_one")) {
            return 1;
        }
        b = kk_compose_bopomofo_keys((const uint8_t *)"Standard", 8,
                                     kk_bytes_invalid_ff, sizeof(kk_bytes_invalid_ff));
        if (!kk_expect_empty(ctx, b, "compose_invalid_keys_utf8")) {
            return 1;
        }
        b = kk_compose_bopomofo_keys(kk_bytes_invalid_ff, sizeof(kk_bytes_invalid_ff),
                                     (const uint8_t *)"su3", 3);
        if (!kk_expect_bytes_struct(ctx, b, "compose_invalid_layout_utf8")) {
            return 1;
        }
        b = kk_compose_bopomofo_keys((const uint8_t *)"Standard", 8,
                                     kk_len_isize_max_plus_1_bytes, 0);
        if (!kk_expect_empty(ctx, b, "compose_nonnull_zero_len_keys")) {
            return 1;
        }
        b = kk_compose_bopomofo_keys((const uint8_t *)"Standard", 0,
                                     (const uint8_t *)"su3", 3);
        if (!kk_expect_bytes_struct(ctx, b, "compose_nonnull_zero_len_layout")) {
            return 1;
        }
        b = kk_compose_bopomofo_keys(ctx->input_buf, ctx->input_len, ctx->input_buf, ctx->input_len);
        return kk_expect_bytes_struct(ctx, b, "compose_malformed_generated") ? 0 : 1;
    }
    kk_fail(ctx, "memory_malformed_unhandled_symbol", ctx->input_buf, ctx->input_len);
    return 1;
}

/* ------------------------------------------------------------------------- */
/* Runtime callbacks                                                         */
/* ------------------------------------------------------------------------- */

static int kk_runtime_create_temp(KkHarnessCtx *ctx, const char *data_dir,
                                  const char *user_dir, const char *locale,
                                  KkRuntime **out_rt, KkBytes *out_err,
                                  const char *case_name) {
    memset(out_err, 0, sizeof(*out_err));
    *out_rt = kk_runtime_create((const uint8_t *)data_dir, strlen(data_dir),
                                (const uint8_t *)user_dir, strlen(user_dir),
                                (const uint8_t *)locale, strlen(locale), out_err);
    if (*out_rt == NULL) {
        kk_fail(ctx, case_name, out_err->ptr, out_err->len);
        kk_bytes_free(*out_err);
        return 0;
    }
    if (!kk_bytes_struct_ok(*out_err)) {
        kk_fail(ctx, case_name, out_err->ptr, out_err->len);
        kk_bytes_free(*out_err);
        kk_runtime_destroy(*out_rt);
        *out_rt = NULL;
        return 0;
    }
    kk_bytes_free(*out_err);
    memset(out_err, 0, sizeof(*out_err));
    return 1;
}

static int kk_runtime_valid(KkHarnessCtx *ctx) {
    const char *sym = ctx->symbol;
    KkRuntime *rt = ctx->rt;
    if (strcmp(sym, "kk_runtime_create") == 0) {
        KkRuntime *fresh = NULL;
        KkBytes err;
        if (!kk_runtime_create_temp(ctx, ctx->data_dir, ctx->scratch_user_dir, "zh_HK",
                                    &fresh, &err, "runtime_create_valid_failed")) {
            return 1;
        }
        if (err.len != 0 || err.ptr != NULL) {
            kk_fail(ctx, "runtime_create_success_touched_out_err", err.ptr, err.len);
            kk_bytes_free(err);
            kk_runtime_destroy(fresh);
            return 1;
        }
        kk_runtime_destroy(fresh);
        return 0;
    }
    if (strcmp(sym, "kk_runtime_destroy") == 0) {
        KkRuntime *fresh = NULL;
        KkBytes err;
        if (!kk_runtime_create_temp(ctx, ctx->data_dir, ctx->scratch_user_dir, "zh_HK",
                                    &fresh, &err, "runtime_destroy_setup_create_failed")) {
            return 1;
        }
        kk_runtime_destroy(fresh);
        kk_runtime_destroy(NULL);
        return 0;
    }
    if (strcmp(sym, "kk_runtime_database_version") == 0) {
        return kk_expect_nonempty(ctx, kk_runtime_database_version(rt), "database_version_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_is_mmap_active") == 0) {
        int32_t v = kk_runtime_is_mmap_active(rt);
        KK_CHECK(ctx, v == 0 || v == 1, "is_mmap_active_out_of_range");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_unigram_count") == 0) {
        (void)kk_runtime_unigram_count(rt);
        return 0;
    }
    if (strcmp(sym, "kk_runtime_bigram_count") == 0) {
        (void)kk_runtime_bigram_count(rt);
        return 0;
    }
    if (strcmp(sym, "kk_runtime_check_reload") == 0) {
        int32_t v = kk_runtime_check_reload(rt, 2, 0);
        KK_CHECK(ctx, v == 0 || v == 1, "check_reload_out_of_range");
        v = kk_runtime_check_reload(rt, 0, 0);
        KK_CHECK(ctx, v == 0 || v == 1, "check_reload_throttled_out_of_range");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_get_appearance") == 0) {
        return kk_expect_nonempty(ctx, kk_runtime_get_appearance(rt), "get_appearance_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_available_ims") == 0) {
        return kk_expect_nonempty(ctx, kk_runtime_available_ims(rt), "available_ims_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_primary_im") == 0) {
        return kk_expect_nonempty(ctx, kk_runtime_primary_im(rt), "primary_im_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_primary_im_localized") == 0) {
        return kk_expect_nonempty(ctx, kk_runtime_primary_im_localized(rt),
                                  "primary_im_localized_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_set_primary_im") == 0) {
        KkBytes current = kk_runtime_primary_im(rt);
        int32_t ok;
        if (!kk_bytes_struct_ok(current) || current.len == 0) {
            kk_fail(ctx, "set_primary_im_no_current_id", current.ptr, current.len);
            kk_bytes_free(current);
            return 1;
        }
        ok = kk_runtime_set_primary_im(rt, current.ptr, current.len);
        kk_bytes_free(current);
        KK_CHECK(ctx, ok != 0, "set_primary_im_current_rejected");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_cycle_next_im") == 0) {
        return kk_expect_nonempty(ctx, kk_runtime_cycle_next_im(rt), "cycle_next_im_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_is_sc_enabled") == 0) {
        int32_t v = kk_runtime_is_sc_enabled(rt);
        KK_CHECK(ctx, v == 0 || v == 1, "is_sc_enabled_out_of_range");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_toggle_sc") == 0) {
        int32_t v = kk_runtime_toggle_sc(rt);
        KK_CHECK(ctx, v == 0 || v == 1, "toggle_sc_out_of_range");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_set_sc_enabled") == 0) {
        int32_t on = kk_runtime_set_sc_enabled(rt, 1);
        int32_t state_on = kk_runtime_is_sc_enabled(rt);
        int32_t off_value = kk_runtime_set_sc_enabled(rt, 0);
        int32_t state_off = kk_runtime_is_sc_enabled(rt);
        (void)off_value;
        KK_CHECK(ctx, on == 1 && state_on == 1 && state_off == 0,
                 "set_sc_enabled_state_transition");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_active_reverse_lookup") == 0) {
        return kk_expect_bytes_struct(ctx, kk_runtime_active_reverse_lookup(rt),
                                      "active_reverse_lookup_bytes") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_set_reverse_lookup") == 0) {
        const char *id = "ReverseLookup-Mandarin-bpmf-cin";
        int32_t ok = kk_runtime_set_reverse_lookup(rt, (const uint8_t *)id, strlen(id));
        KK_CHECK(ctx, ok != 0, "set_reverse_lookup_known_id_rejected");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_symbol_categories") == 0) {
        return kk_expect_nonempty(ctx, kk_runtime_symbol_categories(rt),
                                  "symbol_categories_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_convert_output_filters") == 0) {
        KkBytes b = kk_runtime_convert_output_filters(rt, ctx->input_buf, ctx->input_len);
        return kk_expect_bytes_struct(ctx, b, "convert_output_filters_valid") ? 0 : 1;
    }
    kk_fail(ctx, "runtime_valid_unhandled_symbol", ctx->input_buf, ctx->input_len);
    return 1;
}

static int kk_runtime_malformed(KkHarnessCtx *ctx) {
    const char *sym = ctx->symbol;
    KkRuntime *rt = ctx->rt;
    if (strcmp(sym, "kk_runtime_create") == 0) {
        char bad_data[KK_MAX_PATH];
        KkBytes err;
        KkRuntime *rt_bad;
        if (!kk_pathf(bad_data, sizeof(bad_data), "%s/no_such_data_dir", ctx->work_dir)) {
            kk_fail(ctx, "runtime_create_bad_path_overflow", ctx->input_buf, ctx->input_len);
            return 1;
        }
        memset(&err, 0, sizeof(err));
        rt_bad = kk_runtime_create((const uint8_t *)bad_data, strlen(bad_data),
                                   (const uint8_t *)ctx->scratch_user_dir,
                                   strlen(ctx->scratch_user_dir),
                                   (const uint8_t *)"zh_HK", 5, &err);
        KK_CHECK(ctx, rt_bad == NULL, "runtime_create_invalid_data_dir_succeeded");
        KK_CHECK(ctx, kk_bytes_struct_ok(err) && err.len > 0, "runtime_create_error_empty");
        kk_bytes_free(err);

        memset(&err, 0, sizeof(err));
        rt_bad = kk_runtime_create((const uint8_t *)bad_data, strlen(bad_data),
                                   (const uint8_t *)ctx->scratch_user_dir,
                                   strlen(ctx->scratch_user_dir),
                                   (const uint8_t *)"zh_HK", 5, NULL);
        KK_CHECK(ctx, rt_bad == NULL, "runtime_create_null_err_succeeded");

        rt_bad = kk_runtime_create(NULL, KK_LEN_SIZE_MAX,
                                   (const uint8_t *)ctx->scratch_user_dir,
                                   strlen(ctx->scratch_user_dir),
                                   NULL, KK_LEN_ISIZE_MAX_PLUS_1, NULL);
        if (rt_bad != NULL) {
            kk_runtime_destroy(rt_bad);
        }
        rt_bad = kk_runtime_create(kk_bytes_invalid_ff, sizeof(kk_bytes_invalid_ff),
                                   (const uint8_t *)ctx->scratch_user_dir,
                                   strlen(ctx->scratch_user_dir),
                                   kk_bytes_invalid_ff, sizeof(kk_bytes_invalid_ff), NULL);
        if (rt_bad != NULL) {
            kk_runtime_destroy(rt_bad);
        }
        return 0;
    }
    if (strcmp(sym, "kk_runtime_destroy") == 0) {
        kk_runtime_destroy(NULL);
        kk_runtime_destroy(NULL);
        return 0;
    }
    if (strcmp(sym, "kk_runtime_database_version") == 0) {
        return kk_expect_empty(ctx, kk_runtime_database_version(NULL),
                               "database_version_null_not_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_is_mmap_active") == 0) {
        KK_CHECK(ctx, kk_runtime_is_mmap_active(NULL) == 0, "is_mmap_active_null_nonzero");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_unigram_count") == 0) {
        KK_CHECK(ctx, kk_runtime_unigram_count(NULL) == 0, "unigram_count_null_nonzero");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_bigram_count") == 0) {
        KK_CHECK(ctx, kk_runtime_bigram_count(NULL) == 0, "bigram_count_null_nonzero");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_check_reload") == 0) {
        int32_t v;
        KK_CHECK(ctx, kk_runtime_check_reload(NULL, 1, 1) == 0, "check_reload_null_nonzero");
        v = kk_runtime_check_reload(rt, INT32_MIN, INT32_MAX);
        KK_CHECK(ctx, v == 0 || v == 1, "check_reload_extreme_out_of_range");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_get_appearance") == 0) {
        return kk_expect_empty(ctx, kk_runtime_get_appearance(NULL),
                               "get_appearance_null_not_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_available_ims") == 0) {
        return kk_expect_empty(ctx, kk_runtime_available_ims(NULL),
                               "available_ims_null_not_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_primary_im") == 0) {
        return kk_expect_empty(ctx, kk_runtime_primary_im(NULL),
                               "primary_im_null_not_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_primary_im_localized") == 0) {
        return kk_expect_empty(ctx, kk_runtime_primary_im_localized(NULL),
                               "primary_im_localized_null_not_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_set_primary_im") == 0) {
        KK_CHECK(ctx, kk_runtime_set_primary_im(NULL, (const uint8_t *)"SmartCantonese", 14) == 0,
                 "set_primary_im_null_nonzero");
        KK_CHECK(ctx, kk_runtime_set_primary_im(rt, NULL, KK_LEN_SIZE_MAX) == 0,
                 "set_primary_im_null_huge_nonzero");
        KK_CHECK(ctx, kk_runtime_set_primary_im(rt, kk_bytes_invalid_ff,
                                                sizeof(kk_bytes_invalid_ff)) == 0,
                 "set_primary_im_invalid_utf8_nonzero");
        KK_CHECK(ctx, kk_runtime_set_primary_im(rt, (const uint8_t *)"NoSuchIM_xyz",
                                                (size_t)12) == 0,
                 "set_primary_im_unknown_nonzero");
        (void)kk_runtime_set_primary_im(rt, ctx->input_buf, ctx->input_len);
        return 0;
    }
    if (strcmp(sym, "kk_runtime_cycle_next_im") == 0) {
        return kk_expect_empty(ctx, kk_runtime_cycle_next_im(NULL),
                               "cycle_next_im_null_not_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_is_sc_enabled") == 0) {
        KK_CHECK(ctx, kk_runtime_is_sc_enabled(NULL) == 0, "is_sc_enabled_null_nonzero");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_toggle_sc") == 0) {
        KK_CHECK(ctx, kk_runtime_toggle_sc(NULL) == 0, "toggle_sc_null_nonzero");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_set_sc_enabled") == 0) {
        KK_CHECK(ctx, kk_runtime_set_sc_enabled(NULL, 1) == 0, "set_sc_enabled_null_nonzero");
        KK_CHECK(ctx, kk_runtime_set_sc_enabled(NULL, 0) == 0, "set_sc_enabled_null_zero_nonzero");
        (void)kk_runtime_set_sc_enabled(NULL, INT32_MIN);
        return 0;
    }
    if (strcmp(sym, "kk_runtime_active_reverse_lookup") == 0) {
        return kk_expect_empty(ctx, kk_runtime_active_reverse_lookup(NULL),
                               "active_reverse_lookup_null_not_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_set_reverse_lookup") == 0) {
        int32_t v;
        KK_CHECK(ctx, kk_runtime_set_reverse_lookup(NULL, (const uint8_t *)"x", 1) == 0,
                 "set_reverse_lookup_null_nonzero");
        v = kk_runtime_set_reverse_lookup(rt, NULL, KK_LEN_SIZE_MAX);
        KK_CHECK(ctx, v == 0 || v == 1, "set_reverse_lookup_null_huge_out_of_range");
        v = kk_runtime_set_reverse_lookup(rt, kk_bytes_invalid_ff,
                                          sizeof(kk_bytes_invalid_ff));
        KK_CHECK(ctx, v == 0 || v == 1, "set_reverse_lookup_invalid_out_of_range");
        v = kk_runtime_set_reverse_lookup(rt, ctx->input_buf, ctx->input_len);
        KK_CHECK(ctx, v == 0 || v == 1, "set_reverse_lookup_generated_out_of_range");
        return 0;
    }
    if (strcmp(sym, "kk_runtime_symbol_categories") == 0) {
        return kk_expect_empty(ctx, kk_runtime_symbol_categories(NULL),
                               "symbol_categories_null_not_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_runtime_convert_output_filters") == 0) {
        KkBytes b;
        b = kk_runtime_convert_output_filters(NULL, (const uint8_t *)"abc", 3);
        if (!kk_expect_empty(ctx, b, "convert_output_filters_null_rt_not_empty")) {
            return 1;
        }
        b = kk_runtime_convert_output_filters(rt, NULL, KK_LEN_SIZE_MAX);
        if (!kk_expect_empty(ctx, b, "convert_output_filters_null_huge_not_empty")) {
            return 1;
        }
        b = kk_runtime_convert_output_filters(rt, kk_bytes_invalid_ff,
                                              sizeof(kk_bytes_invalid_ff));
        if (!kk_expect_empty(ctx, b, "convert_output_filters_invalid_utf8_not_empty")) {
            return 1;
        }
        b = kk_runtime_convert_output_filters(rt, ctx->input_buf, ctx->input_len);
        return kk_expect_bytes_struct(ctx, b, "convert_output_filters_malformed") ? 0 : 1;
    }
    kk_fail(ctx, "runtime_malformed_unhandled_symbol", ctx->input_buf, ctx->input_len);
    return 1;
}

/* ------------------------------------------------------------------------- */
/* Session callbacks                                                         */
/* ------------------------------------------------------------------------- */

static int kk_session_valid(KkHarnessCtx *ctx) {
    const char *sym = ctx->symbol;
    KkSession *s = ctx->session;
    KkRuntime *rt = ctx->rt;
    KkBytes b;
    if (strcmp(sym, "kk_session_create") == 0) {
        KkSession *ep = kk_session_create();
        KK_CHECK(ctx, ep != NULL, "session_create_null");
        kk_session_destroy(ep);
        return 0;
    }
    if (strcmp(sym, "kk_session_destroy") == 0) {
        KkSession *ep = kk_session_create();
        KK_CHECK(ctx, ep != NULL, "session_destroy_setup_null");
        kk_session_destroy(ep);
        kk_session_destroy(NULL);
        return 0;
    }
    if (strcmp(sym, "kk_session_activate") == 0) {
        KkSession *ep = kk_session_create();
        KK_CHECK(ctx, ep != NULL, "session_activate_setup_null");
        kk_session_activate(ep, rt);
        kk_session_deactivate(ep, rt);
        kk_session_destroy(ep);
        return 0;
    }
    if (strcmp(sym, "kk_session_deactivate") == 0) {
        KkSession *ep = kk_session_create();
        KK_CHECK(ctx, ep != NULL, "session_deactivate_setup_null");
        kk_session_activate(ep, rt);
        kk_session_deactivate(ep, rt);
        kk_session_destroy(ep);
        return 0;
    }
    if (strcmp(sym, "kk_session_clear") == 0) {
        kk_session_clear(s);
        KK_CHECK(ctx, kk_session_is_composing(s) == 0, "session_clear_still_composing");
        return 0;
    }
    if (strcmp(sym, "kk_session_is_composing") == 0) {
        int32_t v = kk_session_is_composing(s);
        KK_CHECK(ctx, v == 0 || v == 1, "session_is_composing_out_of_range");
        return 0;
    }
    if (strcmp(sym, "kk_session_is_candidate_visible") == 0) {
        int32_t v = kk_session_is_candidate_visible(s);
        KK_CHECK(ctx, v == 0 || v == 1, "session_is_candidate_visible_out_of_range");
        return 0;
    }
    if (strcmp(sym, "kk_session_residue_text") == 0) {
        b = kk_session_residue_text(s, rt);
        return kk_expect_bytes_struct(ctx, b, "session_residue_text_valid") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_shift_toggle_raw_text") == 0) {
        b = kk_session_shift_toggle_raw_text(s, rt);
        return kk_expect_bytes_struct(ctx, b, "session_shift_toggle_raw_text_valid") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_test_key") == 0) {
        int32_t v = kk_session_test_key(s, rt, 'a', 0);
        KK_CHECK(ctx, v == 0 || v == 1, "session_test_key_out_of_range");
        kk_session_clear(s);
        return 0;
    }
    if (strcmp(sym, "kk_session_note_passthrough_key") == 0) {
        kk_session_note_passthrough_key(s, KK_KEY_BACKSPACE, 0);
        return 0;
    }
    if (strcmp(sym, "kk_session_dismiss_associated_if_any") == 0) {
        b = kk_session_dismiss_associated_if_any(s, rt);
        return kk_expect_bytes_struct(ctx, b, "session_dismiss_bytes_struct") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_handle_key") == 0) {
        b = kk_session_handle_key(s, rt, 0, KK_MOD_DIRECT_TEXT, ctx->input_buf, ctx->input_len);
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_handle_key_direct_snapshot") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_highlight_candidate") == 0) {
        b = kk_session_highlight_candidate(s, rt, 0);
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_highlight_candidate_snapshot") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_select_candidate") == 0) {
        b = kk_session_select_candidate(s, rt, 0);
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_select_candidate_snapshot") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_change_page") == 0) {
        b = kk_session_change_page(s, rt, 1);
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_change_page_snapshot") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_cancel_candidates") == 0) {
        b = kk_session_cancel_candidates(s, rt);
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_cancel_candidates_snapshot") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_commit_direct") == 0) {
        b = kk_session_commit_direct(s, rt, ctx->input_buf, ctx->input_len);
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_commit_direct_snapshot") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_repeat_last_commit") == 0) {
        b = kk_session_repeat_last_commit(s, rt);
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_repeat_last_commit_snapshot") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_snapshot") == 0) {
        b = kk_session_snapshot(s, rt, 1);
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_snapshot_valid") ? 0 : 1;
    }
    kk_fail(ctx, "session_valid_unhandled_symbol", ctx->input_buf, ctx->input_len);
    return 1;
}

static int kk_session_malformed(KkHarnessCtx *ctx) {
    const char *sym = ctx->symbol;
    KkSession *s = ctx->session;
    KkRuntime *rt = ctx->rt;
    KkBytes b;
    if (strcmp(sym, "kk_session_create") == 0) {
        KkSession *a = kk_session_create();
        KkSession *b2 = kk_session_create();
        KK_CHECK(ctx, a != NULL && b2 != NULL, "session_create_repeated_null");
        kk_session_destroy(a);
        kk_session_destroy(b2);
        return 0;
    }
    if (strcmp(sym, "kk_session_destroy") == 0) {
        kk_session_destroy(NULL);
        kk_session_destroy(NULL);
        return 0;
    }
    if (strcmp(sym, "kk_session_activate") == 0) {
        KkSession *ep = kk_session_create();
        KK_CHECK(ctx, ep != NULL, "session_activate_malformed_setup_null");
        kk_session_activate(NULL, rt);
        kk_session_activate(ep, NULL);
        kk_session_activate(NULL, NULL);
        kk_session_deactivate(ep, NULL);
        kk_session_destroy(ep);
        return 0;
    }
    if (strcmp(sym, "kk_session_deactivate") == 0) {
        KkSession *ep = kk_session_create();
        KK_CHECK(ctx, ep != NULL, "session_deactivate_malformed_setup_null");
        kk_session_activate(ep, rt);
        kk_session_deactivate(NULL, rt);
        kk_session_deactivate(ep, NULL);
        kk_session_deactivate(NULL, NULL);
        kk_session_destroy(ep);
        return 0;
    }
    if (strcmp(sym, "kk_session_clear") == 0) {
        kk_session_clear(NULL);
        return 0;
    }
    if (strcmp(sym, "kk_session_is_composing") == 0) {
        KK_CHECK(ctx, kk_session_is_composing(NULL) == 0, "session_is_composing_null_nonzero");
        return 0;
    }
    if (strcmp(sym, "kk_session_is_candidate_visible") == 0) {
        KK_CHECK(ctx, kk_session_is_candidate_visible(NULL) == 0,
                 "session_is_candidate_visible_null_nonzero");
        return 0;
    }
    if (strcmp(sym, "kk_session_residue_text") == 0) {
        b = kk_session_residue_text(NULL, rt);
        if (!kk_expect_empty(ctx, b, "session_residue_text_null_s")) {
            return 1;
        }
        b = kk_session_residue_text(s, NULL);
        return kk_expect_empty(ctx, b, "session_residue_text_null_rt") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_shift_toggle_raw_text") == 0) {
        b = kk_session_shift_toggle_raw_text(NULL, rt);
        if (!kk_expect_empty(ctx, b, "session_shift_toggle_null_s")) {
            return 1;
        }
        b = kk_session_shift_toggle_raw_text(s, NULL);
        return kk_expect_empty(ctx, b, "session_shift_toggle_null_rt") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_test_key") == 0) {
        int32_t v;
        KK_CHECK(ctx, kk_session_test_key(NULL, rt, 'a', 0) == 0,
                 "session_test_key_null_s_nonzero");
        KK_CHECK(ctx, kk_session_test_key(s, NULL, 'a', 0) == 0,
                 "session_test_key_null_rt_nonzero");
        v = kk_session_test_key(s, rt, 0xFFFFFFFFu, 0xFFFFFFFFu);
        KK_CHECK(ctx, v == 0 || v == 1, "session_test_key_extreme_out_of_range");
        kk_session_clear(s);
        return 0;
    }
    if (strcmp(sym, "kk_session_note_passthrough_key") == 0) {
        kk_session_note_passthrough_key(NULL, 0xFFFFFFFFu, 0xFFFFFFFFu);
        kk_session_note_passthrough_key(s, 0xFFFFFFFFu, 0xFFFFFFFFu);
        kk_session_clear(s);
        return 0;
    }
    if (strcmp(sym, "kk_session_dismiss_associated_if_any") == 0) {
        b = kk_session_dismiss_associated_if_any(NULL, rt);
        if (!kk_expect_empty(ctx, b, "session_dismiss_null_s")) {
            return 1;
        }
        b = kk_session_dismiss_associated_if_any(s, NULL);
        return kk_expect_empty(ctx, b, "session_dismiss_null_rt") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_handle_key") == 0) {
        b = kk_session_handle_key(NULL, rt, 0, KK_MOD_DIRECT_TEXT,
                                  (const uint8_t *)"a", 1);
        if (!kk_expect_empty(ctx, b, "session_handle_key_null_s")) {
            return 1;
        }
        b = kk_session_handle_key(s, NULL, 0, KK_MOD_DIRECT_TEXT,
                                  (const uint8_t *)"a", 1);
        if (!kk_expect_empty(ctx, b, "session_handle_key_null_rt")) {
            return 1;
        }
        b = kk_session_handle_key(s, rt, 0, KK_MOD_DIRECT_TEXT, NULL, KK_LEN_SIZE_MAX);
        if (!kk_expect_nonempty(ctx, b, "session_handle_key_null_huge")) {
            return 1;
        }
        b = kk_session_handle_key(s, rt, 0, KK_MOD_DIRECT_TEXT, NULL,
                                  KK_LEN_ISIZE_MAX_PLUS_1);
        if (!kk_expect_nonempty(ctx, b, "session_handle_key_null_isize")) {
            return 1;
        }
        b = kk_session_handle_key(s, rt, 0, KK_MOD_DIRECT_TEXT, kk_bytes_invalid_ff,
                                  sizeof(kk_bytes_invalid_ff));
        if (!kk_expect_nonempty(ctx, b, "session_handle_key_invalid_utf8")) {
            return 1;
        }
        b = kk_session_handle_key(s, rt, 0xFFFFFFFFu, 0xFFFFFFFFu, ctx->input_buf,
                                  ctx->input_len);
        kk_session_clear(s);
        return kk_expect_bytes_struct(ctx, b, "session_handle_key_extreme") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_highlight_candidate") == 0) {
        b = kk_session_highlight_candidate(NULL, rt, 0);
        if (!kk_expect_empty(ctx, b, "session_highlight_null_s")) {
            return 1;
        }
        b = kk_session_highlight_candidate(s, NULL, 0);
        if (!kk_expect_empty(ctx, b, "session_highlight_null_rt")) {
            return 1;
        }
        b = kk_session_highlight_candidate(s, rt, KK_LEN_SIZE_MAX);
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_highlight_extreme_index") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_select_candidate") == 0) {
        b = kk_session_select_candidate(NULL, rt, 0);
        if (!kk_expect_empty(ctx, b, "session_select_null_s")) {
            return 1;
        }
        b = kk_session_select_candidate(s, NULL, 0);
        if (!kk_expect_empty(ctx, b, "session_select_null_rt")) {
            return 1;
        }
        b = kk_session_select_candidate(s, rt, KK_LEN_SIZE_MAX);
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_select_extreme_index") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_change_page") == 0) {
        b = kk_session_change_page(NULL, rt, 1);
        if (!kk_expect_empty(ctx, b, "session_change_page_null_s")) {
            return 1;
        }
        b = kk_session_change_page(s, NULL, 1);
        if (!kk_expect_empty(ctx, b, "session_change_page_null_rt")) {
            return 1;
        }
        b = kk_session_change_page(s, rt, INT32_MIN);
        if (!kk_expect_nonempty(ctx, b, "session_change_page_int_min")) {
            return 1;
        }
        b = kk_session_change_page(s, rt, INT32_MAX);
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_change_page_int_max") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_cancel_candidates") == 0) {
        b = kk_session_cancel_candidates(NULL, rt);
        if (!kk_expect_empty(ctx, b, "session_cancel_null_s")) {
            return 1;
        }
        b = kk_session_cancel_candidates(s, NULL);
        return kk_expect_empty(ctx, b, "session_cancel_null_rt") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_commit_direct") == 0) {
        b = kk_session_commit_direct(NULL, rt, (const uint8_t *)"a", 1);
        if (!kk_expect_empty(ctx, b, "session_commit_direct_null_s")) {
            return 1;
        }
        b = kk_session_commit_direct(s, NULL, (const uint8_t *)"a", 1);
        if (!kk_expect_empty(ctx, b, "session_commit_direct_null_rt")) {
            return 1;
        }
        b = kk_session_commit_direct(s, rt, NULL, KK_LEN_SIZE_MAX);
        if (!kk_expect_nonempty(ctx, b, "session_commit_direct_null_huge")) {
            return 1;
        }
        b = kk_session_commit_direct(s, rt, kk_bytes_invalid_ff, sizeof(kk_bytes_invalid_ff));
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_commit_direct_invalid_utf8") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_repeat_last_commit") == 0) {
        b = kk_session_repeat_last_commit(NULL, rt);
        if (!kk_expect_empty(ctx, b, "session_repeat_null_s")) {
            return 1;
        }
        b = kk_session_repeat_last_commit(s, NULL);
        return kk_expect_empty(ctx, b, "session_repeat_null_rt") ? 0 : 1;
    }
    if (strcmp(sym, "kk_session_snapshot") == 0) {
        b = kk_session_snapshot(NULL, rt, 1);
        if (!kk_expect_empty(ctx, b, "session_snapshot_null_s")) {
            return 1;
        }
        b = kk_session_snapshot(s, NULL, 1);
        if (!kk_expect_empty(ctx, b, "session_snapshot_null_rt")) {
            return 1;
        }
        b = kk_session_snapshot(s, rt, INT32_MIN);
        kk_session_clear(s);
        return kk_expect_nonempty(ctx, b, "session_snapshot_handled_extreme") ? 0 : 1;
    }
    kk_fail(ctx, "session_malformed_unhandled_symbol", ctx->input_buf, ctx->input_len);
    return 1;
}

/* ------------------------------------------------------------------------- */
/* Phrase/exclusion callbacks                                                */
/* ------------------------------------------------------------------------- */

static const char kk_phrase_text[] = "測試";
static const char kk_phrase_reading[] = "newyale:caak,si";

static int kk_phrase_seed_db(KkHarnessCtx *ctx, const char *case_name) {
    int32_t rc = kk_phrase_add_or_update((const uint8_t *)ctx->phrase_db,
                                         strlen(ctx->phrase_db),
                                         (const uint8_t *)kk_phrase_text,
                                         strlen(kk_phrase_text),
                                         (const uint8_t *)kk_phrase_reading,
                                         strlen(kk_phrase_reading));
    if (rc == 0) {
        kk_fail(ctx, case_name, ctx->input_buf, ctx->input_len);
        return 0;
    }
    return 1;
}

static int kk_phrase_seed_exclusion(KkHarnessCtx *ctx, const char *case_name) {
    int32_t rc = kk_phrase_add_exclusion((const uint8_t *)ctx->phrase_db,
                                         strlen(ctx->phrase_db),
                                         (const uint8_t *)kk_phrase_text,
                                         strlen(kk_phrase_text),
                                         (const uint8_t *)kk_phrase_reading,
                                         strlen(kk_phrase_reading));
    if (rc == 0) {
        kk_fail(ctx, case_name, ctx->input_buf, ctx->input_len);
        return 0;
    }
    return 1;
}

static int kk_phrase_valid(KkHarnessCtx *ctx) {
    const char *sym = ctx->symbol;
    const uint8_t *db = (const uint8_t *)ctx->phrase_db;
    size_t db_len = strlen(ctx->phrase_db);
    const uint8_t *sys = (const uint8_t *)ctx->sys_db;
    size_t sys_len = strlen(ctx->sys_db);
    KkBytes b;
    int32_t rc;
    if (strcmp(sym, "kk_phrase_get_count") == 0) {
        if (!kk_phrase_seed_db(ctx, "phrase_get_count_seed_failed")) {
            return 1;
        }
        rc = kk_phrase_get_count(db, db_len);
        KK_CHECK(ctx, rc >= 1, "phrase_get_count_not_positive");
        return 0;
    }
    if (strcmp(sym, "kk_phrase_get_row") == 0) {
        if (!kk_phrase_seed_db(ctx, "phrase_get_row_seed_failed")) {
            return 1;
        }
        b = kk_phrase_get_row(db, db_len, 0);
        return kk_expect_nonempty(ctx, b, "phrase_get_row_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_phrase_get_all") == 0) {
        if (!kk_phrase_seed_db(ctx, "phrase_get_all_seed_failed")) {
            return 1;
        }
        b = kk_phrase_get_all(db, db_len);
        KK_CHECK(ctx, kk_bytes_struct_ok(b) && b.len > 4, "phrase_get_all_not_encoded_rows");
        kk_bytes_free(b);
        return 0;
    }
    if (strcmp(sym, "kk_phrase_get_readings_for_char") == 0) {
        b = kk_phrase_get_readings_for_char(sys, sys_len,
                                            (const uint8_t *)"中", strlen("中"));
        if (!kk_expect_nonempty(ctx, b, "phrase_get_readings_known_char_empty")) {
            return 1;
        }
        b = kk_phrase_get_readings_for_char(sys, sys_len, ctx->input_buf, ctx->input_len);
        return kk_expect_bytes_struct(ctx, b, "phrase_get_readings_generated") ? 0 : 1;
    }
    if (strcmp(sym, "kk_phrase_add_or_update") == 0) {
        return kk_phrase_seed_db(ctx, "phrase_add_or_update_valid_rejected") ? 0 : 1;
    }
    if (strcmp(sym, "kk_phrase_delete_row") == 0) {
        if (!kk_phrase_seed_db(ctx, "phrase_delete_row_seed_failed")) {
            return 1;
        }
        rc = kk_phrase_delete_row(db, db_len, 0);
        KK_CHECK(ctx, rc != 0, "phrase_delete_row_valid_rejected");
        return 0;
    }
    if (strcmp(sym, "kk_phrase_delete_phrase") == 0) {
        if (!kk_phrase_seed_db(ctx, "phrase_delete_phrase_seed_failed")) {
            return 1;
        }
        rc = kk_phrase_delete_phrase(db, db_len,
                                     (const uint8_t *)kk_phrase_text, strlen(kk_phrase_text),
                                     (const uint8_t *)kk_phrase_reading, strlen(kk_phrase_reading));
        KK_CHECK(ctx, rc != 0, "phrase_delete_phrase_valid_rejected");
        return 0;
    }
    if (strcmp(sym, "kk_phrase_import_file") == 0) {
        rc = kk_phrase_import_file(db, db_len,
                                   (const uint8_t *)ctx->import_valid_file,
                                   strlen(ctx->import_valid_file));
        KK_CHECK(ctx, rc != 0, "phrase_import_valid_file_rejected");
        return 0;
    }
    if (strcmp(sym, "kk_phrase_export_file") == 0) {
        if (!kk_phrase_seed_db(ctx, "phrase_export_seed_failed")) {
            return 1;
        }
        rc = kk_phrase_export_file(db, db_len,
                                   (const uint8_t *)ctx->weird_export_file,
                                   strlen(ctx->weird_export_file));
        KK_CHECK(ctx, rc != 0, "phrase_export_valid_file_rejected");
        return 0;
    }
    if (strcmp(sym, "kk_phrase_get_exclusion_count") == 0) {
        if (!kk_phrase_seed_exclusion(ctx, "phrase_exclusion_count_seed_failed")) {
            return 1;
        }
        rc = kk_phrase_get_exclusion_count(db, db_len);
        KK_CHECK(ctx, rc >= 1, "phrase_exclusion_count_not_positive");
        return 0;
    }
    if (strcmp(sym, "kk_phrase_get_exclusion_row") == 0) {
        if (!kk_phrase_seed_exclusion(ctx, "phrase_exclusion_row_seed_failed")) {
            return 1;
        }
        b = kk_phrase_get_exclusion_row(db, db_len, 0);
        return kk_expect_nonempty(ctx, b, "phrase_exclusion_row_empty") ? 0 : 1;
    }
    if (strcmp(sym, "kk_phrase_add_exclusion") == 0) {
        return kk_phrase_seed_exclusion(ctx, "phrase_add_exclusion_valid_rejected") ? 0 : 1;
    }
    if (strcmp(sym, "kk_phrase_remove_exclusion") == 0) {
        if (!kk_phrase_seed_exclusion(ctx, "phrase_remove_exclusion_seed_failed")) {
            return 1;
        }
        rc = kk_phrase_remove_exclusion(db, db_len,
                                        (const uint8_t *)kk_phrase_text, strlen(kk_phrase_text),
                                        (const uint8_t *)kk_phrase_reading,
                                        strlen(kk_phrase_reading));
        KK_CHECK(ctx, rc != 0, "phrase_remove_exclusion_valid_rejected");
        return 0;
    }
    kk_fail(ctx, "phrase_valid_unhandled_symbol", ctx->input_buf, ctx->input_len);
    return 1;
}

static int kk_expect_phrase_rc_safe(KkHarnessCtx *ctx, int32_t rc, const char *case_name) {
    if (rc < -1) {
        kk_fail(ctx, case_name, ctx->input_buf, ctx->input_len);
        return 0;
    }
    return 1;
}

static int kk_phrase_malformed(KkHarnessCtx *ctx) {
    const char *sym = ctx->symbol;
    const uint8_t *db = (const uint8_t *)ctx->phrase_db;
    size_t db_len = strlen(ctx->phrase_db);
    const uint8_t *dir = (const uint8_t *)ctx->dir_path;
    size_t dir_len = strlen(ctx->dir_path);
    const uint8_t *bad_db = (const uint8_t *)ctx->missing_db_path;
    size_t bad_db_len = strlen(ctx->missing_db_path);
    const uint8_t *weird_db = (const uint8_t *)ctx->weird_db;
    size_t weird_db_len = strlen(ctx->weird_db);
    KkBytes b;
    int32_t rc;
    if (strcmp(sym, "kk_phrase_get_count") == 0) {
        if (!kk_expect_phrase_rc_safe(ctx, kk_phrase_get_count(NULL, 0), "phrase_get_count_null")) {
            return 1;
        }
        if (!kk_expect_phrase_rc_safe(ctx, kk_phrase_get_count(kk_bytes_invalid_ff,
                                                               sizeof(kk_bytes_invalid_ff)),
                                       "phrase_get_count_invalid_utf8")) {
            return 1;
        }
        if (!kk_expect_phrase_rc_safe(ctx, kk_phrase_get_count(dir, dir_len),
                                       "phrase_get_count_dir")) {
            return 1;
        }
        if (!kk_expect_phrase_rc_safe(ctx, kk_phrase_get_count(NULL, KK_LEN_SIZE_MAX),
                                       "phrase_get_count_null_huge")) {
            return 1;
        }
        (void)kk_phrase_get_count(bad_db, bad_db_len);
        (void)kk_phrase_get_count(weird_db, weird_db_len);
        return 0;
    }
    if (strcmp(sym, "kk_phrase_get_row") == 0) {
        b = kk_phrase_get_row(NULL, 0, 0);
        if (!kk_expect_empty(ctx, b, "phrase_get_row_null")) {
            return 1;
        }
        b = kk_phrase_get_row(db, db_len, -1);
        if (!kk_expect_empty(ctx, b, "phrase_get_row_negative")) {
            return 1;
        }
        b = kk_phrase_get_row(db, db_len, INT32_MAX);
        if (!kk_expect_empty(ctx, b, "phrase_get_row_huge")) {
            return 1;
        }
        b = kk_phrase_get_row(dir, dir_len, 0);
        return kk_expect_empty(ctx, b, "phrase_get_row_dir") ? 0 : 1;
    }
    if (strcmp(sym, "kk_phrase_get_all") == 0) {
        b = kk_phrase_get_all(NULL, 0);
        if (!kk_expect_empty(ctx, b, "phrase_get_all_null")) {
            return 1;
        }
        b = kk_phrase_get_all(dir, dir_len);
        if (!kk_expect_empty(ctx, b, "phrase_get_all_dir")) {
            return 1;
        }
        b = kk_phrase_get_all(bad_db, bad_db_len);
        return kk_expect_bytes_struct(ctx, b, "phrase_get_all_missing_db") ? 0 : 1;
    }
    if (strcmp(sym, "kk_phrase_get_readings_for_char") == 0) {
        const uint8_t *sys = (const uint8_t *)ctx->sys_db;
        size_t sys_len = strlen(ctx->sys_db);
        b = kk_phrase_get_readings_for_char(NULL, 0, (const uint8_t *)"中", strlen("中"));
        if (!kk_expect_empty(ctx, b, "phrase_readings_null_db")) {
            return 1;
        }
        b = kk_phrase_get_readings_for_char(sys, sys_len, NULL, KK_LEN_SIZE_MAX);
        if (!kk_expect_empty(ctx, b, "phrase_readings_null_huge_char")) {
            return 1;
        }
        b = kk_phrase_get_readings_for_char(sys, sys_len, kk_bytes_invalid_ff,
                                            sizeof(kk_bytes_invalid_ff));
        if (!kk_expect_empty(ctx, b, "phrase_readings_invalid_utf8")) {
            return 1;
        }
        b = kk_phrase_get_readings_for_char(sys, sys_len, ctx->input_buf, ctx->input_len);
        return kk_expect_bytes_struct(ctx, b, "phrase_readings_malformed") ? 0 : 1;
    }
    if (strcmp(sym, "kk_phrase_add_or_update") == 0) {
        KK_CHECK(ctx, kk_phrase_add_or_update(NULL, 0, (const uint8_t *)kk_phrase_text,
                                              strlen(kk_phrase_text),
                                              (const uint8_t *)kk_phrase_reading,
                                              strlen(kk_phrase_reading)) == 0,
                 "phrase_add_null_db_nonzero");
        KK_CHECK(ctx, kk_phrase_add_or_update(db, db_len, NULL, 0,
                                              (const uint8_t *)kk_phrase_reading,
                                              strlen(kk_phrase_reading)) == 0,
                 "phrase_add_empty_phrase_nonzero");
        KK_CHECK(ctx, kk_phrase_add_or_update(db, db_len, (const uint8_t *)kk_phrase_text,
                                              strlen(kk_phrase_text), NULL, 0) == 0,
                 "phrase_add_empty_reading_nonzero");
        KK_CHECK(ctx, kk_phrase_add_or_update(db, db_len, (const uint8_t *)kk_phrase_text,
                                              strlen(kk_phrase_text),
                                              (const uint8_t *)"bad", 3) == 0,
                 "phrase_add_mismatched_reading_nonzero");
        KK_CHECK(ctx, kk_phrase_add_or_update(dir, dir_len, (const uint8_t *)kk_phrase_text,
                                              strlen(kk_phrase_text),
                                              (const uint8_t *)kk_phrase_reading,
                                              strlen(kk_phrase_reading)) == 0,
                 "phrase_add_dir_nonzero");
        rc = kk_phrase_add_or_update(weird_db, weird_db_len, ctx->input_buf, ctx->input_len,
                                     ctx->input_buf, ctx->input_len);
        KK_CHECK(ctx, rc == 0 || rc == 1, "phrase_add_generated_out_of_range");
        return 0;
    }
    if (strcmp(sym, "kk_phrase_delete_row") == 0) {
        KK_CHECK(ctx, kk_phrase_delete_row(NULL, 0, 0) == 0, "phrase_delete_row_null_nonzero");
        KK_CHECK(ctx, kk_phrase_delete_row(db, db_len, -1) == 0,
                 "phrase_delete_row_negative_nonzero");
        KK_CHECK(ctx, kk_phrase_delete_row(dir, dir_len, 0) == 0,
                 "phrase_delete_row_dir_nonzero");
        rc = kk_phrase_delete_row(bad_db, bad_db_len, INT32_MAX);
        KK_CHECK(ctx, rc == 0 || rc == 1, "phrase_delete_row_missing_out_of_range");
        return 0;
    }
    if (strcmp(sym, "kk_phrase_delete_phrase") == 0) {
        KK_CHECK(ctx, kk_phrase_delete_phrase(NULL, 0, (const uint8_t *)kk_phrase_text,
                                              strlen(kk_phrase_text),
                                              (const uint8_t *)kk_phrase_reading,
                                              strlen(kk_phrase_reading)) == 0,
                 "phrase_delete_phrase_null_nonzero");
        KK_CHECK(ctx, kk_phrase_delete_phrase(db, db_len, NULL, 0,
                                              (const uint8_t *)kk_phrase_reading,
                                              strlen(kk_phrase_reading)) == 0,
                 "phrase_delete_phrase_empty_phrase_nonzero");
        KK_CHECK(ctx, kk_phrase_delete_phrase(db, db_len, (const uint8_t *)kk_phrase_text,
                                              strlen(kk_phrase_text),
                                              (const uint8_t *)"bad", 3) == 0,
                 "phrase_delete_phrase_mismatched_nonzero");
        KK_CHECK(ctx, kk_phrase_delete_phrase(dir, dir_len, (const uint8_t *)kk_phrase_text,
                                              strlen(kk_phrase_text),
                                              (const uint8_t *)kk_phrase_reading,
                                              strlen(kk_phrase_reading)) == 0,
                 "phrase_delete_phrase_dir_nonzero");
        return 0;
    }
    if (strcmp(sym, "kk_phrase_import_file") == 0) {
        KK_CHECK(ctx, kk_phrase_import_file(NULL, 0, (const uint8_t *)ctx->import_valid_file,
                                            strlen(ctx->import_valid_file)) == 0,
                 "phrase_import_null_db_nonzero");
        KK_CHECK(ctx, kk_phrase_import_file(db, db_len, NULL, 0) == 0,
                 "phrase_import_null_file_nonzero");
        KK_CHECK(ctx, kk_phrase_import_file(db, db_len,
                                            (const uint8_t *)ctx->malformed_import_file,
                                            strlen(ctx->malformed_import_file)) == 0,
                 "phrase_import_fixed_malformed_nonzero");
        KK_CHECK(ctx, kk_phrase_import_file(db, db_len, (const uint8_t *)ctx->dir_path,
                                            strlen(ctx->dir_path)) == 0,
                 "phrase_import_dir_nonzero");
        if (!kk_write_file(ctx->generated_import_file, ctx->input_buf, ctx->input_len)) {
            kk_fail(ctx, "phrase_import_generated_write_failed", ctx->input_buf, ctx->input_len);
            return 1;
        }
        rc = kk_phrase_import_file(dir, dir_len,
                                   (const uint8_t *)ctx->generated_import_file,
                                   strlen(ctx->generated_import_file));
        KK_CHECK(ctx, rc == 0 || rc == 1, "phrase_import_generated_out_of_range");
        return 0;
    }
    if (strcmp(sym, "kk_phrase_export_file") == 0) {
        KK_CHECK(ctx, kk_phrase_export_file(NULL, 0,
                                            (const uint8_t *)ctx->weird_export_file,
                                            strlen(ctx->weird_export_file)) == 0,
                 "phrase_export_null_db_nonzero");
        KK_CHECK(ctx, kk_phrase_export_file(db, db_len, NULL, 0) == 0,
                 "phrase_export_null_file_nonzero");
        KK_CHECK(ctx, kk_phrase_export_file(db, db_len, dir, dir_len) == 0,
                 "phrase_export_dir_nonzero");
        {
            char blocked_export[KK_MAX_PATH];
            if (!kk_pathf(blocked_export, sizeof(blocked_export), "%s/child.txt",
                          ctx->malformed_import_file)) {
                kk_fail(ctx, "phrase_export_blocked_path_overflow",
                        ctx->input_buf, ctx->input_len);
                return 1;
            }
            KK_CHECK(ctx, kk_phrase_export_file(db, db_len,
                                                (const uint8_t *)blocked_export,
                                                strlen(blocked_export)) == 0,
                     "phrase_export_blocked_parent_nonzero");
        }
        KK_CHECK(ctx, kk_phrase_export_file(dir, dir_len,
                                            (const uint8_t *)ctx->weird_export_file,
                                            strlen(ctx->weird_export_file)) == 0,
                 "phrase_export_dir_db_nonzero");
        return 0;
    }
    if (strcmp(sym, "kk_phrase_get_exclusion_count") == 0) {
        if (!kk_expect_phrase_rc_safe(ctx,
                                      kk_phrase_get_exclusion_count(NULL, 0),
                                      "phrase_exclusion_count_null")) {
            return 1;
        }
        if (!kk_expect_phrase_rc_safe(ctx, kk_phrase_get_exclusion_count(dir, dir_len),
                                      "phrase_exclusion_count_dir")) {
            return 1;
        }
        return 0;
    }
    if (strcmp(sym, "kk_phrase_get_exclusion_row") == 0) {
        b = kk_phrase_get_exclusion_row(NULL, 0, 0);
        if (!kk_expect_empty(ctx, b, "phrase_exclusion_row_null")) {
            return 1;
        }
        b = kk_phrase_get_exclusion_row(db, db_len, -1);
        if (!kk_expect_empty(ctx, b, "phrase_exclusion_row_negative")) {
            return 1;
        }
        b = kk_phrase_get_exclusion_row(dir, dir_len, 0);
        return kk_expect_empty(ctx, b, "phrase_exclusion_row_dir") ? 0 : 1;
    }
    if (strcmp(sym, "kk_phrase_add_exclusion") == 0) {
        KK_CHECK(ctx, kk_phrase_add_exclusion(NULL, 0, (const uint8_t *)kk_phrase_text,
                                              strlen(kk_phrase_text),
                                              (const uint8_t *)kk_phrase_reading,
                                              strlen(kk_phrase_reading)) == 0,
                 "phrase_add_exclusion_null_nonzero");
        KK_CHECK(ctx, kk_phrase_add_exclusion(db, db_len, NULL, 0,
                                              (const uint8_t *)kk_phrase_reading,
                                              strlen(kk_phrase_reading)) == 0,
                 "phrase_add_exclusion_empty_phrase_nonzero");
        KK_CHECK(ctx, kk_phrase_add_exclusion(db, db_len, (const uint8_t *)kk_phrase_text,
                                              strlen(kk_phrase_text),
                                              (const uint8_t *)"bad", 3) == 0,
                 "phrase_add_exclusion_mismatched_nonzero");
        KK_CHECK(ctx, kk_phrase_add_exclusion(dir, dir_len, (const uint8_t *)kk_phrase_text,
                                              strlen(kk_phrase_text),
                                              (const uint8_t *)kk_phrase_reading,
                                              strlen(kk_phrase_reading)) == 0,
                 "phrase_add_exclusion_dir_nonzero");
        return 0;
    }
    if (strcmp(sym, "kk_phrase_remove_exclusion") == 0) {
        KK_CHECK(ctx, kk_phrase_remove_exclusion(NULL, 0, (const uint8_t *)kk_phrase_text,
                                                 strlen(kk_phrase_text),
                                                 (const uint8_t *)kk_phrase_reading,
                                                 strlen(kk_phrase_reading)) == 0,
                 "phrase_remove_exclusion_null_nonzero");
        KK_CHECK(ctx, kk_phrase_remove_exclusion(db, db_len, NULL, 0,
                                                 (const uint8_t *)kk_phrase_reading,
                                                 strlen(kk_phrase_reading)) == 0,
                 "phrase_remove_exclusion_empty_phrase_nonzero");
        KK_CHECK(ctx, kk_phrase_remove_exclusion(dir, dir_len,
                                                 (const uint8_t *)kk_phrase_text,
                                                 strlen(kk_phrase_text),
                                                 (const uint8_t *)kk_phrase_reading,
                                                 strlen(kk_phrase_reading)) == 0,
                 "phrase_remove_exclusion_dir_nonzero");
        return 0;
    }
    kk_fail(ctx, "phrase_malformed_unhandled_symbol", ctx->input_buf, ctx->input_len);
    return 1;
}

/* ------------------------------------------------------------------------- */
/* Plist callbacks                                                           */
/* ------------------------------------------------------------------------- */

static int kk_plist_valid(KkHarnessCtx *ctx) {
    const char *sym = ctx->symbol;
    const uint8_t *path = (const uint8_t *)ctx->plist_path;
    size_t path_len = strlen(ctx->plist_path);
    KkPlist *p;
    KkBytes b;
    if (strcmp(sym, "kk_plist_open") == 0) {
        p = kk_plist_open(path, path_len, 0);
        KK_CHECK(ctx, p != NULL, "plist_open_valid_null");
        kk_plist_set_string(p, (const uint8_t *)"OpenKey", 7,
                            (const uint8_t *)"OpenValue", 9);
        KK_CHECK(ctx, kk_plist_write(p) != 0, "plist_open_valid_write_failed");
        kk_plist_destroy(p);
        p = kk_plist_open(path, path_len, 1);
        KK_CHECK(ctx, p != NULL, "plist_open_read_existing_null");
        b = kk_plist_get_string(p, (const uint8_t *)"OpenKey", 7);
        if (!kk_expect_bytes_eq(ctx, b, "OpenValue", 9, "plist_open_reopen_value_mismatch")) {
            kk_plist_destroy(p);
            return 1;
        }
        kk_plist_destroy(p);
        return 0;
    }
    if (strcmp(sym, "kk_plist_destroy") == 0) {
        p = kk_plist_open(path, path_len, 0);
        KK_CHECK(ctx, p != NULL, "plist_destroy_setup_null");
        kk_plist_set_string(p, (const uint8_t *)"DestroyKey", 10,
                            (const uint8_t *)"DestroyValue", 12);
        KK_CHECK(ctx, kk_plist_write(p) != 0, "plist_destroy_setup_write_failed");
        kk_plist_destroy(p);
        kk_plist_destroy(NULL);
        return 0;
    }
    if (strcmp(sym, "kk_plist_set_string") == 0) {
        p = kk_plist_open(path, path_len, 0);
        KK_CHECK(ctx, p != NULL, "plist_set_string_setup_null");
        kk_plist_set_string(p, (const uint8_t *)"SetKey", 6,
                            (const uint8_t *)"SetValue", 8);
        b = kk_plist_get_string(p, (const uint8_t *)"SetKey", 6);
        if (!kk_expect_bytes_eq(ctx, b, "SetValue", 8, "plist_set_string_value_mismatch")) {
            kk_plist_destroy(p);
            return 1;
        }
        kk_plist_destroy(p);
        return 0;
    }
    if (strcmp(sym, "kk_plist_get_string") == 0) {
        p = kk_plist_open(path, path_len, 0);
        KK_CHECK(ctx, p != NULL, "plist_get_string_setup_null");
        kk_plist_set_string(p, (const uint8_t *)"GetKey", 6,
                            (const uint8_t *)"GetValue", 8);
        b = kk_plist_get_string(p, (const uint8_t *)"GetKey", 6);
        if (!kk_expect_bytes_eq(ctx, b, "GetValue", 8, "plist_get_string_value_mismatch")) {
            kk_plist_destroy(p);
            return 1;
        }
        kk_plist_destroy(p);
        return 0;
    }
    if (strcmp(sym, "kk_plist_write") == 0) {
        p = kk_plist_open(path, path_len, 0);
        KK_CHECK(ctx, p != NULL, "plist_write_setup_null");
        kk_plist_set_string(p, (const uint8_t *)"WriteKey", 8,
                            (const uint8_t *)"WriteValue", 10);
        KK_CHECK(ctx, kk_plist_write(p) != 0, "plist_write_valid_failed");
        kk_plist_destroy(p);
        return 0;
    }
    kk_fail(ctx, "plist_valid_unhandled_symbol", ctx->input_buf, ctx->input_len);
    return 1;
}

static int kk_plist_malformed(KkHarnessCtx *ctx) {
    const char *sym = ctx->symbol;
    const uint8_t *path = (const uint8_t *)ctx->plist_path;
    size_t path_len = strlen(ctx->plist_path);
    KkPlist *p;
    KkBytes b;
    if (strcmp(sym, "kk_plist_open") == 0) {
        p = kk_plist_open(NULL, KK_LEN_SIZE_MAX, 1);
        KK_CHECK(ctx, p != NULL, "plist_open_null_huge_null");
        kk_plist_destroy(p);
        p = kk_plist_open(kk_bytes_invalid_ff, sizeof(kk_bytes_invalid_ff), 1);
        KK_CHECK(ctx, p != NULL, "plist_open_invalid_utf8_null");
        kk_plist_destroy(p);
        p = kk_plist_open((const uint8_t *)ctx->dir_path, strlen(ctx->dir_path), 1);
        KK_CHECK(ctx, p != NULL, "plist_open_dir_null");
        kk_plist_destroy(p);
        if (kk_write_file(ctx->malformed_plist_file, ctx->input_buf, ctx->input_len)) {
            p = kk_plist_open((const uint8_t *)ctx->malformed_plist_file,
                              strlen(ctx->malformed_plist_file), 1);
            KK_CHECK(ctx, p != NULL, "plist_open_malformed_file_null");
            kk_plist_destroy(p);
        }
        p = kk_plist_open(path, path_len, INT32_MIN);
        KK_CHECK(ctx, p != NULL, "plist_open_extreme_flag_null");
        kk_plist_destroy(p);
        return 0;
    }
    if (strcmp(sym, "kk_plist_destroy") == 0) {
        kk_plist_destroy(NULL);
        kk_plist_destroy(NULL);
        return 0;
    }
    if (strcmp(sym, "kk_plist_set_string") == 0) {
        kk_plist_set_string(NULL, (const uint8_t *)"K", 1, (const uint8_t *)"V", 1);
        p = kk_plist_open(NULL, 0, 0);
        KK_CHECK(ctx, p != NULL, "plist_set_string_invalid_handle_null");
        kk_plist_set_string(p, NULL, KK_LEN_SIZE_MAX, (const uint8_t *)"V", 1);
        kk_plist_set_string(p, (const uint8_t *)"K", 1, NULL, KK_LEN_SIZE_MAX);
        kk_plist_set_string(p, kk_bytes_invalid_ff, sizeof(kk_bytes_invalid_ff),
                            kk_bytes_invalid_ff, sizeof(kk_bytes_invalid_ff));
        kk_plist_set_string(p, (const uint8_t *)"Nul", 3,
                            kk_bytes_embedded_nul, sizeof(kk_bytes_embedded_nul));
        kk_plist_set_string(p, ctx->input_buf, ctx->input_len, ctx->input_buf, ctx->input_len);
        kk_plist_destroy(p);
        return 0;
    }
    if (strcmp(sym, "kk_plist_get_string") == 0) {
        b = kk_plist_get_string(NULL, (const uint8_t *)"K", 1);
        if (!kk_expect_empty(ctx, b, "plist_get_null_handle")) {
            return 1;
        }
        p = kk_plist_open(NULL, 0, 0);
        KK_CHECK(ctx, p != NULL, "plist_get_string_invalid_handle_null");
        b = kk_plist_get_string(p, NULL, KK_LEN_SIZE_MAX);
        if (!kk_expect_empty(ctx, b, "plist_get_null_key")) {
            kk_plist_destroy(p);
            return 1;
        }
        b = kk_plist_get_string(p, kk_bytes_invalid_ff, sizeof(kk_bytes_invalid_ff));
        if (!kk_expect_empty(ctx, b, "plist_get_invalid_utf8_key")) {
            kk_plist_destroy(p);
            return 1;
        }
        b = kk_plist_get_string(p, ctx->input_buf, ctx->input_len);
        kk_plist_destroy(p);
        return kk_expect_bytes_struct(ctx, b, "plist_get_malformed_key") ? 0 : 1;
    }
    if (strcmp(sym, "kk_plist_write") == 0) {
        KK_CHECK(ctx, kk_plist_write(NULL) == 0, "plist_write_null_nonzero");
        p = kk_plist_open(NULL, 0, 0);
        KK_CHECK(ctx, p != NULL, "plist_write_empty_path_open_null");
        KK_CHECK(ctx, kk_plist_write(p) == 0, "plist_write_empty_path_nonzero");
        kk_plist_destroy(p);
        p = kk_plist_open((const uint8_t *)ctx->dir_path, strlen(ctx->dir_path), 0);
        KK_CHECK(ctx, p != NULL, "plist_write_dir_open_null");
        kk_plist_set_string(p, (const uint8_t *)"K", 1, (const uint8_t *)"V", 1);
        KK_CHECK(ctx, kk_plist_write(p) == 0, "plist_write_dir_nonzero");
        kk_plist_destroy(p);
        {
            char blocked_plist[KK_MAX_PATH];
            if (!kk_pathf(blocked_plist, sizeof(blocked_plist), "%s/child.plist",
                          ctx->malformed_import_file)) {
                kk_fail(ctx, "plist_write_blocked_path_overflow",
                        ctx->input_buf, ctx->input_len);
                return 1;
            }
            p = kk_plist_open((const uint8_t *)blocked_plist, strlen(blocked_plist), 0);
            KK_CHECK(ctx, p != NULL, "plist_write_blocked_parent_open_null");
            kk_plist_set_string(p, (const uint8_t *)"K", 1, (const uint8_t *)"V", 1);
            KK_CHECK(ctx, kk_plist_write(p) == 0, "plist_write_blocked_parent_nonzero");
            kk_plist_destroy(p);
        }
        return 0;
    }
    kk_fail(ctx, "plist_malformed_unhandled_symbol", ctx->input_buf, ctx->input_len);
    return 1;
}

/* ------------------------------------------------------------------------- */
/* Per-symbol coverage table (all 61 exported kk_* symbols)                  */
/* ------------------------------------------------------------------------- */

typedef struct {
    const char *symbol;
    const char *family;
    int (*valid)(KkHarnessCtx *);
    int (*malformed)(KkHarnessCtx *);
} KkSymbolCase;

#define KK_CASE(sym, fam, valid_fn, malformed_fn) \
    { #sym, fam, valid_fn, malformed_fn }

static const KkSymbolCase kk_symbol_cases[] = {
    KK_CASE(kk_bytes_free, "memory", kk_memory_valid, kk_memory_malformed),
    KK_CASE(kk_sqlite_runtime_version, "memory", kk_memory_valid, kk_memory_malformed),
    KK_CASE(kk_compose_bopomofo_keys, "memory", kk_memory_valid, kk_memory_malformed),

    KK_CASE(kk_runtime_create, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_destroy, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_database_version, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_is_mmap_active, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_unigram_count, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_bigram_count, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_check_reload, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_get_appearance, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_available_ims, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_primary_im, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_primary_im_localized, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_set_primary_im, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_cycle_next_im, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_is_sc_enabled, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_toggle_sc, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_set_sc_enabled, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_active_reverse_lookup, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_set_reverse_lookup, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_symbol_categories, "runtime", kk_runtime_valid, kk_runtime_malformed),
    KK_CASE(kk_runtime_convert_output_filters, "runtime", kk_runtime_valid, kk_runtime_malformed),

    KK_CASE(kk_session_create, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_destroy, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_activate, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_deactivate, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_clear, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_is_composing, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_is_candidate_visible, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_residue_text, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_shift_toggle_raw_text, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_test_key, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_note_passthrough_key, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_dismiss_associated_if_any, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_handle_key, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_highlight_candidate, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_select_candidate, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_change_page, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_cancel_candidates, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_commit_direct, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_repeat_last_commit, "session", kk_session_valid, kk_session_malformed),
    KK_CASE(kk_session_snapshot, "session", kk_session_valid, kk_session_malformed),

    KK_CASE(kk_phrase_get_count, "phrase", kk_phrase_valid, kk_phrase_malformed),
    KK_CASE(kk_phrase_get_row, "phrase", kk_phrase_valid, kk_phrase_malformed),
    KK_CASE(kk_phrase_get_all, "phrase", kk_phrase_valid, kk_phrase_malformed),
    KK_CASE(kk_phrase_get_readings_for_char, "phrase", kk_phrase_valid, kk_phrase_malformed),
    KK_CASE(kk_phrase_add_or_update, "phrase", kk_phrase_valid, kk_phrase_malformed),
    KK_CASE(kk_phrase_delete_row, "phrase", kk_phrase_valid, kk_phrase_malformed),
    KK_CASE(kk_phrase_delete_phrase, "phrase", kk_phrase_valid, kk_phrase_malformed),
    KK_CASE(kk_phrase_import_file, "phrase", kk_phrase_valid, kk_phrase_malformed),
    KK_CASE(kk_phrase_export_file, "phrase", kk_phrase_valid, kk_phrase_malformed),
    KK_CASE(kk_phrase_get_exclusion_count, "phrase", kk_phrase_valid, kk_phrase_malformed),
    KK_CASE(kk_phrase_get_exclusion_row, "phrase", kk_phrase_valid, kk_phrase_malformed),
    KK_CASE(kk_phrase_add_exclusion, "phrase", kk_phrase_valid, kk_phrase_malformed),
    KK_CASE(kk_phrase_remove_exclusion, "phrase", kk_phrase_valid, kk_phrase_malformed),

    KK_CASE(kk_plist_open, "plist", kk_plist_valid, kk_plist_malformed),
    KK_CASE(kk_plist_destroy, "plist", kk_plist_valid, kk_plist_malformed),
    KK_CASE(kk_plist_set_string, "plist", kk_plist_valid, kk_plist_malformed),
    KK_CASE(kk_plist_get_string, "plist", kk_plist_valid, kk_plist_malformed),
    KK_CASE(kk_plist_write, "plist", kk_plist_valid, kk_plist_malformed),
};

#define KK_SYMBOL_CASE_COUNT (sizeof(kk_symbol_cases) / sizeof(kk_symbol_cases[0]))

typedef struct {
    const char *family;
    size_t start;
    size_t count;
} KkFamilyRange;

static int kk_validate_case_table(KkHarnessCtx *ctx) {
    static const KkFamilyRange ranges[] = {
        {"memory", 0, 3},
        {"runtime", 3, 20},
        {"session", 23, 20},
        {"phrase", 43, 13},
        {"plist", 56, 5},
    };
    size_t i;
    size_t j;
    if (KK_SYMBOL_CASE_COUNT != KK_EXPECTED_SYMBOLS) {
        ctx->symbol = "table";
        kk_fail(ctx, "symbol_table_count_mismatch", (const uint8_t *)"", 0);
        return 0;
    }
    for (i = 0; i < KK_SYMBOL_CASE_COUNT; i++) {
        const KkSymbolCase *c = &kk_symbol_cases[i];
        if (c->symbol == NULL || c->symbol[0] == '\0' || c->family == NULL ||
            c->valid == NULL || c->malformed == NULL || c->valid == c->malformed) {
            ctx->symbol = "table";
            kk_fail(ctx, "symbol_table_entry_incomplete", (const uint8_t *)"", 0);
            return 0;
        }
        if (strncmp(c->symbol, "kk_", 3) != 0) {
            ctx->symbol = "table";
            kk_fail(ctx, "symbol_table_bad_prefix", (const uint8_t *)c->symbol,
                    strlen(c->symbol));
            return 0;
        }
        for (j = i + 1; j < KK_SYMBOL_CASE_COUNT; j++) {
            if (strcmp(c->symbol, kk_symbol_cases[j].symbol) == 0) {
                ctx->symbol = "table";
                kk_fail(ctx, "symbol_table_duplicate", (const uint8_t *)c->symbol,
                        strlen(c->symbol));
                return 0;
            }
        }
    }
    for (i = 0; i < sizeof(ranges) / sizeof(ranges[0]); i++) {
        if (ranges[i].start + ranges[i].count > KK_SYMBOL_CASE_COUNT) {
            ctx->symbol = "table";
            kk_fail(ctx, "symbol_table_family_range_overflow", (const uint8_t *)"", 0);
            return 0;
        }
        for (j = 0; j < ranges[i].count; j++) {
            const KkSymbolCase *c = &kk_symbol_cases[ranges[i].start + j];
            if (strcmp(c->family, ranges[i].family) != 0) {
                ctx->symbol = "table";
                kk_fail(ctx, "symbol_table_family_mismatch", (const uint8_t *)c->symbol,
                        strlen(c->symbol));
                return 0;
            }
        }
    }
    return 1;
}

/* ------------------------------------------------------------------------- */
/* Fixed regression cases                                                    */
/* ------------------------------------------------------------------------- */

static int kk_fixed_regression_cases(KkHarnessCtx *ctx) {
    KkBytes b;
    KkPlist *p;
    ctx->seed = KK_DEFAULT_SEED;
    ctx->iter = 0;

    ctx->symbol = "kk_compose_bopomofo_keys";
    b = kk_compose_bopomofo_keys((const uint8_t *)"Standard", 8,
                                 (const uint8_t *)"su3", 3);
    if (!kk_expect_nonempty(ctx, b, "fixed_compose_standard_su3_empty")) {
        return 0;
    }
    b = kk_compose_bopomofo_keys(NULL, KK_LEN_ISIZE_MAX_PLUS_1,
                                 NULL, KK_LEN_ISIZE_MAX_PLUS_1);
    if (!kk_expect_empty(ctx, b, "fixed_compose_null_huge_not_empty")) {
        return 0;
    }

    ctx->symbol = "kk_session_handle_key";
    b = kk_session_handle_key(ctx->session, ctx->rt, 0, KK_MOD_DIRECT_TEXT,
                              (const uint8_t *)"𨋢😀e\xCC\x81",
                              sizeof("𨋢😀e\xCC\x81") - 1u);
    if (!kk_expect_nonempty(ctx, b, "fixed_session_hkscs_emoji_snapshot")) {
        return 0;
    }
    kk_session_clear(ctx->session);

    ctx->symbol = "kk_phrase_get_count";
    if (!kk_expect_phrase_rc_safe(ctx, kk_phrase_get_count(kk_bytes_path_nul,
                                                           sizeof(kk_bytes_path_nul)),
                                   "fixed_phrase_embedded_nul_path")) {
        return 0;
    }

    ctx->symbol = "kk_phrase_import_file";
    KK_CHECK(ctx, kk_phrase_import_file((const uint8_t *)ctx->phrase_db,
                                        strlen(ctx->phrase_db),
                                        (const uint8_t *)ctx->malformed_import_file,
                                        strlen(ctx->malformed_import_file)) == 0,
             "fixed_malformed_import_accepted");

    ctx->symbol = "kk_plist_open";
    if (!kk_write_file(ctx->malformed_plist_file, kk_bytes_malformed_cin,
                       sizeof(kk_bytes_malformed_cin))) {
        kk_fail(ctx, "fixed_malformed_plist_write_failed", ctx->input_buf, ctx->input_len);
        return 0;
    }
    p = kk_plist_open((const uint8_t *)ctx->malformed_plist_file,
                      strlen(ctx->malformed_plist_file), 1);
    if (p == NULL) {
        kk_fail(ctx, "fixed_malformed_plist_open_null", ctx->input_buf, ctx->input_len);
        return 0;
    }
    ctx->symbol = "kk_plist_get_string";
    b = kk_plist_get_string(p, (const uint8_t *)"Any", 3);
    kk_plist_destroy(p);
    if (!kk_expect_empty(ctx, b, "fixed_malformed_plist_get_not_empty")) {
        return 0;
    }

    ctx->symbol = "kk_bytes_free";
    {
        uint8_t stack_byte = 1;
        KkBytes invalid;
        memset(&invalid, 0, sizeof(invalid));
        invalid.ptr = &stack_byte;
        invalid.len = 2;
        invalid.cap = 1;
        kk_bytes_free(invalid);
        memset(&invalid, 0, sizeof(invalid));
        kk_bytes_free(invalid);
    }
    return 1;
}

/* ------------------------------------------------------------------------- */
/* Table, seed, and concurrency execution                                    */
/* ------------------------------------------------------------------------- */

static void kk_set_current_symbol(KkHarnessCtx *ctx, const char *symbol) {
    ctx->symbol = symbol;
    ctx->case_name = NULL;
}

static int kk_run_fixed_table(KkHarnessCtx *ctx) {
    size_t i;
    ctx->seed = KK_DEFAULT_SEED;
    ctx->rng.state = KK_DEFAULT_SEED;
    for (i = 0; i < KK_SYMBOL_CASE_COUNT; i++) {
        const KkSymbolCase *c = &kk_symbol_cases[i];
        kk_set_current_symbol(ctx, c->symbol);
        ctx->iter = i;
        kk_gen_valid_input(ctx);
        if (c->valid(ctx) != 0) {
            return 0;
        }
        if (kk_session_is_composing(ctx->session)) {
            kk_session_clear(ctx->session);
        }
        kk_gen_malformed_input(ctx);
        if (c->malformed(ctx) != 0) {
            return 0;
        }
        if (kk_session_is_composing(ctx->session)) {
            kk_session_clear(ctx->session);
        }
    }
    return 1;
}

static int kk_family_symbol_count(size_t family_index) {
    switch (family_index) {
        case 0: return 3;
        case 1: return 20;
        case 2: return 20;
        case 3: return 13;
        case 4: return 5;
        default: return 0;
    }
}

static size_t kk_family_symbol_start(size_t family_index) {
    switch (family_index) {
        case 0: return 0;
        case 1: return 3;
        case 2: return 23;
        case 3: return 43;
        case 4: return 56;
        default: return 0;
    }
}

static int kk_run_seed_iterations(KkHarnessCtx *ctx, uint64_t seed, size_t iterations) {
    size_t i;
    ctx->seed = seed;
    ctx->rng.state = seed == 0 ? 0x9E3779B97F4A7C15ULL : seed;
    for (i = 0; i < iterations; i++) {
        size_t family = i % 5u;
        size_t count = (size_t)kk_family_symbol_count(family);
        size_t index = kk_family_symbol_start(family) +
                       kk_rng_below(&ctx->rng, count);
        const KkSymbolCase *c = &kk_symbol_cases[index];
        int run_malformed = (int)(kk_rng_next(&ctx->rng) & 1u);
        kk_set_current_symbol(ctx, c->symbol);
        ctx->iter = i;
        if (run_malformed) {
            kk_gen_malformed_input(ctx);
            if (c->malformed(ctx) != 0) {
                return 0;
            }
        } else {
            kk_gen_valid_input(ctx);
            if (c->valid(ctx) != 0) {
                return 0;
            }
        }
        if (kk_session_is_composing(ctx->session)) {
            kk_session_clear(ctx->session);
        }
    }
    return 1;
}

static int kk_run_regression_seeds(KkHarnessCtx *ctx) {
    size_t i;
    for (i = 0; i < KK_REGRESSION_SEED_COUNT; i++) {
        if (!kk_run_seed_iterations(ctx, KK_REGRESSION_SEEDS[i],
                                    KK_REGRESSION_ITERS_PER_SEED)) {
            return 0;
        }
    }
    return 1;
}

/* ------------------------------------------------------------------------- */
/* Concurrency tests                                                         */
/* ------------------------------------------------------------------------- */

#define KK_CONCURRENCY_THREADS 4

typedef struct {
    KkHarnessCtx *ctx;
    int index;
    int failed;
    char symbol[64];
    char case_name[128];
    KkBytes shared_bytes;
    pthread_mutex_t *mutex;
    KkRuntime *shared_rt;
    KkSession *shared_session;
} KkThreadArg;

static void kk_thread_fail(KkThreadArg *arg, const char *symbol, const char *case_name) {
    if (!arg->failed) {
        arg->failed = 1;
        snprintf(arg->symbol, sizeof(arg->symbol), "%s", symbol);
        snprintf(arg->case_name, sizeof(arg->case_name), "%s", case_name);
    }
}

static void *kk_thread_independent_runtime(void *raw) {
    KkThreadArg *arg = (KkThreadArg *)raw;
    KkHarnessCtx *ctx = arg->ctx;
    char user_dir[KK_MAX_PATH];
    KkRuntime *rt = NULL;
    KkSession *session = NULL;
    KkBytes err;
    KkBytes b;
    if (!kk_pathf(user_dir, sizeof(user_dir), "%s/independent_%d", ctx->work_dir, arg->index)) {
        kk_thread_fail(arg, "kk_runtime_create", "concurrency_independent_path_overflow");
        return NULL;
    }
    mkdir(user_dir, 0700);
    memset(&err, 0, sizeof(err));
    rt = kk_runtime_create((const uint8_t *)ctx->data_dir, strlen(ctx->data_dir),
                           (const uint8_t *)user_dir, strlen(user_dir),
                           (const uint8_t *)"zh_HK", 5, &err);
    if (rt == NULL) {
        kk_thread_fail(arg, "kk_runtime_create", "concurrency_independent_create_failed");
        kk_bytes_free(err);
        return NULL;
    }
    kk_bytes_free(err);
    session = kk_session_create();
    if (session == NULL) {
        kk_thread_fail(arg, "kk_session_create", "concurrency_independent_session_null");
        kk_runtime_destroy(rt);
        return NULL;
    }
    kk_session_activate(session, rt);
    b = kk_runtime_database_version(rt);
    if (!kk_bytes_struct_ok(b) || b.len == 0) {
        kk_bytes_free(b);
        kk_thread_fail(arg, "kk_runtime_database_version",
                       "concurrency_independent_db_version_invalid");
    } else {
        kk_bytes_free(b);
    }
    if (!arg->failed) {
        b = kk_session_handle_key(session, rt, 0, KK_MOD_DIRECT_TEXT,
                                  (const uint8_t *)"abc", 3);
        if (!kk_bytes_struct_ok(b) || b.len == 0) {
            kk_bytes_free(b);
            kk_thread_fail(arg, "kk_session_handle_key",
                           "concurrency_independent_handle_key_invalid");
        } else {
            kk_bytes_free(b);
        }
    }
    if (!arg->failed) {
        b = kk_session_snapshot(session, rt, 1);
        if (!kk_bytes_struct_ok(b) || b.len == 0) {
            kk_bytes_free(b);
            kk_thread_fail(arg, "kk_session_snapshot",
                           "concurrency_independent_snapshot_invalid");
        } else {
            kk_bytes_free(b);
        }
    }
    kk_session_deactivate(session, rt);
    kk_session_destroy(session);
    kk_runtime_destroy(rt);
    return NULL;
}

static void *kk_thread_serialized_runtime(void *raw) {
    KkThreadArg *arg = (KkThreadArg *)raw;
    int op;
    for (op = 0; op < 8 && !arg->failed; op++) {
        char text[16];
        int len = snprintf(text, sizeof(text), "t%d-%d", arg->index, op);
        KkBytes b;
        pthread_mutex_lock(arg->mutex);
        b = kk_session_handle_key(arg->shared_session, arg->shared_rt, 0,
                                  KK_MOD_DIRECT_TEXT, (const uint8_t *)text, (size_t)len);
        pthread_mutex_unlock(arg->mutex);
        if (!kk_bytes_struct_ok(b) || b.len == 0) {
            kk_bytes_free(b);
            kk_thread_fail(arg, "kk_session_handle_key",
                           "concurrency_serialized_handle_key_invalid");
            break;
        }
        kk_bytes_free(b);
        pthread_mutex_lock(arg->mutex);
        b = kk_session_snapshot(arg->shared_session, arg->shared_rt, 1);
        pthread_mutex_unlock(arg->mutex);
        if (!kk_bytes_struct_ok(b) || b.len == 0) {
            kk_bytes_free(b);
            kk_thread_fail(arg, "kk_session_snapshot",
                           "concurrency_serialized_snapshot_invalid");
            break;
        }
        kk_bytes_free(b);
    }
    return NULL;
}

static void *kk_thread_phrase_plist(void *raw) {
    KkThreadArg *arg = (KkThreadArg *)raw;
    KkHarnessCtx *ctx = arg->ctx;
    char db_path[KK_MAX_PATH];
    char plist_path[KK_MAX_PATH];
    const uint8_t *db;
    size_t db_len;
    int iteration;
    if (!kk_pathf(db_path, sizeof(db_path), "%s/conc_%d.db", ctx->work_dir, arg->index) ||
        !kk_pathf(plist_path, sizeof(plist_path), "%s/conc_%d.plist",
                  ctx->work_dir, arg->index)) {
        kk_thread_fail(arg, "kk_phrase_get_count", "concurrency_phrase_plist_path_overflow");
        return NULL;
    }
    db = (const uint8_t *)db_path;
    db_len = strlen(db_path);
    for (iteration = 0; iteration < 4 && !arg->failed; iteration++) {
        KkBytes b;
        KkPlist *p;
        int32_t rc = kk_phrase_add_or_update(
            db, db_len, (const uint8_t *)kk_phrase_text, strlen(kk_phrase_text),
            (const uint8_t *)kk_phrase_reading, strlen(kk_phrase_reading));
        if (rc == 0) {
            kk_thread_fail(arg, "kk_phrase_add_or_update",
                           "concurrency_phrase_add_failed");
            break;
        }
        rc = kk_phrase_get_count(db, db_len);
        if (rc < 1) {
            kk_thread_fail(arg, "kk_phrase_get_count", "concurrency_phrase_count_invalid");
            break;
        }
        b = kk_phrase_get_row(db, db_len, 0);
        if (!kk_bytes_struct_ok(b) || b.len == 0) {
            kk_bytes_free(b);
            kk_thread_fail(arg, "kk_phrase_get_row", "concurrency_phrase_row_invalid");
            break;
        }
        kk_bytes_free(b);
        b = kk_phrase_get_all(db, db_len);
        if (!kk_bytes_struct_ok(b) || b.len <= 4) {
            kk_bytes_free(b);
            kk_thread_fail(arg, "kk_phrase_get_all", "concurrency_phrase_all_invalid");
            break;
        }
        kk_bytes_free(b);
        rc = kk_phrase_add_exclusion(
            db, db_len, (const uint8_t *)kk_phrase_text, strlen(kk_phrase_text),
            (const uint8_t *)kk_phrase_reading, strlen(kk_phrase_reading));
        if (rc == 0) {
            kk_thread_fail(arg, "kk_phrase_add_exclusion",
                           "concurrency_phrase_add_exclusion_failed");
            break;
        }
        p = kk_plist_open((const uint8_t *)plist_path, strlen(plist_path), 0);
        if (p == NULL) {
            kk_thread_fail(arg, "kk_plist_open", "concurrency_plist_open_null");
            break;
        }
        kk_plist_set_string(p, (const uint8_t *)"ThreadKey", 9,
                            (const uint8_t *)"ThreadValue", 11);
        b = kk_plist_get_string(p, (const uint8_t *)"ThreadKey", 9);
        if (!kk_bytes_struct_ok(b) || b.len != 11 ||
            memcmp(b.ptr, "ThreadValue", 11) != 0) {
            kk_bytes_free(b);
            kk_plist_destroy(p);
            kk_thread_fail(arg, "kk_plist_get_string",
                           "concurrency_plist_get_mismatch");
            break;
        }
        kk_bytes_free(b);
        rc = kk_plist_write(p);
        kk_plist_destroy(p);
        if (rc == 0) {
            kk_thread_fail(arg, "kk_plist_write", "concurrency_plist_write_failed");
            break;
        }
        p = kk_plist_open((const uint8_t *)plist_path, strlen(plist_path), 1);
        if (p == NULL) {
            kk_thread_fail(arg, "kk_plist_open", "concurrency_plist_reopen_null");
            break;
        }
        b = kk_plist_get_string(p, (const uint8_t *)"ThreadKey", 9);
        if (!kk_bytes_struct_ok(b) || b.len != 11 ||
            memcmp(b.ptr, "ThreadValue", 11) != 0) {
            kk_bytes_free(b);
            kk_plist_destroy(p);
            kk_thread_fail(arg, "kk_plist_get_string",
                           "concurrency_plist_reopen_mismatch");
            break;
        }
        kk_bytes_free(b);
        kk_plist_destroy(p);
    }
    return NULL;
}

static void *kk_thread_bytes_free(void *raw) {
    KkThreadArg *arg = (KkThreadArg *)raw;
    int iteration;
    for (iteration = 0; iteration < 100; iteration++) {
        uint8_t stack_byte = 1;
        KkBytes invalid;
        kk_bytes_free(arg->shared_bytes);
        memset(&invalid, 0, sizeof(invalid));
        kk_bytes_free(invalid);
        memset(&invalid, 0, sizeof(invalid));
        invalid.ptr = NULL;
        invalid.len = 10;
        invalid.cap = 5;
        kk_bytes_free(invalid);
        memset(&invalid, 0, sizeof(invalid));
        invalid.ptr = &stack_byte;
        invalid.len = 10;
        invalid.cap = 1;
        kk_bytes_free(invalid);
        memset(&invalid, 0, sizeof(invalid));
        invalid.ptr = &stack_byte;
        invalid.len = 1;
        invalid.cap = KK_LEN_ISIZE_MAX_PLUS_1;
        kk_bytes_free(invalid);
    }
    return NULL;
}

static int kk_report_thread_failures(KkHarnessCtx *ctx, KkThreadArg *args, size_t count) {
    size_t i;
    for (i = 0; i < count; i++) {
        if (args[i].failed) {
            ctx->seed = KK_DEFAULT_SEED;
            ctx->iter = 0;
            ctx->symbol = args[i].symbol;
            kk_fail(ctx, args[i].case_name, (const uint8_t *)args[i].symbol,
                    strlen(args[i].symbol));
            return 0;
        }
    }
    return 1;
}

static int kk_run_concurrency(KkHarnessCtx *ctx) {
    pthread_t threads[KK_CONCURRENCY_THREADS];
    KkThreadArg args[KK_CONCURRENCY_THREADS];
    pthread_mutex_t serial_mutex = PTHREAD_MUTEX_INITIALIZER;
    KkRuntime *shared_rt = NULL;
    KkSession *shared_session = NULL;
    KkBytes shared_bytes;
    KkBytes err;
    size_t i;
    int created;

    /* (a) N=4 independent runtimes/sessions. */
    memset(args, 0, sizeof(args));
    for (i = 0; i < KK_CONCURRENCY_THREADS; i++) {
        args[i].ctx = ctx;
        args[i].index = (int)i;
    }
    created = 0;
    for (i = 0; i < KK_CONCURRENCY_THREADS; i++) {
        if (pthread_create(&threads[i], NULL, kk_thread_independent_runtime, &args[i]) != 0) {
            ctx->symbol = "kk_runtime_create";
            kk_fail(ctx, "concurrency_independent_pthread_create", (const uint8_t *)"", 0);
            break;
        }
        created++;
    }
    for (i = 0; i < (size_t)created; i++) {
        pthread_join(threads[i], NULL);
    }
    if (!kk_report_thread_failures(ctx, args, KK_CONCURRENCY_THREADS)) {
        return 0;
    }

    /* (b) Serialized shared runtime/session under one pthread mutex. */
    memset(&err, 0, sizeof(err));
    shared_rt = kk_runtime_create((const uint8_t *)ctx->data_dir, strlen(ctx->data_dir),
                                  (const uint8_t *)ctx->scratch_user_dir,
                                  strlen(ctx->scratch_user_dir),
                                  (const uint8_t *)"zh_HK", 5, &err);
    if (shared_rt == NULL) {
        ctx->symbol = "kk_runtime_create";
        kk_fail(ctx, "concurrency_shared_runtime_create_failed", err.ptr, err.len);
        kk_bytes_free(err);
        return 0;
    }
    kk_bytes_free(err);
    shared_session = kk_session_create();
    if (shared_session == NULL) {
        kk_runtime_destroy(shared_rt);
        ctx->symbol = "kk_session_create";
        kk_fail(ctx, "concurrency_shared_session_create_null", (const uint8_t *)"", 0);
        return 0;
    }
    kk_session_activate(shared_session, shared_rt);
    memset(args, 0, sizeof(args));
    for (i = 0; i < KK_CONCURRENCY_THREADS; i++) {
        args[i].ctx = ctx;
        args[i].index = (int)i;
        args[i].mutex = &serial_mutex;
        args[i].shared_rt = shared_rt;
        args[i].shared_session = shared_session;
    }
    created = 0;
    for (i = 0; i < KK_CONCURRENCY_THREADS; i++) {
        if (pthread_create(&threads[i], NULL, kk_thread_serialized_runtime, &args[i]) != 0) {
            ctx->symbol = "kk_session_handle_key";
            kk_fail(ctx, "concurrency_serialized_pthread_create", (const uint8_t *)"", 0);
            break;
        }
        created++;
    }
    for (i = 0; i < (size_t)created; i++) {
        pthread_join(threads[i], NULL);
    }
    kk_session_deactivate(shared_session, shared_rt);
    kk_session_destroy(shared_session);
    kk_runtime_destroy(shared_rt);
    pthread_mutex_destroy(&serial_mutex);
    if (!kk_report_thread_failures(ctx, args, KK_CONCURRENCY_THREADS)) {
        return 0;
    }

    /* (c) Concurrent independent phrase DBs and plist handles. */
    memset(args, 0, sizeof(args));
    for (i = 0; i < KK_CONCURRENCY_THREADS; i++) {
        args[i].ctx = ctx;
        args[i].index = (int)i;
    }
    created = 0;
    for (i = 0; i < KK_CONCURRENCY_THREADS; i++) {
        if (pthread_create(&threads[i], NULL, kk_thread_phrase_plist, &args[i]) != 0) {
            ctx->symbol = "kk_phrase_get_count";
            kk_fail(ctx, "concurrency_phrase_pthread_create", (const uint8_t *)"", 0);
            break;
        }
        created++;
    }
    for (i = 0; i < (size_t)created; i++) {
        pthread_join(threads[i], NULL);
    }
    if (!kk_report_thread_failures(ctx, args, KK_CONCURRENCY_THREADS)) {
        return 0;
    }

    /* (d) Concurrent duplicate/invalid kk_bytes_free safety (no concurrent allocations). */
    shared_bytes = kk_sqlite_runtime_version();
    if (!kk_bytes_struct_ok(shared_bytes) || shared_bytes.len == 0) {
        kk_bytes_free(shared_bytes);
        ctx->symbol = "kk_bytes_free";
        kk_fail(ctx, "concurrency_bytes_free_setup_invalid", (const uint8_t *)"", 0);
        return 0;
    }
    memset(args, 0, sizeof(args));
    for (i = 0; i < KK_CONCURRENCY_THREADS; i++) {
        args[i].ctx = ctx;
        args[i].index = (int)i;
        args[i].shared_bytes = shared_bytes;
    }
    created = 0;
    for (i = 0; i < KK_CONCURRENCY_THREADS; i++) {
        if (pthread_create(&threads[i], NULL, kk_thread_bytes_free, &args[i]) != 0) {
            ctx->symbol = "kk_bytes_free";
            kk_fail(ctx, "concurrency_bytes_free_pthread_create", (const uint8_t *)"", 0);
            break;
        }
        created++;
    }
    for (i = 0; i < (size_t)created; i++) {
        pthread_join(threads[i], NULL);
    }
    if (created == 0) {
        kk_bytes_free(shared_bytes);
    }
    return kk_report_thread_failures(ctx, args, KK_CONCURRENCY_THREADS);
}

/* ------------------------------------------------------------------------- */
/* Env parsing and setup                                                     */
/* ------------------------------------------------------------------------- */

static int kk_parse_u64_env(const char *name, const char *raw, uint64_t *out) {
    const char *p = raw;
    int base = 10;
    char *end = NULL;
    unsigned long long value;
    if (raw == NULL || raw[0] == '\0' || isspace((unsigned char)raw[0]) ||
        raw[0] == '-' || raw[0] == '+') {
        return 0;
    }
    if (raw[0] == '0' && (raw[1] == 'x' || raw[1] == 'X')) {
        base = 16;
        p = raw + 2;
        if (p[0] == '\0') {
            return 0;
        }
    }
    {
        const char *q = p;
        for (; *q != '\0'; q++) {
            if (base == 16) {
                if (!isxdigit((unsigned char)*q)) {
                    return 0;
                }
            } else {
                if (!isdigit((unsigned char)*q)) {
                    return 0;
                }
            }
        }
    }
    errno = 0;
    value = strtoull(p, &end, base);
    if (errno == ERANGE || end == p || *end != '\0') {
        return 0;
    }
    (void)name;
    *out = (uint64_t)value;
    return 1;
}

static int kk_parse_config(uint64_t *seed, uint64_t *iterations, int *regression_only) {
    const char *seed_raw = getenv("KK_FUZZ_SEED");
    const char *iter_raw = getenv("KK_FUZZ_ITERATIONS");
    const char *reg_raw = getenv("KK_FUZZ_REGRESSION_ONLY");
    *seed = KK_DEFAULT_SEED;
    *iterations = KK_DEFAULT_ITERATIONS;
    *regression_only = 0;
    if (seed_raw != NULL && seed_raw[0] != '\0') {
        if (!kk_parse_u64_env("KK_FUZZ_SEED", seed_raw, seed)) {
            fprintf(stderr, "[FAIL] invalid KK_FUZZ_SEED: %s\n", seed_raw);
            return 0;
        }
    }
    if (iter_raw != NULL && iter_raw[0] != '\0') {
        if (!kk_parse_u64_env("KK_FUZZ_ITERATIONS", iter_raw, iterations)) {
            fprintf(stderr, "[FAIL] invalid KK_FUZZ_ITERATIONS: %s\n", iter_raw);
            return 0;
        }
        if (*iterations > KK_MAX_ITERATIONS) {
            fprintf(stderr, "[FAIL] invalid KK_FUZZ_ITERATIONS: %s exceeds hard cap %" PRIu64 "\n",
                    iter_raw, (uint64_t)KK_MAX_ITERATIONS);
            return 0;
        }
    }
    if (reg_raw != NULL && reg_raw[0] != '\0') {
        if (strcmp(reg_raw, "1") == 0) {
            *regression_only = 1;
        } else if (strcmp(reg_raw, "0") == 0) {
            *regression_only = 0;
        } else {
            fprintf(stderr, "[FAIL] invalid KK_FUZZ_REGRESSION_ONLY: %s\n", reg_raw);
            return 0;
        }
    }
    return 1;
}

static int kk_mkdir_p(const char *path) {
    char tmp[KK_MAX_PATH];
    size_t len = strlen(path);
    size_t i;
    if (len == 0 || len >= sizeof(tmp)) {
        return 0;
    }
    memcpy(tmp, path, len + 1);
    for (i = 1; i < len; i++) {
        if (tmp[i] == '/') {
            tmp[i] = '\0';
            if (mkdir(tmp, 0700) != 0 && errno != EEXIST) {
                return 0;
            }
            tmp[i] = '/';
        }
    }
    if (mkdir(tmp, 0700) != 0 && errno != EEXIST) {
        return 0;
    }
    return 1;
}

static int kk_setup_context(KkHarnessCtx *ctx, const char *data_dir, const char *user_dir) {
    struct stat st;
    int attempt;
    int made_dir = 0;
    KkBytes err;

    if (stat(user_dir, &st) != 0 || !S_ISDIR(st.st_mode)) {
        fprintf(stderr, "[FAIL] C ABI property harness: temp user dir does not exist\n");
        return 0;
    }
    for (attempt = 0; attempt < 1000; attempt++) {
        if (!kk_pathf(ctx->work_dir, sizeof(ctx->work_dir), "%s/kk-prop-%ld-%d",
                      user_dir, (long)getpid(), attempt)) {
            fprintf(stderr, "[FAIL] C ABI property harness: work dir path too long\n");
            return 0;
        }
        if (mkdir(ctx->work_dir, 0700) == 0) {
            made_dir = 1;
            break;
        }
        if (errno != EEXIST) {
            break;
        }
    }
    if (!made_dir) {
        fprintf(stderr, "[FAIL] C ABI property harness: failed to create work dir\n");
        ctx->work_dir[0] = '\0';
        return 0;
    }
    ctx->data_dir = data_dir;
    if (!kk_pathf(ctx->scratch_user_dir, sizeof(ctx->scratch_user_dir), "%s/rt_user",
                  ctx->work_dir) ||
        !kk_pathf(ctx->phrase_db, sizeof(ctx->phrase_db), "%s/phrase.db", ctx->work_dir) ||
        !kk_pathf(ctx->dir_path, sizeof(ctx->dir_path), "%s", ctx->work_dir) ||
        !kk_pathf(ctx->missing_db_path, sizeof(ctx->missing_db_path),
                  "%s/missing subdir/中文/😀/x.db", ctx->work_dir) ||
        !kk_pathf(ctx->weird_db, sizeof(ctx->weird_db),
                  "%s/sp ace/中文/😀/../phrase weird.db", ctx->work_dir) ||
        !kk_pathf(ctx->plist_path, sizeof(ctx->plist_path), "%s/test.plist", ctx->work_dir) ||
        !kk_pathf(ctx->weird_plist_path, sizeof(ctx->weird_plist_path),
                  "%s/sp ace/中文/😀/../weird 選項.plist", ctx->work_dir) ||
        !kk_pathf(ctx->malformed_plist_file, sizeof(ctx->malformed_plist_file),
                  "%s/malformed.plist", ctx->work_dir) ||
        !kk_pathf(ctx->import_valid_file, sizeof(ctx->import_valid_file),
                  "%s/import_valid.txt", ctx->work_dir) ||
        !kk_pathf(ctx->malformed_import_file, sizeof(ctx->malformed_import_file),
                  "%s/import_malformed.txt", ctx->work_dir) ||
        !kk_pathf(ctx->generated_import_file, sizeof(ctx->generated_import_file),
                  "%s/import_generated.txt", ctx->work_dir) ||
        !kk_pathf(ctx->weird_export_file, sizeof(ctx->weird_export_file),
                  "%s/sp ace/中文/😀/../export weird 😀.txt", ctx->work_dir) ||
        !kk_pathf(ctx->sys_db, sizeof(ctx->sys_db), "%s/Databases/KeyKeyLexicon.klm",
                  data_dir)) {
        fprintf(stderr, "[FAIL] C ABI property harness: derived path too long\n");
        return 0;
    }

    if (!kk_mkdir_p(ctx->scratch_user_dir)) {
        fprintf(stderr, "[FAIL] C ABI property harness: failed to create work dirs\n");
        return 0;
    }
    {
        char weird_dir[KK_MAX_PATH];
        char weird_dir2[KK_MAX_PATH];
        if (!kk_pathf(weird_dir, sizeof(weird_dir), "%s/sp ace/中文/😀", ctx->work_dir) ||
            !kk_pathf(weird_dir2, sizeof(weird_dir2), "%s/sp ace/中文", ctx->work_dir) ||
            !kk_mkdir_p(weird_dir) || !kk_mkdir_p(weird_dir2)) {
            fprintf(stderr, "[FAIL] C ABI property harness: failed to create weird path dirs\n");
            return 0;
        }
    }
    if (!kk_write_file(ctx->import_valid_file,
                       (const uint8_t *)"測試\tnewyale:caak,si\n",
                       (size_t)sizeof("測試\tnewyale:caak,si\n") - 1u) ||
        !kk_write_file(ctx->malformed_import_file,
                       (const uint8_t *)"MJSR version 1.0.0\n<database>\nzz\n</database>\n",
                       (size_t)sizeof("MJSR version 1.0.0\n<database>\nzz\n</database>\n") - 1u) ||
        !kk_write_file(ctx->malformed_plist_file, kk_bytes_malformed_cin,
                       sizeof(kk_bytes_malformed_cin))) {
        fprintf(stderr, "[FAIL] C ABI property harness: failed to write fixture files\n");
        return 0;
    }
    memset(&err, 0, sizeof(err));
    ctx->rt = kk_runtime_create((const uint8_t *)data_dir, strlen(data_dir),
                                (const uint8_t *)ctx->scratch_user_dir,
                                strlen(ctx->scratch_user_dir),
                                (const uint8_t *)"zh_HK", 5, &err);
    if (ctx->rt == NULL) {
        fprintf(stderr, "[FAIL] C ABI property harness: runtime create failed: %.*s\n",
                (int)err.len, err.ptr != NULL ? (const char *)err.ptr : "");
        kk_bytes_free(err);
        return 0;
    }
    kk_bytes_free(err);
    ctx->session = kk_session_create();
    if (ctx->session == NULL) {
        fprintf(stderr, "[FAIL] C ABI property harness: session create failed\n");
        return 0;
    }
    kk_session_activate(ctx->session, ctx->rt);
    if (!kk_phrase_seed_db(ctx, "setup_phrase_seed_db_failed")) {
        return 0;
    }
    if (!kk_phrase_seed_exclusion(ctx, "setup_phrase_seed_exclusion_failed")) {
        return 0;
    }
    return 1;
}

int main(int argc, char **argv) {
    KkHarnessCtx ctx;
    uint64_t seed = KK_DEFAULT_SEED;
    uint64_t iterations = KK_DEFAULT_ITERATIONS;
    int regression_only = 0;
    int ok = 0;

    memset(&ctx, 0, sizeof(ctx));
    kk_init_corpus();
    if (!kk_parse_config(&seed, &iterations, &regression_only)) {
        return 2;
    }
    if (argc < 3) {
        fprintf(stderr,
                "[FAIL] C ABI property harness: expected <repo_data_dir> <temp_user_dir>\n");
        return 2;
    }
    ctx.seed = seed;
    ctx.iterations = iterations;
    ctx.regression_only = regression_only;
    ctx.input_buf = (uint8_t *)malloc(KK_MAX_INPUT);
    if (ctx.input_buf == NULL) {
        fprintf(stderr, "[FAIL] C ABI property harness: input buffer allocation failed\n");
        return 2;
    }
    if (!kk_setup_context(&ctx, argv[1], argv[2])) {
        goto cleanup;
    }
    if (!kk_validate_case_table(&ctx)) {
        goto cleanup;
    }
    if (!kk_run_fixed_table(&ctx)) {
        goto cleanup;
    }
    if (!kk_fixed_regression_cases(&ctx)) {
        goto cleanup;
    }
    if (!kk_run_regression_seeds(&ctx)) {
        goto cleanup;
    }
    if (!regression_only) {
        ctx.seed = seed;
        if (!kk_run_seed_iterations(&ctx, seed, (size_t)iterations)) {
            goto cleanup;
        }
    }
    if (!kk_run_concurrency(&ctx)) {
        goto cleanup;
    }
    ok = 1;

cleanup:
    if (ctx.session != NULL) {
        if (ctx.rt != NULL) {
            kk_session_deactivate(ctx.session, ctx.rt);
        }
        kk_session_destroy(ctx.session);
        ctx.session = NULL;
    }
    if (ctx.rt != NULL) {
        kk_runtime_destroy(ctx.rt);
        ctx.rt = NULL;
    }
    if (ctx.work_dir[0] != '\0') {
        kk_rm_rf(ctx.work_dir);
    }
    free(ctx.input_buf);
    if (!ok) {
        return 1;
    }
    printf("[PASS] C ABI property harness (seed=0x%016" PRIx64
           " iterations=%" PRIu64 " symbols=%zu concurrency=ok)\n",
           seed, iterations, KK_SYMBOL_CASE_COUNT);
    return 0;
}
