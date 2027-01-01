//! Two-layer C ABI smoke test suite — Rust integration layer.
//!
//! Calls the exported `extern "C"` symbols in `keykey_engine::ffi` directly as
//! a C consumer would, using only `std`. Covers memory/diagnostics, runtime
//! lifecycle, session lifecycle, phrase bridge, and plist bridge, plus a
//! source-level panic-containment invariant and header/export parity check.

use std::collections::BTreeSet;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use keykey_engine::ffi::*;

// ---------------------------------------------------------------------------
// Helpers: temp dirs, wire decode, KkBytes
// ---------------------------------------------------------------------------

struct TempDir {
    path: PathBuf,
}

impl TempDir {
    fn new(tag: &str) -> Self {
        static SEQ: AtomicU64 = AtomicU64::new(0);
        let n = SEQ.fetch_add(1, Ordering::SeqCst);
        let path = std::env::temp_dir().join(format!(
            "kk_ffi_abi_smoke_{}_{}_{}",
            std::process::id(),
            tag,
            n
        ));
        let _ = fs::remove_dir_all(&path);
        fs::create_dir_all(&path).expect("create temp user dir");
        Self { path }
    }

    fn path(&self) -> &Path {
        &self.path
    }

    fn path_str(&self) -> &str {
        self.path.to_str().expect("temp path is UTF-8")
    }

    fn path_bytes(&self) -> &[u8] {
        self.path_str().as_bytes()
    }
}

impl Drop for TempDir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.path);
    }
}

fn repo_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("EngineRust has repo root parent")
        .to_path_buf()
}

fn repo_root_bytes(root: &Path) -> Vec<u8> {
    root.to_str().expect("repo root is UTF-8").as_bytes().to_vec()
}

fn empty_bytes() -> KkBytes {
    KkBytes {
        ptr: std::ptr::null_mut(),
        len: 0,
        cap: 0,
    }
}

fn bytes_slice(b: &KkBytes) -> &[u8] {
    if b.ptr.is_null() || b.len == 0 {
        return &[];
    }
    unsafe { std::slice::from_raw_parts(b.ptr, b.len) }
}

fn bytes_vec(b: &KkBytes) -> Vec<u8> {
    bytes_slice(b).to_vec()
}

fn read_u8(data: &[u8], pos: &mut usize) -> Option<u8> {
    let v = *data.get(*pos)?;
    *pos += 1;
    Some(v)
}

fn read_u32(data: &[u8], pos: &mut usize) -> Option<u32> {
    let end = pos.checked_add(4)?;
    let raw = data.get(*pos..end)?;
    *pos = end;
    Some(u32::from_le_bytes([raw[0], raw[1], raw[2], raw[3]]))
}

#[allow(dead_code)]
fn read_i32(data: &[u8], pos: &mut usize) -> Option<i32> {
    read_u32(data, pos).map(|v| v as i32)
}

fn read_string(data: &[u8], pos: &mut usize) -> Option<String> {
    let len = read_u32(data, pos)? as usize;
    let end = pos.checked_add(len)?;
    let raw = data.get(*pos..end)?;
    *pos = end;
    std::str::from_utf8(raw).ok().map(|s| s.to_string())
}

#[allow(dead_code)]
struct SnapshotInfo {
    handled: bool,
    state_changed: bool,
    beep: bool,
    committed_text: String,
    composing_text: String,
    cursor_index_utf16: u32,
    solid_highlight_ranges: Vec<(u32, u32)>,
    candidate_visible: bool,
    candidate_horizontal: bool,
    highlighted_candidate_index: u32,
    current_page: u32,
    page_count: u32,
    candidates_per_page: u32,
    candidates: Vec<String>,
    all_candidates: Vec<String>,
    selection_keys: String,
    tool_tip_text: String,
    reading_range_utf16: (u32, u32),
    candidate_in_control: bool,
    candidate_header: String,
    candidate_annotations: Vec<String>,
}

