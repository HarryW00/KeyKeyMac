/*
 * kk_abi_smoke.c — C99 C ABI smoke harness for KeyKeyMac EngineRust.
 *
 * Compiled against the public header `include/keykey_engine_ffi.h` and linked
 * against `libkeykey_engine.a`, catching header/export drift and C call-site
 * ABI mismatches from a real C consumer.
 *
 * Usage: kk_abi_smoke <repo_data_dir> <writable_temp_user_dir>
 *   argv[1] must contain Databases/KeyKeyLexicon.klm
 *   argv[2] is a writable temporary directory (never the repo)
 */

#include "keykey_engine_ffi.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

static int fail(const char *reason) {
    fprintf(stderr, "[FAIL] C ABI smoke: %s\n", reason);
    return 1;
}

static int bytes_eq_str(KkBytes b, const char *expected) {
    size_t n = strlen(expected);
    if (b.ptr == NULL) {
        return n == 0 && b.len == 0;
    }
    return b.len == n && memcmp(b.ptr, expected, n) == 0;
}

static int bytes_printable_ascii(KkBytes b) {
    size_t i;
    if (b.len == 0) {
        return 0;
    }
    for (i = 0; i < b.len; i++) {
        uint8_t c = b.ptr[i];
        if (c < 0x20 || c > 0x7e) {
            return 0;
        }
    }
    return 1;
}

static int expect_empty_bytes(KkBytes b, const char *label) {
    if (b.len != 0) {
        fprintf(stderr, "[FAIL] C ABI smoke: expected empty bytes for %s (len=%zu)\n",
                label, b.len);
        kk_bytes_free(b);
        return 0;
    }
    kk_bytes_free(b);
    return 1;
}