fn decode_snapshot(data: &[u8]) -> Option<(SnapshotInfo, usize)> {
    let mut pos = 0usize;
    let handled = read_u8(data, &mut pos)? != 0;
    let state_changed = read_u8(data, &mut pos)? != 0;
    let beep = read_u8(data, &mut pos)? != 0;
    let committed_text = read_string(data, &mut pos)?;
    let composing_text = read_string(data, &mut pos)?;
    let cursor_index_utf16 = read_u32(data, &mut pos)?;

    let range_count = read_u32(data, &mut pos)? as usize;
    if range_count > data.len() {
        return None;
    }
    let mut solid_highlight_ranges = Vec::with_capacity(range_count);
    for _ in 0..range_count {
        let st = read_u32(data, &mut pos)?;
        let len = read_u32(data, &mut pos)?;
        solid_highlight_ranges.push((st, len));
    }

    let candidate_visible = read_u8(data, &mut pos)? != 0;
    let candidate_horizontal = read_u8(data, &mut pos)? != 0;
    let highlighted_candidate_index = read_u32(data, &mut pos)?;
    let current_page = read_u32(data, &mut pos)?;
    let page_count = read_u32(data, &mut pos)?;
    let candidates_per_page = read_u32(data, &mut pos)?;

    let cand_count = read_u32(data, &mut pos)? as usize;
    if cand_count > data.len() {
        return None;
    }
    let mut candidates = Vec::with_capacity(cand_count);
    for _ in 0..cand_count {
        candidates.push(read_string(data, &mut pos)?);
    }

    let all_count = read_u32(data, &mut pos)? as usize;
    if all_count > data.len() {
        return None;
    }
    let mut all_candidates = Vec::with_capacity(all_count);
    for _ in 0..all_count {
        all_candidates.push(read_string(data, &mut pos)?);
    }

    let selection_keys = read_string(data, &mut pos)?;
    let tool_tip_text = read_string(data, &mut pos)?;
    let rr_start = read_u32(data, &mut pos)?;
    let rr_end = read_u32(data, &mut pos)?;
    let candidate_in_control = read_u8(data, &mut pos)? != 0;
    let candidate_header = read_string(data, &mut pos)?;

    let ann_count = read_u32(data, &mut pos)? as usize;
    if ann_count > data.len() {
        return None;
    }
    let mut candidate_annotations = Vec::with_capacity(ann_count);
    for _ in 0..ann_count {
        candidate_annotations.push(read_string(data, &mut pos)?);
    }

    Some((
        SnapshotInfo {
            handled,
            state_changed,
            beep,
            committed_text,
            composing_text,
            cursor_index_utf16,
            solid_highlight_ranges,
            candidate_visible,
            candidate_horizontal,
            highlighted_candidate_index,
            current_page,
            page_count,
            candidates_per_page,
            candidates,
            all_candidates,
            selection_keys,
            tool_tip_text,
            reading_range_utf16: (rr_start, rr_end),
            candidate_in_control,
            candidate_header,
            candidate_annotations,
        },
        pos,
    ))
}

fn assert_snapshot_plausible(data: &[u8]) {
    assert!(!data.is_empty(), "snapshot wire payload must be non-empty");
    let (snap, consumed) = decode_snapshot(data).expect("snapshot wire payload must decode");
    assert_eq!(consumed, data.len(), "snapshot wire payload consumed fully");
    assert!(
        snap.cursor_index_utf16 <= 256,
        "cursor index plausible: {}",
        snap.cursor_index_utf16
    );
    assert!(snap.current_page <= 1024);
    assert!(snap.page_count <= 1024);
    assert!(snap.candidates_per_page <= 4096);
    assert!(snap.candidates.len() <= 1024);
    assert!(snap.all_candidates.len() <= 100_000);
    assert!(snap.solid_highlight_ranges.len() <= 1024);
    assert!(snap.candidate_annotations.len() <= 1024);
}

fn create_valid_runtime(user: &TempDir, locale: &str) -> *mut KkRuntime {
    let root = repo_root();
    let data = repo_root_bytes(&root);
    let mut out_err = empty_bytes();
    let rt = kk_runtime_create(
        data.as_ptr(),
        data.len(),
        user.path_bytes().as_ptr(),
        user.path_bytes().len(),
        locale.as_bytes().as_ptr(),
        locale.len(),
        &mut out_err,
    );
    if rt.is_null() {
        let msg = String::from_utf8_lossy(bytes_slice(&out_err)).to_string();
        kk_bytes_free(out_err);
        panic!("valid runtime create failed: {msg}");
    }
    assert!(out_err.ptr.is_null(), "success must not populate out_err");
    rt
}

// ---------------------------------------------------------------------------
// 1. Diagnostics / memory
// ---------------------------------------------------------------------------

#[test]
fn sqlite_runtime_version_is_nonempty_utf8_and_freeable() {
    let v = kk_sqlite_runtime_version();
    assert!(!v.ptr.is_null());
    assert!(v.len > 0);
    let raw = bytes_vec(&v);
    let s = String::from_utf8(raw).expect("sqlite version is UTF-8");
    assert!(!s.is_empty());
    assert!(
        s.chars().all(|c| c.is_ascii_graphic() || c == '.'),
        "sqlite version printable: {s:?}"
    );
    kk_bytes_free(v);
}

#[test]
fn compose_bopomofo_valid_and_malformed_inputs() {
    let layout = b"Standard";
    let keys = b"su3";
    let out = kk_compose_bopomofo_keys(layout.as_ptr(), layout.len(), keys.as_ptr(), keys.len());
    let raw = bytes_vec(&out);
    let text = String::from_utf8(raw).expect("composed bopomofo is UTF-8");
    assert!(!text.is_empty(), "Standard/su3 must compose a syllable");
    kk_bytes_free(out);

    // Invalid layout falls back to a layout and still never panics.
    let bad_layout = b"NoSuchLayout";
    let out = kk_compose_bopomofo_keys(
        bad_layout.as_ptr(),
        bad_layout.len(),
        keys.as_ptr(),
        keys.len(),
    );
    let _ = bytes_vec(&out);
    kk_bytes_free(out);

    // Null pointer with non-zero length decodes as "" (Standard fallback), never panics.
    let out = kk_compose_bopomofo_keys(std::ptr::null(), 16, keys.as_ptr(), keys.len());
    let _ = bytes_vec(&out);
    kk_bytes_free(out);

    // Non-null pointer with zero length.
    let out = kk_compose_bopomofo_keys(layout.as_ptr(), 0, keys.as_ptr(), keys.len());
    let _ = bytes_vec(&out);
    kk_bytes_free(out);

    // Null keys pointer and zero keys length.
    let out = kk_compose_bopomofo_keys(layout.as_ptr(), layout.len(), std::ptr::null(), 0);
    let _ = bytes_vec(&out);
    kk_bytes_free(out);

    // Invalid UTF-8 input bytes.
    let invalid: [u8; 3] = [0xFF, 0xFE, 0x80];
    let out = kk_compose_bopomofo_keys(
        invalid.as_ptr(),
        invalid.len(),
        invalid.as_ptr(),
        invalid.len(),
    );
    let _ = bytes_vec(&out);
    kk_bytes_free(out);
}

#[test]
fn bytes_free_ignores_invalid_and_unregistered_structs() {
    // Null / empty struct.
    kk_bytes_free(empty_bytes());

    // Zeroed struct.
    kk_bytes_free(KkBytes {
        ptr: std::ptr::null_mut(),
        len: 0,
        cap: 0,
    });

    // Non-null pointer with cap == 0.
    let mut stack_byte: u8 = 7;
    kk_bytes_free(KkBytes {
        ptr: &mut stack_byte as *mut u8,
        len: 0,
        cap: 0,
    });

    // len > cap.
    kk_bytes_free(KkBytes {
        ptr: &mut stack_byte as *mut u8,
        len: 10,
        cap: 1,
    });

    // cap > isize::MAX.
    kk_bytes_free(KkBytes {
        ptr: &mut stack_byte as *mut u8,
        len: 1,
        cap: (isize::MAX as usize).saturating_add(1),
    });

    // Caller-owned, unregistered heap pointer must be a safe no-op: the Vec
    // must remain intact and drop normally afterwards.
    let owned = vec![1u8, 2, 3, 4, 5, 6, 7, 8];
    let ptr = owned.as_ptr() as *mut u8;
    let len = owned.len();
    let cap = owned.capacity();
    kk_bytes_free(KkBytes { ptr, len, cap });
    assert_eq!(owned, vec![1, 2, 3, 4, 5, 6, 7, 8]);
    drop(owned);
}

#[test]
fn immediate_repeated_free_of_valid_bytes_does_not_crash() {
    let v = kk_sqlite_runtime_version();
    assert!(!v.ptr.is_null());
    let copy = KkBytes {
        ptr: v.ptr,
        len: v.len,
        cap: v.cap,
    };
    kk_bytes_free(v);
    // Second free of the same (stale) struct must be a safe no-op.
    kk_bytes_free(copy);
}

// ---------------------------------------------------------------------------
// 2. Runtime lifecycle
// ---------------------------------------------------------------------------

#[test]
fn runtime_create_failure_populates_error_and_null_out_err_is_safe() {
    let user = TempDir::new("rt_fail");
    let bad_data = user.path().join("no_such_data_dir");
    let bad_data_bytes = bad_data.to_str().unwrap().as_bytes();
    let locale = b"zh_HK";
    let mut err = empty_bytes();
    let rt = kk_runtime_create(
        bad_data_bytes.as_ptr(),
        bad_data_bytes.len(),
        user.path_bytes().as_ptr(),
        user.path_bytes().len(),
        locale.as_ptr(),
        locale.len(),
        &mut err,
    );
    assert!(rt.is_null(), "invalid data dir must fail");
    assert!(!err.ptr.is_null(), "failure populates out_err");
    let msg = String::from_utf8(bytes_vec(&err)).expect("error message is UTF-8");
    assert!(!msg.is_empty());
    kk_bytes_free(err);

    // Null out_err with valid args: succeeds or fails, but never crashes.
    let root = repo_root();
    let data = repo_root_bytes(&root);
    let rt = kk_runtime_create(
        data.as_ptr(),
        data.len(),
        user.path_bytes().as_ptr(),
        user.path_bytes().len(),
        locale.as_ptr(),
        locale.len(),
        std::ptr::null_mut(),
    );
    if !rt.is_null() {
        kk_runtime_destroy(rt);
    }
}