int main(int argc, char **argv) {
    const char *data_dir;
    const char *user_dir;
    char phrase_db[1024];
    char plist_path[1024];
    char bad_data_dir[1024];
    KkBytes b;
    KkBytes err;
    KkRuntime *rt = NULL;
    KkSession *s = NULL;
    KkPlist *p = NULL;
    int rc = 0;

    if (argc < 3) {
        return fail("expected <repo_data_dir> <temp_user_dir> arguments");
    }
    data_dir = argv[1];
    user_dir = argv[2];

    {
        struct stat st;
        if (stat(user_dir, &st) != 0 || !S_ISDIR(st.st_mode)) {
            return fail("argv[2] temp user dir does not exist");
        }
    }

    /* 1. Diagnostics / memory */
    b = kk_sqlite_runtime_version();
    if (!bytes_printable_ascii(b)) {
        kk_bytes_free(b);
        return fail("kk_sqlite_runtime_version returned empty/non-printable bytes");
    }
    kk_bytes_free(b);

    /* 2. Bopomofo compose (valid + malformed UTF-8) */
    b = kk_compose_bopomofo_keys((const uint8_t *)"Standard", 8,
                                 (const uint8_t *)"su3", 3);
    if (b.len == 0) {
        kk_bytes_free(b);
        return fail("kk_compose_bopomofo_keys returned empty bytes");
    }
    kk_bytes_free(b);
    {
        const uint8_t invalid_utf8[3] = {0xFF, 0xFE, 0x80};
        b = kk_compose_bopomofo_keys(invalid_utf8, 3, invalid_utf8, 3);
        kk_bytes_free(b);
        b = kk_compose_bopomofo_keys(NULL, 16, (const uint8_t *)"su3", 3);
        kk_bytes_free(b);
        b = kk_compose_bopomofo_keys((const uint8_t *)"Standard", 8, NULL, 0);
        kk_bytes_free(b);
    }

    /* 3. Runtime lifecycle */
    memset(&err, 0, sizeof(err));
    rt = kk_runtime_create((const uint8_t *)data_dir, strlen(data_dir),
                           (const uint8_t *)user_dir, strlen(user_dir),
                           (const uint8_t *)"zh_HK", 5,
                           &err);
    if (rt == NULL) {
        kk_bytes_free(err);
        return fail("kk_runtime_create failed with valid repo data dir");
    }

    b = kk_runtime_database_version(rt);
    if (b.len == 0) {
        kk_bytes_free(b);
        return fail("kk_runtime_database_version returned empty bytes");
    }
    kk_bytes_free(b);

    b = kk_runtime_get_appearance(rt);
    if (b.len == 0) {
        kk_bytes_free(b);
        return fail("kk_runtime_get_appearance returned empty bytes");
    }
    kk_bytes_free(b);

    b = kk_runtime_available_ims(rt);
    if (b.len == 0) {
        kk_bytes_free(b);
        return fail("kk_runtime_available_ims returned empty bytes");
    }
    kk_bytes_free(b);

    b = kk_runtime_primary_im(rt);
    if (b.len == 0) {
        kk_bytes_free(b);
        return fail("kk_runtime_primary_im returned empty bytes");
    }
    kk_bytes_free(b);

    /* Invalid data dir: NULL handle + non-empty error message. */
    snprintf(bad_data_dir, sizeof(bad_data_dir), "%s/no_such_data_dir", user_dir);
    memset(&err, 0, sizeof(err));
    {
        KkRuntime *bad = kk_runtime_create((const uint8_t *)bad_data_dir, strlen(bad_data_dir),
                                           (const uint8_t *)user_dir, strlen(user_dir),
                                           (const uint8_t *)"zh_HK", 5,
                                           &err);
        if (bad != NULL) {
            kk_runtime_destroy(bad);
            kk_bytes_free(err);
            return fail("kk_runtime_create succeeded with invalid data dir");
        }
        if (err.len == 0 || err.ptr == NULL) {
            kk_bytes_free(err);
            return fail("kk_runtime_create failure did not populate error bytes");
        }
        kk_bytes_free(err);
    }

    /* Null runtime getters return empty defaults. */
    if (!expect_empty_bytes(kk_runtime_database_version(NULL), "database_version(NULL)")) {
        rc = 1;
        goto cleanup;
    }
    if (kk_runtime_is_mmap_active(NULL) != 0 ||
        kk_runtime_unigram_count(NULL) != 0 ||
        kk_runtime_bigram_count(NULL) != 0) {
        rc = fail("null runtime counters must be 0");
        goto cleanup;
    }
    if (!expect_empty_bytes(kk_runtime_get_appearance(NULL), "get_appearance(NULL)")) {
        rc = 1;
        goto cleanup;
    }

    /* 4. Session lifecycle */
    s = kk_session_create();
    if (s == NULL) {
        rc = fail("kk_session_create returned NULL");
        goto cleanup;
    }
    kk_session_activate(NULL, rt);
    kk_session_activate(s, NULL);
    kk_session_deactivate(NULL, rt);
    kk_session_deactivate(s, NULL);
    kk_session_destroy(NULL);

    kk_session_activate(s, rt);
    if (!expect_empty_bytes(kk_session_residue_text(NULL, rt), "residue_text(NULL, rt)")) {
        rc = 1;
        goto cleanup;
    }
    b = kk_session_residue_text(s, rt);
    kk_bytes_free(b);
    b = kk_session_shift_toggle_raw_text(s, rt);
    kk_bytes_free(b);

    kk_session_test_key(s, rt, 0, 0);
    kk_session_note_passthrough_key(s, KK_KEY_BACKSPACE, 0);

    b = kk_session_handle_key(s, rt, 0, KK_MOD_DIRECT_TEXT,
                              (const uint8_t *)"abc", 3);
    if (b.len == 0) {
        kk_bytes_free(b);
        rc = fail("kk_session_handle_key direct ASCII returned empty snapshot");
        goto cleanup;
    }
    kk_bytes_free(b);

    b = kk_session_handle_key(s, rt, 0, KK_MOD_DIRECT_TEXT, NULL, 0);
    if (b.len == 0) {
        kk_bytes_free(b);
        rc = fail("kk_session_handle_key null direct pointer returned empty snapshot");
        goto cleanup;
    }
    kk_bytes_free(b);

    b = kk_session_snapshot(s, rt, 1);
    if (b.len == 0) {
        kk_bytes_free(b);
        rc = fail("kk_session_snapshot returned empty bytes");
        goto cleanup;
    }
    kk_bytes_free(b);

    b = kk_session_cancel_candidates(s, rt);
    if (b.len == 0) {
        kk_bytes_free(b);
        rc = fail("kk_session_cancel_candidates returned empty snapshot");
        goto cleanup;
    }
    kk_bytes_free(b);

    b = kk_session_commit_direct(s, rt, (const uint8_t *)"hi", 2);
    kk_bytes_free(b);

    if (!expect_empty_bytes(kk_session_handle_key(NULL, rt, 0, KK_MOD_DIRECT_TEXT,
                                                  (const uint8_t *)"a", 1),
                            "handle_key(NULL, ...)")) {
        rc = 1;
        goto cleanup;
    }

    kk_session_deactivate(s, rt);
    kk_session_destroy(s);
    s = NULL;

    /* 5. Phrase DB + plist temp files under argv[2] */
    snprintf(phrase_db, sizeof(phrase_db), "%s/c_phrase.db", user_dir);
    if (kk_phrase_get_count((const uint8_t *)phrase_db, strlen(phrase_db)) < -1) {
        rc = fail("kk_phrase_get_count returned out-of-range default");
        goto cleanup;
    }
    {
        int added;
        if (kk_phrase_get_count(NULL, 0) < -1) {
            rc = fail("kk_phrase_get_count(NULL, 0) out-of-range");
            goto cleanup;
        }
        added = kk_phrase_add_or_update((const uint8_t *)phrase_db, strlen(phrase_db),
                                        (const uint8_t *)"測試", strlen("測試"),
                                        (const uint8_t *)"newyale:caak,si", 15);
        if (added != 0 && added != 1) {
            rc = fail("kk_phrase_add_or_update returned unexpected value");
            goto cleanup;
        }
        if (added == 1) {
            int count = kk_phrase_get_count((const uint8_t *)phrase_db, strlen(phrase_db));
            if (count < 1) {
                rc = fail("kk_phrase_get_count < 1 after successful add");
                goto cleanup;
            }
            b = kk_phrase_get_row((const uint8_t *)phrase_db, strlen(phrase_db), 0);
            if (b.len == 0) {
                kk_bytes_free(b);
                rc = fail("kk_phrase_get_row returned empty bytes after add");
                goto cleanup;
            }
            kk_bytes_free(b);
            b = kk_phrase_get_all((const uint8_t *)phrase_db, strlen(phrase_db));
            if (b.len == 0) {
                kk_bytes_free(b);
                rc = fail("kk_phrase_get_all returned empty bytes after add");
                goto cleanup;
            }
            kk_bytes_free(b);
            (void)kk_phrase_delete_phrase((const uint8_t *)phrase_db, strlen(phrase_db),
                                          (const uint8_t *)"測試", strlen("測試"),
                                          (const uint8_t *)"newyale:caak,si", 15);
        }
        if (!expect_empty_bytes(kk_phrase_get_row(NULL, 0, 0), "phrase_get_row(NULL, 0, 0)")) {
            rc = 1;
            goto cleanup;
        }
        b = kk_phrase_get_exclusion_row((const uint8_t *)phrase_db, strlen(phrase_db), 0);
        kk_bytes_free(b);
        if (kk_phrase_get_exclusion_count((const uint8_t *)phrase_db, strlen(phrase_db)) < -1) {
            rc = fail("kk_phrase_get_exclusion_count out-of-range");
            goto cleanup;
        }
    }

    snprintf(plist_path, sizeof(plist_path), "%s/c_test.plist", user_dir);
    p = kk_plist_open((const uint8_t *)plist_path, strlen(plist_path), 0);
    if (p == NULL) {
        rc = fail("kk_plist_open returned NULL");
        goto cleanup;
    }
    kk_plist_set_string(p, (const uint8_t *)"TestKey", 7,
                        (const uint8_t *)"TestValue", 9);
    b = kk_plist_get_string(p, (const uint8_t *)"TestKey", 7);
    if (!bytes_eq_str(b, "TestValue")) {
        kk_bytes_free(b);
        rc = fail("kk_plist_get_string did not return TestValue");
        goto cleanup;
    }
    kk_bytes_free(b);
    if (kk_plist_write(p) == 0) {
        rc = fail("kk_plist_write returned 0");
        goto cleanup;
    }
    kk_plist_destroy(p);
    p = NULL;
    kk_plist_destroy(NULL);

    p = kk_plist_open((const uint8_t *)plist_path, strlen(plist_path), 1);
    if (p == NULL) {
        rc = fail("kk_plist_open(read_if_exists=1) returned NULL");
        goto cleanup;
    }
    b = kk_plist_get_string(p, (const uint8_t *)"TestKey", 7);
    if (!bytes_eq_str(b, "TestValue")) {
        kk_bytes_free(b);
        rc = fail("reopened plist did not persist TestValue");
        goto cleanup;
    }
    kk_bytes_free(b);
    kk_plist_destroy(p);
    p = NULL;

    /* Null plist handle paths. */
    kk_plist_set_string(NULL, (const uint8_t *)"K", 1, (const uint8_t *)"V", 1);
    if (kk_plist_write(NULL) != 0) {
        rc = fail("kk_plist_write(NULL) must return 0");
        goto cleanup;
    }
    if (!expect_empty_bytes(kk_plist_get_string(NULL, (const uint8_t *)"K", 1),
                            "plist_get_string(NULL, ...)")) {
        rc = 1;
        goto cleanup;
    }

    /* 6. Repeated free / invalid struct free */
    b = kk_sqlite_runtime_version();
    {
        KkBytes copy = b;
        kk_bytes_free(b);
        kk_bytes_free(copy);
    }
    {
        KkBytes zero;
        memset(&zero, 0, sizeof(zero));
        kk_bytes_free(zero);
    }
    {
        uint8_t stack_byte = 1;
        KkBytes bad;
        bad.ptr = &stack_byte;
        bad.len = 10;
        bad.cap = 1;
        kk_bytes_free(bad);
        bad.ptr = NULL;
        bad.len = 5;
        bad.cap = 10;
        kk_bytes_free(bad);
    }

cleanup:
    if (s != NULL) {
        kk_session_destroy(s);
    }
    if (p != NULL) {
        kk_plist_destroy(p);
    }
    if (rt != NULL) {
        kk_runtime_destroy(rt);
    }
    if (rc != 0) {
        return rc;
    }
    printf("[PASS] C ABI smoke\n");
    return 0;
}