#[test]
fn runtime_getters_and_setters_roundtrip() {
    let user = TempDir::new("rt_valid");
    let rt = create_valid_runtime(&user, "zh_HK");
    let root = repo_root();

    // Database version.
    let ver = kk_runtime_database_version(rt);
    let ver_s = String::from_utf8(bytes_vec(&ver)).expect("db version UTF-8");
    assert!(!ver_s.is_empty(), "database version non-empty");
    kk_bytes_free(ver);

    // mmap/counts.
    let _ = kk_runtime_is_mmap_active(rt);
    assert!(kk_runtime_unigram_count(rt) > 0, "unigram count sensible");
    let _ = kk_runtime_bigram_count(rt);

    // Appearance wire decode (at least first bool + theme string + font size).
    let appearance = kk_runtime_get_appearance(rt);
    let raw = bytes_vec(&appearance);
    assert!(!raw.is_empty());
    let mut pos = 0usize;
    let _horizontal_panel = read_u8(&raw, &mut pos).expect("appearance horizontal byte");
    let theme = read_string(&raw, &mut pos).expect("appearance theme string");
    assert!(!theme.is_empty(), "appearance theme should be non-empty");
    let font_size = read_u32(&raw, &mut pos).expect("appearance font size");
    assert!(font_size > 0 && font_size < 200, "font size {font_size}");
    kk_bytes_free(appearance);

    // Available IMs list decode.
    let ims = kk_runtime_available_ims(rt);
    let raw = bytes_vec(&ims);
    let mut pos = 0usize;
    let im_count = read_u32(&raw, &mut pos).expect("im count") as usize;
    assert!(im_count >= 1, "at least one available IM");
    let mut first_im_id: Option<String> = None;
    for i in 0..im_count {
        let id = read_string(&raw, &mut pos).expect("im identifier");
        let localized = read_string(&raw, &mut pos).expect("im localized name");
        let _suppressed = read_u8(&raw, &mut pos).expect("im suppressed flag");
        assert!(!id.is_empty(), "im identifier non-empty");
        assert!(!localized.is_empty(), "im localized name non-empty");
        if i == 0 {
            first_im_id = Some(id);
        }
    }
    kk_bytes_free(ims);

    // Primary IM and localized name.
    let primary = kk_runtime_primary_im(rt);
    let primary_s = String::from_utf8(bytes_vec(&primary)).expect("primary im UTF-8");
    assert!(!primary_s.is_empty());
    kk_bytes_free(primary);
    let primary_loc = kk_runtime_primary_im_localized(rt);
    let primary_loc_s = String::from_utf8(bytes_vec(&primary_loc)).expect("localized im UTF-8");
    assert!(!primary_loc_s.is_empty());
    kk_bytes_free(primary_loc);

    // set_primary_im valid/null/zero/invalid UTF-8.
    let valid_id = first_im_id.unwrap_or_else(|| primary_s.clone());
    let _ = kk_runtime_set_primary_im(rt, valid_id.as_ptr(), valid_id.len());
    assert_eq!(
        kk_runtime_set_primary_im(rt, std::ptr::null(), 0),
        0,
        "null primary im id rejected"
    );
    assert_eq!(
        kk_runtime_set_primary_im(rt, valid_id.as_ptr(), 0),
        0,
        "zero-length primary im id rejected"
    );
    let invalid_utf8: [u8; 3] = [0xFF, 0xFE, 0x80];
    assert_eq!(
        kk_runtime_set_primary_im(rt, invalid_utf8.as_ptr(), invalid_utf8.len()),
        0,
        "invalid UTF-8 primary im id rejected"
    );

    // cycle_next_im.
    let cycled = kk_runtime_cycle_next_im(rt);
    let cycled_s = String::from_utf8(bytes_vec(&cycled)).expect("cycled im UTF-8");
    assert!(!cycled_s.is_empty());
    kk_bytes_free(cycled);

    // Simplified Chinese toggle.
    let _ = kk_runtime_is_sc_enabled(rt);
    let _ = kk_runtime_toggle_sc(rt);
    let _ = kk_runtime_set_sc_enabled(rt, 1);
    assert_eq!(kk_runtime_is_sc_enabled(rt), 1);
    let _ = kk_runtime_set_sc_enabled(rt, 0);
    assert_eq!(kk_runtime_is_sc_enabled(rt), 0);

    // Reverse lookup.
    let active_rl = kk_runtime_active_reverse_lookup(rt);
    let _ = String::from_utf8(bytes_vec(&active_rl)).expect("reverse lookup UTF-8");
    kk_bytes_free(active_rl);
    let rl_ok = kk_runtime_set_reverse_lookup(
        rt,
        b"ReverseLookup-Test".as_ptr(),
        b"ReverseLookup-Test".len(),
    );
    assert!(rl_ok == 0 || rl_ok == 1);
    let after_rl = kk_runtime_active_reverse_lookup(rt);
    let after_rl_s = String::from_utf8(bytes_vec(&after_rl)).expect("reverse lookup UTF-8");
    if rl_ok == 1 {
        assert_eq!(after_rl_s, "ReverseLookup-Test");
    }
    kk_bytes_free(after_rl);
    // Malformed reverse lookup inputs are safe.
    let _ = kk_runtime_set_reverse_lookup(rt, std::ptr::null(), 0);
    let _ = kk_runtime_set_reverse_lookup(rt, invalid_utf8.as_ptr(), invalid_utf8.len());

    // Symbol categories decode.
    let cats = kk_runtime_symbol_categories(rt);
    let raw = bytes_vec(&cats);
    let mut pos = 0usize;
    let cat_count = read_u32(&raw, &mut pos).expect("symbol category count") as usize;
    for _ in 0..cat_count {
        let name = read_string(&raw, &mut pos).expect("category name");
        assert!(!name.is_empty());
        let _is_button_list = read_u8(&raw, &mut pos).expect("category button flag");
        let item_count = read_u32(&raw, &mut pos).expect("category item count") as usize;
        for _ in 0..item_count {
            let _item = read_string(&raw, &mut pos).expect("category item");
            let _label = read_string(&raw, &mut pos).expect("category label");
        }
    }
    kk_bytes_free(cats);

    // Output filters with valid/null/zero/invalid UTF-8 text.
    let filtered = kk_runtime_convert_output_filters(rt, b"abc".as_ptr(), 3);
    let filtered_s = String::from_utf8(bytes_vec(&filtered)).expect("filtered UTF-8");
    assert_eq!(filtered_s, "abc");
    kk_bytes_free(filtered);
    let f = kk_runtime_convert_output_filters(rt, std::ptr::null(), 0);
    assert_eq!(f.len, 0);
    kk_bytes_free(f);
    let f = kk_runtime_convert_output_filters(rt, b"abc".as_ptr(), 0);
    assert_eq!(f.len, 0);
    kk_bytes_free(f);
    let f = kk_runtime_convert_output_filters(rt, invalid_utf8.as_ptr(), invalid_utf8.len());
    assert_eq!(f.len, 0);
    kk_bytes_free(f);

    // check_reload with representative flags.
    let _ = kk_runtime_check_reload(rt, 0, 0);
    let _ = kk_runtime_check_reload(rt, 1, 0);

    kk_runtime_destroy(rt);

    // Destroying null repeatedly is safe.
    kk_runtime_destroy(std::ptr::null_mut());
    kk_runtime_destroy(std::ptr::null_mut());

    // Repo data dir still intact (we never write inside the repo).
    assert!(root.join("Databases/KeyKeyLexicon.klm").is_file());
}

#[test]
fn runtime_null_handle_returns_safe_defaults() {
    let null_rt: *const KkRuntime = std::ptr::null();
    let b = kk_runtime_database_version(null_rt);
    assert_eq!(b.len, 0);
    kk_bytes_free(b);
    assert_eq!(kk_runtime_is_mmap_active(null_rt), 0);
    assert_eq!(kk_runtime_unigram_count(null_rt), 0);
    assert_eq!(kk_runtime_bigram_count(null_rt), 0);
    let b = kk_runtime_get_appearance(null_rt);
    assert_eq!(b.len, 0);
    kk_bytes_free(b);
    let b = kk_runtime_available_ims(null_rt);
    assert_eq!(b.len, 0);
    kk_bytes_free(b);
    let b = kk_runtime_primary_im(null_rt);
    assert_eq!(b.len, 0);
    kk_bytes_free(b);
    let b = kk_runtime_primary_im_localized(null_rt);
    assert_eq!(b.len, 0);
    kk_bytes_free(b);
    let b = kk_runtime_active_reverse_lookup(null_rt);
    assert_eq!(b.len, 0);
    kk_bytes_free(b);
    let b = kk_runtime_symbol_categories(null_rt);
    assert_eq!(b.len, 0);
    kk_bytes_free(b);
    let b = kk_runtime_convert_output_filters(null_rt, b"x".as_ptr(), 1);
    assert_eq!(b.len, 0);
    kk_bytes_free(b);
    let b = kk_runtime_cycle_next_im(std::ptr::null_mut());
    assert_eq!(b.len, 0);
    kk_bytes_free(b);
    assert_eq!(kk_runtime_is_sc_enabled(null_rt), 0);
    assert_eq!(kk_runtime_toggle_sc(std::ptr::null_mut()), 0);
    assert_eq!(kk_runtime_set_sc_enabled(std::ptr::null_mut(), 1), 0);
    assert_eq!(
        kk_runtime_set_primary_im(std::ptr::null_mut(), b"x".as_ptr(), 1),
        0
    );
    assert_eq!(
        kk_runtime_set_reverse_lookup(std::ptr::null_mut(), b"x".as_ptr(), 1),
        0
    );
    assert_eq!(kk_runtime_check_reload(std::ptr::null_mut(), 1, 0), 0);
}

// ---------------------------------------------------------------------------
// 3. Session lifecycle
// ---------------------------------------------------------------------------

#[test]
fn session_lifecycle_and_handle_key_smoke() {
    let user = TempDir::new("sess");
    let rt = create_valid_runtime(&user, "zh_HK");
    let s = kk_session_create();
    assert!(!s.is_null());

    // Null combinations are safe.
    kk_session_destroy(std::ptr::null_mut());
    kk_session_destroy(std::ptr::null_mut());
    kk_session_activate(std::ptr::null_mut(), rt);
    kk_session_activate(s, std::ptr::null_mut());
    kk_session_deactivate(std::ptr::null_mut(), rt);
    kk_session_deactivate(s, std::ptr::null_mut());
    kk_session_clear(std::ptr::null_mut());
    let null_s: *const KkSession = std::ptr::null();
    assert_eq!(kk_session_is_composing(null_s), 0);
    assert_eq!(kk_session_is_candidate_visible(null_s), 0);
    for b in [
        kk_session_residue_text(null_s, rt),
        kk_session_shift_toggle_raw_text(null_s, rt),
        kk_session_dismiss_associated_if_any(std::ptr::null_mut(), rt),
        kk_session_handle_key(
            std::ptr::null_mut(),
            rt,
            0,
            0,
            b"a".as_ptr(),
            1,
        ),
        kk_session_handle_key(s, std::ptr::null_mut(), 0, 0, b"a".as_ptr(), 1),
        kk_session_highlight_candidate(std::ptr::null_mut(), rt, 0),
        kk_session_highlight_candidate(s, std::ptr::null_mut(), 0),
        kk_session_select_candidate(std::ptr::null_mut(), rt, 0),
        kk_session_select_candidate(s, std::ptr::null_mut(), 0),
        kk_session_change_page(std::ptr::null_mut(), rt, 1),
        kk_session_change_page(s, std::ptr::null_mut(), 1),
        kk_session_cancel_candidates(std::ptr::null_mut(), rt),
        kk_session_cancel_candidates(s, std::ptr::null_mut()),
        kk_session_commit_direct(std::ptr::null_mut(), rt, b"x".as_ptr(), 1),
        kk_session_commit_direct(s, std::ptr::null_mut(), b"x".as_ptr(), 1),
        kk_session_repeat_last_commit(std::ptr::null_mut(), rt),
        kk_session_repeat_last_commit(s, std::ptr::null_mut()),
        kk_session_snapshot(null_s, rt, 1),
        kk_session_snapshot(s, std::ptr::null(), 1),
    ] {
        assert_eq!(b.len, 0);
        kk_bytes_free(b);
    }
    assert_eq!(
        kk_session_test_key(std::ptr::null_mut(), rt, 0, 0),
        0
    );
    assert_eq!(kk_session_test_key(s, std::ptr::null_mut(), 0, 0), 0);
    kk_session_note_passthrough_key(std::ptr::null_mut(), 8, 0);

    // Valid activation and defaults.
    kk_session_activate(s, rt);
    assert_eq!(kk_session_is_composing(s), 0);
    assert_eq!(kk_session_is_candidate_visible(s), 0);

    let r = kk_session_residue_text(s, rt);
    let _ = String::from_utf8(bytes_vec(&r)).expect("residue UTF-8");
    kk_bytes_free(r);
    let r = kk_session_shift_toggle_raw_text(s, rt);
    let _ = String::from_utf8(bytes_vec(&r)).expect("shift toggle raw UTF-8");
    kk_bytes_free(r);

    let _ = kk_session_test_key(s, rt, 0, 0);
    kk_session_note_passthrough_key(s, 8, 0);

    // handle_key with direct ASCII bytes.
    let snap = kk_session_handle_key(s, rt, 0, 0x0080, b"abc".as_ptr(), 3);
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);

    // handle_key with null direct pointer, zero-length direct pointer, invalid UTF-8.
    let snap = kk_session_handle_key(s, rt, 0, 0x0080, std::ptr::null(), 0);
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);
    let snap = kk_session_handle_key(s, rt, 0, 0x0080, b"ignored".as_ptr(), 0);
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);
    let invalid_utf8: [u8; 3] = [0xFF, 0xFE, 0x80];
    let snap = kk_session_handle_key(s, rt, 0, 0x0080, invalid_utf8.as_ptr(), invalid_utf8.len());
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);

    let dismissed = kk_session_dismiss_associated_if_any(s, rt);
    if !dismissed.ptr.is_null() && dismissed.len > 0 {
        assert_snapshot_plausible(bytes_slice(&dismissed));
    }
    kk_bytes_free(dismissed);

    // Candidate/session mutation functions.
    let snap = kk_session_highlight_candidate(s, rt, 0);
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);
    let snap = kk_session_select_candidate(s, rt, 0);
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);
    let snap = kk_session_change_page(s, rt, 1);
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);
    let snap = kk_session_cancel_candidates(s, rt);
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);
    let snap = kk_session_commit_direct(s, rt, b"hi".as_ptr(), 2);
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);
    let snap = kk_session_commit_direct(s, rt, std::ptr::null(), 5);
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);
    let snap = kk_session_repeat_last_commit(s, rt);
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);
    let snap = kk_session_snapshot(s, rt, 1);
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);
    let snap = kk_session_snapshot(s, rt, 0);
    assert_snapshot_plausible(bytes_slice(&snap));
    kk_bytes_free(snap);

    kk_session_clear(s);
    kk_session_deactivate(s, rt);
    kk_session_destroy(s);
    kk_session_destroy(std::ptr::null_mut());
    kk_runtime_destroy(rt);
}

// ---------------------------------------------------------------------------
// 4. Phrase bridge
// ---------------------------------------------------------------------------

#[test]
fn phrase_bridge_malformed_paths_are_safe() {
    let invalid_utf8: [u8; 3] = [0xFF, 0xFE, 0x80];
    assert!(kk_phrase_get_count(std::ptr::null(), 0) <= i32::MAX);
    assert!(kk_phrase_get_count(std::ptr::null(), 64) <= i32::MAX);
    assert!(kk_phrase_get_count(invalid_utf8.as_ptr(), invalid_utf8.len()) <= i32::MAX);
    assert!(kk_phrase_get_exclusion_count(std::ptr::null(), 0) <= i32::MAX);

    for b in [
        kk_phrase_get_row(std::ptr::null(), 0, 0),
        kk_phrase_get_row(invalid_utf8.as_ptr(), invalid_utf8.len(), 0),
        kk_phrase_get_all(std::ptr::null(), 0),
        kk_phrase_get_all(invalid_utf8.as_ptr(), invalid_utf8.len()),
        kk_phrase_get_exclusion_row(std::ptr::null(), 0, 0),
        kk_phrase_get_exclusion_row(invalid_utf8.as_ptr(), invalid_utf8.len(), 0),
        kk_phrase_get_readings_for_char(std::ptr::null(), 0, std::ptr::null(), 0),
        kk_phrase_get_readings_for_char(
            invalid_utf8.as_ptr(),
            invalid_utf8.len(),
            invalid_utf8.as_ptr(),
            invalid_utf8.len(),
        ),
    ] {
        assert_eq!(b.len, 0);
        kk_bytes_free(b);
    }

    // Mutations with malformed inputs return false/0 rather than crashing.
    let null_call = kk_phrase_add_or_update(
        std::ptr::null(),
        0,
        std::ptr::null(),
        0,
        std::ptr::null(),
        0,
    );
    assert_eq!(null_call, 0);
    assert_eq!(
        kk_phrase_delete_row(std::ptr::null(), 0, 0),
        0
    );
    assert_eq!(
        kk_phrase_delete_phrase(std::ptr::null(), 0, std::ptr::null(), 0, std::ptr::null(), 0),
        0
    );
    assert_eq!(
        kk_phrase_import_file(std::ptr::null(), 0, std::ptr::null(), 0),
        0
    );
    assert_eq!(
        kk_phrase_export_file(std::ptr::null(), 0, std::ptr::null(), 0),
        0
    );
    assert_eq!(
        kk_phrase_add_exclusion(std::ptr::null(), 0, std::ptr::null(), 0, std::ptr::null(), 0),
        0
    );
    assert_eq!(
        kk_phrase_remove_exclusion(std::ptr::null(), 0, std::ptr::null(), 0, std::ptr::null(), 0),
        0
    );
}

#[test]
fn phrase_bridge_roundtrip_and_lexicon_readings() {
    let user = TempDir::new("phrase");
    let db_path = user.path().join("phrase_test.db");
    let db_bytes = db_path.to_str().unwrap().as_bytes();

    // Empty DB initially: count 0 (or -1 if SQLite cannot open on this host).
    let initial_count = kk_phrase_get_count(db_bytes.as_ptr(), db_bytes.len());
    assert!(
        initial_count == 0 || initial_count == -1,
        "initial phrase count: {initial_count}"
    );

    let phrase = "測試".as_bytes();
    let reading = b"newyale:caak,si";
    let added = kk_phrase_add_or_update(
        db_bytes.as_ptr(),
        db_bytes.len(),
        phrase.as_ptr(),
        phrase.len(),
        reading.as_ptr(),
        reading.len(),
    );
    assert!(added == 0 || added == 1, "add result: {added}");

    if added == 1 {
        let count = kk_phrase_get_count(db_bytes.as_ptr(), db_bytes.len());
        assert!(count >= 1, "phrase count after add: {count}");

        let row = kk_phrase_get_row(db_bytes.as_ptr(), db_bytes.len(), 0);
        let raw = bytes_vec(&row);
        let mut pos = 0usize;
        let p = read_string(&raw, &mut pos).expect("row phrase");
        let r = read_string(&raw, &mut pos).expect("row reading");
        assert_eq!(p, "測試");
        assert!(!r.is_empty());
        kk_bytes_free(row);

        let all = kk_phrase_get_all(db_bytes.as_ptr(), db_bytes.len());
        let raw = bytes_vec(&all);
        let mut pos = 0usize;
        let n = read_u32(&raw, &mut pos).expect("all rows count") as usize;
        assert!(n >= 1);
        for _ in 0..n {
            let _p = read_string(&raw, &mut pos).expect("all row phrase");
            let _r = read_string(&raw, &mut pos).expect("all row reading");
        }
        kk_bytes_free(all);

        let deleted = kk_phrase_delete_phrase(
            db_bytes.as_ptr(),
            db_bytes.len(),
            phrase.as_ptr(),
            phrase.len(),
            reading.as_ptr(),
            reading.len(),
        );
        assert!(deleted == 0 || deleted == 1);
    }

    // Exclusions: count/row on the valid temp path are safe defaults.
    let excl_count = kk_phrase_get_exclusion_count(db_bytes.as_ptr(), db_bytes.len());
    assert!(
        excl_count >= -1,
        "exclusion count should be non-negative or -1: {excl_count}"
    );
    let excl_row = kk_phrase_get_exclusion_row(db_bytes.as_ptr(), db_bytes.len(), 0);
    if excl_row.len > 0 {
        let raw = bytes_vec(&excl_row);
        let mut pos = 0usize;
        let _ = read_string(&raw, &mut pos).expect("exclusion phrase");
        let _ = read_string(&raw, &mut pos).expect("exclusion reading");
    }
    kk_bytes_free(excl_row);

    // System lexicon readings for a CJK character from the repo KLM.
    let root = repo_root();
    let klm = root.join("Databases/KeyKeyLexicon.klm");
    let klm_bytes = klm.to_str().unwrap().as_bytes();
    let ch = "香".as_bytes();
    let readings = kk_phrase_get_readings_for_char(
        klm_bytes.as_ptr(),
        klm_bytes.len(),
        ch.as_ptr(),
        ch.len(),
    );
    let text = String::from_utf8(bytes_vec(&readings)).expect("readings UTF-8");
    assert!(!text.is_empty(), "expected at least one reading for 香");
    kk_bytes_free(readings);
}

// ---------------------------------------------------------------------------
// 5. Plist bridge
// ---------------------------------------------------------------------------

#[test]
fn plist_bridge_roundtrip_and_malformed_inputs() {
    let user = TempDir::new("plist");
    let plist_path = user.path().join("abi_test.plist");
    let path_bytes = plist_path.to_str().unwrap().as_bytes();

    let p = kk_plist_open(path_bytes.as_ptr(), path_bytes.len(), 0);
    assert!(!p.is_null());

    // Null handle calls are safe no-ops.
    kk_plist_set_string(std::ptr::null_mut(), b"K".as_ptr(), 1, b"V".as_ptr(), 1);
    assert_eq!(kk_plist_write(std::ptr::null_mut()), 0);
    let b = kk_plist_get_string(std::ptr::null(), b"K".as_ptr(), 1);
    assert_eq!(b.len, 0);
    kk_bytes_free(b);

    // Set/get string.
    kk_plist_set_string(p, b"TestKey".as_ptr(), 7, b"TestValue".as_ptr(), 9);
    let got = kk_plist_get_string(p, b"TestKey".as_ptr(), 7);
    assert_eq!(String::from_utf8(bytes_vec(&got)).unwrap(), "TestValue");
    kk_bytes_free(got);

    // Missing key returns empty.
    let missing = kk_plist_get_string(p, b"MissingKey".as_ptr(), 10);
    assert_eq!(missing.len, 0);
    kk_bytes_free(missing);

    // Null/zero/invalid UTF-8 key/value inputs.
    kk_plist_set_string(p, std::ptr::null(), 5, std::ptr::null(), 5);
    let b = kk_plist_get_string(p, std::ptr::null(), 0);
    assert_eq!(b.len, 0);
    kk_bytes_free(b);
    let invalid_utf8: [u8; 3] = [0xFF, 0xFE, 0x80];
    let b = kk_plist_get_string(p, invalid_utf8.as_ptr(), invalid_utf8.len());
    assert_eq!(b.len, 0);
    kk_bytes_free(b);
    kk_plist_set_string(p, invalid_utf8.as_ptr(), invalid_utf8.len(), invalid_utf8.as_ptr(), invalid_utf8.len());
    let b = kk_plist_get_string(p, invalid_utf8.as_ptr(), invalid_utf8.len());
    assert_eq!(b.len, 0);
    kk_bytes_free(b);

    // Write to disk.
    assert_ne!(kk_plist_write(p), 0, "plist write should succeed");
    kk_plist_destroy(p);
    kk_plist_destroy(std::ptr::null_mut());

    // Reopen with read_if_exists=1 and confirm persisted value.
    let p2 = kk_plist_open(path_bytes.as_ptr(), path_bytes.len(), 1);
    assert!(!p2.is_null());
    let got2 = kk_plist_get_string(p2, b"TestKey".as_ptr(), 7);
    assert_eq!(String::from_utf8(bytes_vec(&got2)).unwrap(), "TestValue");
    kk_bytes_free(got2);
    kk_plist_destroy(p2);
}

// ---------------------------------------------------------------------------
// 6. Panic containment and header/export parity invariants
// ---------------------------------------------------------------------------

#[test]
fn every_export_wraps_catch_unwind_and_matches_header() {
    let root = repo_root();
    let ffi_src = fs::read_to_string(root.join("EngineRust/src/ffi.rs")).expect("read ffi.rs");
    let header = fs::read_to_string(root.join("include/keykey_engine_ffi.h")).expect("read header");

    let export_count = ffi_src.matches("pub extern \"C\" fn").count();
    let catch_count = ffi_src.matches("catch_unwind").count();
    assert!(export_count > 0);
    assert!(
        catch_count >= export_count,
        "every extern \"C\" export must wrap catch_unwind ({export_count} exports, {catch_count} catch_unwind)"
    );

    // kk_bytes_free specifically must remain catch_unwind-wrapped.
    let free_idx = ffi_src
        .find("pub extern \"C\" fn kk_bytes_free")
        .expect("kk_bytes_free export exists");
    let free_window = &ffi_src[free_idx..(free_idx + 400).min(ffi_src.len())];
    assert!(
        free_window.contains("catch_unwind"),
        "kk_bytes_free must wrap catch_unwind"
    );

    // Header/export parity: every kk_* symbol declared in the public header is
    // exported from ffi.rs, and vice versa.
    let extract_kk_symbols = |text: &str| -> BTreeSet<String> {
        let bytes = text.as_bytes();
        let mut out = BTreeSet::new();
        let mut i = 0usize;
        while i + 3 <= bytes.len() {
            if &bytes[i..i + 3] == b"kk_" {
                let start = i;
                let mut j = i + 3;
                while j < bytes.len()
                    && (bytes[j].is_ascii_lowercase()
                        || bytes[j].is_ascii_digit()
                        || bytes[j] == b'_')
                {
                    j += 1;
                }
                if j > start + 3 {
                    out.insert(text[start..j].to_string());
                }
                i = j;
            } else {
                i += 1;
            }
        }
        out
    };

    let header_syms = extract_kk_symbols(&header);
    let ffi_syms: BTreeSet<String> = extract_kk_symbols(&ffi_src)
        .into_iter()
        .filter(|s| {
            ffi_src.contains(&format!("pub extern \"C\" fn {s}"))
                || ffi_src.contains(&format!("fn {s}("))
        })
        .collect();

    let missing_in_ffi: Vec<&String> = header_syms.difference(&ffi_syms).collect();
    let missing_in_header: Vec<&String> = ffi_syms.difference(&header_syms).collect();
    assert!(
        missing_in_ffi.is_empty(),
        "header symbols without ffi.rs export: {missing_in_ffi:?}"
    );
    assert!(
        missing_in_header.is_empty(),
        "ffi.rs exports missing from header: {missing_in_header:?}"
    );
}
