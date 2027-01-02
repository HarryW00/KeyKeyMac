#!/usr/bin/env python3
"""Idempotent KeyKeyMac sync guards for shared EngineRust safety fixes.

`Tools/sync-from-keykeywin.sh` overwrites `EngineRust/src/*.rs` from upstream
KeyKeyWin. This script reapplies (idempotently) the fork-local safety hardening
to those files and verifies required fork test/script artifacts still exist.

Every guard is fail-closed: if the expected already-guarded pattern is missing
and the upstream anchor cannot be patched safely, the script exits nonzero with
an `[ACTION REQUIRED]` message naming the guard and file instead of silently
dropping the fix or corrupting code. When any guard fails, no files are written.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import NamedTuple

REQUIRED_ARTIFACTS = (
    "EngineRust/tests/ffi_abi_smoke.rs",
    "EngineRust/tests/text_boundary_unicode.rs",
    "Tools/tests/kk_abi_smoke.c",
    "Tools/tests/kk_abi_property.c",
    "Tools/check-ffi-contract.py",
    "docs/FFI_CONTRACT.md",
    "Tools/run-c-abi-tests.sh",
    "Tools/audit-privacy-license.py",
)


class Patch(NamedTuple):
    before: str
    after: str


class Guard(NamedTuple):
    name: str
    file: str
    checks: tuple[str, ...]
    patches: tuple[Patch, ...]


GUARDS = (
    Guard(
        name='ffi-live-buffer-registry',
        file='EngineRust/src/ffi.rs',
        checks=(
            "fn live_buffer_registry() -> &'static Mutex<HashSet<(usize, usize, usize)>> {",
            'fn register_live_allocation(ptr: *mut u8, len: usize, cap: usize) {',
            'fn take_live_allocation(ptr: usize, len: usize, cap: usize) -> bool {',
            'register_live_allocation(ptr, len, cap);',
            'if take_live_allocation(buf.ptr as usize, buf.len, buf.cap) {',
        ),
        patches=(
            Patch(
                before=(
                    'use std::panic::{catch_unwind, AssertUnwindSafe};' + "\n"
                    'use std::path::PathBuf;' + "\n"
                    'use std::slice;'
                ),
                after=(
                    'use std::collections::HashSet;' + "\n"
                    'use std::panic::{catch_unwind, AssertUnwindSafe};' + "\n"
                    'use std::path::PathBuf;' + "\n"
                    'use std::slice;' + "\n"
                    'use std::sync::{Mutex, OnceLock};'
                ),
            ),
            Patch(
                before=(
                    'impl KkBytes {' + "\n"
                    '    fn empty() -> Self {'
                ),
                after=(
                    '/// Process-wide registry of live `KkBytes` heap allocations handed out by' + "\n"
                    '/// [`KkBytes::from_vec`], keyed by `(ptr, len, cap)`.' + "\n"
                    '///' + "\n"
                    '/// `kk_bytes_free` only reconstructs and drops a `Vec` when the exact triple is' + "\n"
                    '/// present in this registry, so null/zero/len>cap/caller-owned/already-freed' + "\n"
                    '/// structs become safe no-ops without changing the `KkBytes` C ABI layout.' + "\n"
                    '///' + "\n"
                    '/// ABA caveat: records are raw `(ptr, len, cap)` triples with no allocation' + "\n"
                    "/// generation. If a freed allocation's address range is reused by a later" + "\n"
                    '/// allocation with an identical `(ptr, len, cap)`, a stale duplicate struct' + "\n"
                    '/// could match the new record. Callers must therefore still honor single-free' + "\n"
                    '/// ownership semantics; the registry only prevents structural and immediate' + "\n"
                    '/// repeated frees from touching memory.' + "\n"
                    "fn live_buffer_registry() -> &'static Mutex<HashSet<(usize, usize, usize)>> {" + "\n"
                    '    static LIVE: OnceLock<Mutex<HashSet<(usize, usize, usize)>>> = OnceLock::new();' + "\n"
                    '    LIVE.get_or_init(|| Mutex::new(HashSet::new()))' + "\n"
                    '}' + "\n"
                    '' + "\n"
                    'fn register_live_allocation(ptr: *mut u8, len: usize, cap: usize) {' + "\n"
                    '    if ptr.is_null() || cap == 0 || len > cap {' + "\n"
                    '        return;' + "\n"
                    '    }' + "\n"
                    '    let mut live = live_buffer_registry()' + "\n"
                    '        .lock()' + "\n"
                    '        .unwrap_or_else(|e| e.into_inner());' + "\n"
                    '    live.insert((ptr as usize, len, cap));' + "\n"
                    '}' + "\n"
                    '' + "\n"
                    'fn take_live_allocation(ptr: usize, len: usize, cap: usize) -> bool {' + "\n"
                    '    let mut live = live_buffer_registry()' + "\n"
                    '        .lock()' + "\n"
                    '        .unwrap_or_else(|e| e.into_inner());' + "\n"
                    '    live.remove(&(ptr, len, cap))' + "\n"
                    '}' + "\n"
                    '' + "\n"
                    'impl KkBytes {' + "\n"
                    '    fn empty() -> Self {'
                ),
            ),
            Patch(
                before=(
                    '    fn from_vec(mut v: Vec<u8>) -> Self {' + "\n"
                    '        let out = Self {' + "\n"
                    '            ptr: v.as_mut_ptr(),' + "\n"
                    '            len: v.len(),' + "\n"
                    '            cap: v.capacity(),' + "\n"
                    '        };' + "\n"
                    '        std::mem::forget(v);'
                ),
                after=(
                    '    fn from_vec(mut v: Vec<u8>) -> Self {' + "\n"
                    '        let ptr = v.as_mut_ptr();' + "\n"
                    '        let len = v.len();' + "\n"
                    '        let cap = v.capacity();' + "\n"
                    '        register_live_allocation(ptr, len, cap);' + "\n"
                    '        let out = Self { ptr, len, cap };' + "\n"
                    '        std::mem::forget(v);'
                ),
            ),
            Patch(
                before=(
                    '        if !buf.ptr.is_null()' + "\n"
                    '            && buf.cap > 0' + "\n"
                    '            && buf.len <= buf.cap' + "\n"
                    '            && buf.cap <= (isize::MAX as usize)' + "\n"
                    '        {' + "\n"
                    '            unsafe {' + "\n"
                    '                drop(Vec::from_raw_parts(buf.ptr, buf.len, buf.cap));' + "\n"
                    '            }' + "\n"
                    '        }'
                ),
                after=(
                    '        if buf.ptr.is_null()' + "\n"
                    '            || buf.cap == 0' + "\n"
                    '            || buf.len > buf.cap' + "\n"
                    '            || buf.cap > (isize::MAX as usize)' + "\n"
                    '        {' + "\n"
                    '            return;' + "\n"
                    '        }' + "\n"
                    '        // Remove the exact live record under the registry lock, then drop the' + "\n"
                    '        // reconstructed Vec only after the lock guard has been released.' + "\n"
                    '        if take_live_allocation(buf.ptr as usize, buf.len, buf.cap) {' + "\n"
                    '            unsafe {' + "\n"
                    '                drop(Vec::from_raw_parts(buf.ptr, buf.len, buf.cap));' + "\n"
                    '            }' + "\n"
                    '        }'
                ),
            ),
        ),
    ),
    Guard(
        name='pinyin-prefix-set-boundary',
        file='EngineRust/src/pinyin.rs',
        checks=(
            'if s.is_char_boundary(end) {',
        ),
        patches=(
            Patch(
                before=(
                    '            for end in 1..=s.len() {' + "\n"
                    '                set.insert(&s[..end]);' + "\n"
                    '            }'
                ),
                after=(
                    '            // Constant table entries are ASCII; `is_char_boundary` keeps the invariant explicit.' + "\n"
                    '            for end in 1..=s.len() {' + "\n"
                    '                if s.is_char_boundary(end) {' + "\n"
                    '                    set.insert(&s[..end]);' + "\n"
                    '                }' + "\n"
                    '            }'
                ),
            ),
        ),
    ),
    Guard(
        name='pinyin-segment-alpha-run-ascii',
        file='EngineRust/src/pinyin.rs',
        checks=(
            (
                'if !run.is_ascii() {' + "\n"
                '        return Vec::new();' + "\n"
                '    }'
            ),
        ),
        patches=(
            Patch(
                before='    if allow_standalone_interjection && is_standalone_interjection(run) {',
                after=(
                    '    // Defensive fail-closed guard: this segmenter indexes bytes `0..=n` directly and' + "\n"
                    '    // only valid lowercase ASCII pinyin syllables can match the canonical table.' + "\n"
                    '    if !run.is_ascii() {' + "\n"
                    '        return Vec::new();' + "\n"
                    '    }' + "\n"
                    '    if allow_standalone_interjection && is_standalone_interjection(run) {'
                ),
            ),
        ),
    ),
    Guard(
        name='pinyin-parse-stream-ascii',
        file='EngineRust/src/pinyin.rs',
        checks=(
            'if raw.is_empty() || raw.len() > MAX_PINYIN_RAW_BYTES || !raw.is_ascii() {',
        ),
        patches=(
            Patch(
                before='    if raw.is_empty() || raw.len() > MAX_PINYIN_RAW_BYTES {',
                after='    if raw.is_empty() || raw.len() > MAX_PINYIN_RAW_BYTES || !raw.is_ascii() {',
            ),
        ),
    ),
    Guard(
        name='pinyin-consume-prefix-boundary',
        file='EngineRust/src/pinyin.rs',
        checks=(
            'if !self.raw_input.is_char_boundary(consume_bytes) {',
        ),
        patches=(
            Patch(
                before="        let rest = self.raw_input[consume_bytes..].trim_start_matches('\\'').to_string();",
                after=(
                    '        // Fail safe on a malformed caller offset: never slice inside a multibyte UTF-8' + "\n"
                    '        // scalar (or split a combining sequence). Clearing preserves the invariant that' + "\n"
                    '        // `raw_input` always remains valid UTF-8 and cannot panic.' + "\n"
                    '        if !self.raw_input.is_char_boundary(consume_bytes) {' + "\n"
                    '            self.raw_input.clear();' + "\n"
                    '            self.tab_tone_override = None;' + "\n"
                    '            return;' + "\n"
                    '        }' + "\n"
                    "        let rest = self.raw_input[consume_bytes..].trim_start_matches('\\'').to_string();"
                ),
            ),
        ),
    ),
    Guard(
        name='cantonese-boundary-helpers',
        file='EngineRust/src/cantonese.rs',
        checks=(
            'fn floor_char_boundary(s: &str, idx: usize) -> usize {',
            'fn insert_char_boundary_prefixes(prefixes: &mut HashSet<String>, k: &str) {',
        ),
        patches=(
            Patch(
                before='struct NewYaleIndex {',
                after=(
                    '/// Largest char boundary `<= idx` (clamped to `s.len()`), used at defensive slice sites' + "\n"
                    '/// where a byte offset may come from stale spans, malformed pins, or non-ASCII test data.' + "\n"
                    'fn floor_char_boundary(s: &str, idx: usize) -> usize {' + "\n"
                    '    let mut i = idx.min(s.len());' + "\n"
                    '    while i > 0 && !s.is_char_boundary(i) {' + "\n"
                    '        i -= 1;' + "\n"
                    '    }' + "\n"
                    '    i' + "\n"
                    '}' + "\n"
                    '' + "\n"
                    '/// Inserts every non-empty char-boundary prefix of `k` plus `k` itself.' + "\n"
                    'fn insert_char_boundary_prefixes(prefixes: &mut HashSet<String>, k: &str) {' + "\n"
                    '    if k.is_empty() {' + "\n"
                    '        return;' + "\n"
                    '    }' + "\n"
                    '    for (end, _) in k.char_indices().skip(1) {' + "\n"
                    '        prefixes.insert(k[..end].to_string());' + "\n"
                    '    }' + "\n"
                    '    prefixes.insert(k.to_string());' + "\n"
                    '}' + "\n"
                    '' + "\n"
                    'struct NewYaleIndex {'
                ),
            ),
        ),
    ),
    Guard(
        name='cantonese-newyale-char-prefixes',
        file='EngineRust/src/cantonese.rs',
        checks=(
            'insert_char_boundary_prefixes(&mut prefixes, k);',
        ),
        patches=(
            Patch(
                before=(
                    '            for end in 1..=k.len() {' + "\n"
                    '                prefixes.insert(k[..end].to_string());' + "\n"
                    '            }'
                ),
                after='            insert_char_boundary_prefixes(&mut prefixes, k);',
            ),
        ),
    ),
    Guard(
        name='cantonese-shift-toggle-boundary-clamps',
        file='EngineRust/src/cantonese.rs',
        checks=(
            'let ps = floor_char_boundary(run, p.raw_start);',
            'let pos = floor_char_boundary(run, pos);',
            'let rs = floor_char_boundary(run, seg.raw_start);',
            "run[floor_char_boundary(run, pre)..rs].contains('\\'')",
            'let rs = floor_char_boundary(run, rs_raw);',
        ),
        patches=(
            Patch(
                before=(
                    '                        let ps = p.raw_start.min(run.len());' + "\n"
                    '                        let pe = p.raw_end.min(run.len());'
                ),
                after=(
                    '                        let ps = floor_char_boundary(run, p.raw_start);' + "\n"
                    '                        let pe = floor_char_boundary(run, p.raw_end);'
                ),
            ),
            Patch(
                before=(
                    '                    if pos < run.len() {' + "\n"
                    '                        let tail = &run[pos..run.len()];'
                ),
                after=(
                    '                    if pos < run.len() {' + "\n"
                    '                        let pos = floor_char_boundary(run, pos);' + "\n"
                    '                        let tail = &run[pos..run.len()];'
                ),
            ),
            Patch(
                before=(
                    '                let rs = seg.raw_start.min(run.len());' + "\n"
                    '                let re = seg.raw_end.min(run.len());' + "\n"
                    '                if re > rs {' + "\n"
                    '                    let has_apos = prev_entry_raw_end' + "\n"
                    '                        .filter(|&(pe, pre)| pe == seg.entry_idx && pre < rs)' + "\n"
                    "                        .map(|(_, pre)| run[pre..rs].contains('\\''))"
                ),
                after=(
                    '                let rs = floor_char_boundary(run, seg.raw_start);' + "\n"
                    '                let re = floor_char_boundary(run, seg.raw_end);' + "\n"
                    '                if re > rs {' + "\n"
                    '                    let has_apos = prev_entry_raw_end' + "\n"
                    '                        .filter(|&(pe, pre)| {' + "\n"
                    '                            pe == seg.entry_idx && floor_char_boundary(run, pre) < rs' + "\n"
                    '                        })' + "\n"
                    '                        .map(|(_, pre)| {' + "\n"
                    "                            run[floor_char_boundary(run, pre)..rs].contains('\\'')" + "\n"
                    '                        })'
                ),
            ),
            Patch(
                before=(
                    '                    let rs = rs_raw.min(run.len());' + "\n"
                    '                    let re = re_raw.min(run.len());' + "\n"
                    '                    if re <= rs {' + "\n"
                    '                        continue;' + "\n"
                    '                    }' + "\n"
                    '                    let has_apos = prev_entry_raw_end' + "\n"
                    '                        .filter(|&(pe, pre)| pe == seg.entry_idx && pre < rs)' + "\n"
                    "                        .map(|(_, pre)| run[pre..rs].contains('\\''))"
                ),
                after=(
                    '                    let rs = floor_char_boundary(run, rs_raw);' + "\n"
                    '                    let re = floor_char_boundary(run, re_raw);' + "\n"
                    '                    if re <= rs {' + "\n"
                    '                        continue;' + "\n"
                    '                    }' + "\n"
                    '                    let has_apos = prev_entry_raw_end' + "\n"
                    '                        .filter(|&(pe, pre)| {' + "\n"
                    '                            pe == seg.entry_idx && floor_char_boundary(run, pre) < rs' + "\n"
                    '                        })' + "\n"
                    '                        .map(|(_, pre)| {' + "\n"
                    "                            run[floor_char_boundary(run, pre)..rs].contains('\\'')" + "\n"
                    '                        })'
                ),
            ),
        ),
    ),
    Guard(
        name='cantonese-build-syllable-dag-ascii',
        file='EngineRust/src/cantonese.rs',
        checks=(
            (
                'if !run.is_ascii() {' + "\n"
                '            return vec![Vec::new(); n];' + "\n"
                '        }'
            ),
        ),
        patches=(
            Patch(
                before=(
                    '    fn build_syllable_dag(&self, eidx: usize, run: &str) -> Vec<Vec<SylEdge>> {' + "\n"
                    '        let n = run.len();' + "\n"
                    '        let bytes = run.as_bytes();'
                ),
                after=(
                    '    fn build_syllable_dag(&self, eidx: usize, run: &str) -> Vec<Vec<SylEdge>> {' + "\n"
                    '        let n = run.len();' + "\n"
                    '        // All DAG offsets are byte offsets with one byte per slot; reject non-ASCII data' + "\n"
                    '        // defensively so no byte-index slice can ever split a multibyte scalar.' + "\n"
                    '        if !run.is_ascii() {' + "\n"
                    '            return vec![Vec::new(); n];' + "\n"
                    '        }' + "\n"
                    '        let bytes = run.as_bytes();'
                ),
            ),
        ),
    ),
    Guard(
        name='cantonese-decode-run-ascii',
        file='EngineRust/src/cantonese.rs',
        checks=(
            '// Defensive fail-safe: a phonetic run is ASCII-only by construction. If',
        ),
        patches=(
            Patch(
                before=(
                    '        let n = run.len();' + "\n"
                    '        if n == 0 {' + "\n"
                    '            return Vec::new();' + "\n"
                    '        }' + "\n"
                    '        let bytes = run.as_bytes();'
                ),
                after=(
                    '        let n = run.len();' + "\n"
                    '        if n == 0 {' + "\n"
                    '            return Vec::new();' + "\n"
                    '        }' + "\n"
                    '        if !run.is_ascii() {' + "\n"
                    '            // Defensive fail-safe: a phonetic run is ASCII-only by construction. If' + "\n"
                    '            // non-ASCII data reaches it (stale/manual state), preserve it verbatim as a' + "\n"
                    '            // single literal-like segment instead of slicing inside a UTF-8 scalar.' + "\n"
                    '            return vec![DecodedCantoneseSegment {' + "\n"
                    '                entry_idx: eidx,' + "\n"
                    '                raw_start: 0,' + "\n"
                    '                raw_end: n,' + "\n"
                    '                start_slot: 0,' + "\n"
                    '                end_slot: 0,' + "\n"
                    '                qstring: String::new(),' + "\n"
                    '                text: run.to_string(),' + "\n"
                    '                backoff: 0.0,' + "\n"
                    '                is_incomplete: true,' + "\n"
                    '                is_literal: true,' + "\n"
                    '                is_punctuation: false,' + "\n"
                    '                slot_bases: Vec::new(),' + "\n"
                    '                slot_raw_spans: vec![(0, n)],' + "\n"
                    '            }];' + "\n"
                    '        }' + "\n"
                    '        let bytes = run.as_bytes();'
                ),
            ),
        ),
    ),
    Guard(
        name='cantonese-split-entry-char-boundary',
        file='EngineRust/src/cantonese.rs',
        checks=(
            'let rs = floor_char_boundary(run, rs);',
        ),
        patches=(
            Patch(
                before=(
                    '        if let Some(CantoneseEntry::Phonetic(run)) = self.entries.get_mut(eidx) {' + "\n"
                    '            if rs < run.len() {'
                ),
                after=(
                    '        if let Some(CantoneseEntry::Phonetic(run)) = self.entries.get_mut(eidx) {' + "\n"
                    '            let rs = floor_char_boundary(run, rs);' + "\n"
                    '            if rs == 0 {' + "\n"
                    '                return eidx;' + "\n"
                    '            }' + "\n"
                    '            if rs < run.len() {'
                ),
            ),
        ),
    ),
    Guard(
        name='cantonese-enforce-overflow-char-boundary',
        file='EngineRust/src/cantonese.rs',
        checks=(
            'let mut drop_bytes = floor_char_boundary(run, first.raw_end);',
        ),
        patches=(
            Patch(
                before='                    let mut drop_bytes = first.raw_end.min(run.len());',
                after='                    let mut drop_bytes = floor_char_boundary(run, first.raw_end);',
            ),
        ),
    ),
    Guard(
        name='plist-checked-slicing',
        file='EngineRust/src/plist.rs',
        checks=(
            'self.src.get(self.pos..).unwrap_or("")',
            'let inside = self.rest().get(..gt).unwrap_or("");',
            "let (body, self_closing) = match trimmed.strip_suffix('/') {",
            'let name = self.rest().get(..gt).unwrap_or("").trim();',
            'raw.push_str(self.rest().get(..end).unwrap_or(""));',
            'raw.push_str(&unescape_xml(self.rest().get(..lt).unwrap_or("")));',
            'while let Some(ch) = s.get(i..).and_then(|rest| rest.chars().next()) {',
        ),
        patches=(
            Patch(
                before='        &self.src[self.pos..]',
                after=(
                    '        // `pos` is always advanced on UTF-8 char boundaries (or to `src.len()`); the' + "\n"
                    '        // checked get is an additional fail-safe against malformed internal offsets.' + "\n"
                    '        self.src.get(self.pos..).unwrap_or("")'
                ),
            ),
            Patch(
                before='        let inside = &self.rest()[..gt];',
                after='        let inside = self.rest().get(..gt).unwrap_or("");',
            ),
            Patch(
                before=(
                    "        let self_closing = trimmed.ends_with('/');" + "\n"
                    '        let body = if self_closing {' + "\n"
                    '            trimmed[..trimmed.len() - 1].trim()' + "\n"
                    '        } else {' + "\n"
                    '            trimmed' + "\n"
                    '        };'
                ),
                after=(
                    "        let (body, self_closing) = match trimmed.strip_suffix('/') {" + "\n"
                    '            Some(stripped) => (stripped.trim(), true),' + "\n"
                    '            None => (trimmed, false),' + "\n"
                    '        };'
                ),
            ),
            Patch(
                before='        let name = self.rest()[..gt].trim();',
                after='        let name = self.rest().get(..gt).unwrap_or("").trim();',
            ),
            Patch(
                before='                    raw.push_str(&self.rest()[..end]);',
                after='                    raw.push_str(self.rest().get(..end).unwrap_or(""));',
            ),
            Patch(
                before='                    raw.push_str(&unescape_xml(&self.rest()[..lt]));',
                after='                    raw.push_str(&unescape_xml(self.rest().get(..lt).unwrap_or("")));',
            ),
            Patch(
                before=(
                    '    let mut i = 0;' + "\n"
                    '    let bytes = s.as_bytes();' + "\n"
                    '    while i < bytes.len() {' + "\n"
                    "        if bytes[i] == b'&' {" + "\n"
                    "            if let Some(semi) = s[i..].find(';') {" + "\n"
                    '                let entity = &s[i + 1..i + semi];' + "\n"
                    '                let decoded = match entity {' + "\n"
                    '                    "amp" => Some(\'&\'),' + "\n"
                    '                    "lt" => Some(\'<\'),' + "\n"
                    '                    "gt" => Some(\'>\'),' + "\n"
                    '                    "quot" => Some(\'"\'),' + "\n"
                    '                    "apos" => Some(\'\\\'\'),' + "\n"
                    '                    e if e.starts_with("#x") || e.starts_with("#X") => {' + "\n"
                    '                        u32::from_str_radix(&e[2..], 16).ok().and_then(char::from_u32)' + "\n"
                    '                    }' + "\n"
                    "                    e if e.starts_with('#') => e[1..].parse::<u32>().ok().and_then(char::from_u32)," + "\n"
                    '                    _ => None,' + "\n"
                    '                };' + "\n"
                    '                if let Some(ch) = decoded {' + "\n"
                    '                    out.push(ch);' + "\n"
                    '                    i += semi + 1;' + "\n"
                    '                    continue;' + "\n"
                    '                }' + "\n"
                    '            }' + "\n"
                    '        }' + "\n"
                    '        let ch = s[i..].chars().next().unwrap();' + "\n"
                    '        out.push(ch);' + "\n"
                    '        i += ch.len_utf8();'
                ),
                after=(
                    '    let mut i = 0usize;' + "\n"
                    '    while let Some(ch) = s.get(i..).and_then(|rest| rest.chars().next()) {' + "\n"
                    "        if ch == '&' {" + "\n"
                    "            if let Some(rel_semi) = s.get(i..).and_then(|rest| rest.find(';')) {" + "\n"
                    '                let semi = i + rel_semi;' + "\n"
                    '                // `&` is 1 ASCII byte and `;` is a char boundary, so the checked get can' + "\n"
                    '                // only fail if the slice would be invalid; malformed entities fall through' + "\n"
                    '                // to literal text byte-for-byte as before.' + "\n"
                    '                if let Some(entity) = s.get(i + 1..semi) {' + "\n"
                    '                    let decoded = match entity {' + "\n"
                    '                        "amp" => Some(\'&\'),' + "\n"
                    '                        "lt" => Some(\'<\'),' + "\n"
                    '                        "gt" => Some(\'>\'),' + "\n"
                    '                        "quot" => Some(\'"\'),' + "\n"
                    '                        "apos" => Some(\'\\\'\'),' + "\n"
                    '                        e if e.starts_with("#x") || e.starts_with("#X") => e' + "\n"
                    '                            .get(2..)' + "\n"
                    '                            .and_then(|hex| u32::from_str_radix(hex, 16).ok())' + "\n"
                    '                            .and_then(char::from_u32),' + "\n"
                    "                        e if e.starts_with('#') => e" + "\n"
                    '                            .get(1..)' + "\n"
                    '                            .and_then(|dec| dec.parse::<u32>().ok())' + "\n"
                    '                            .and_then(char::from_u32),' + "\n"
                    '                        _ => None,' + "\n"
                    '                    };' + "\n"
                    '                    if let Some(decoded_ch) = decoded {' + "\n"
                    '                        out.push(decoded_ch);' + "\n"
                    '                        i = semi + 1;' + "\n"
                    '                        continue;' + "\n"
                    '                    }' + "\n"
                    '                }' + "\n"
                    '            }' + "\n"
                    '        }' + "\n"
                    '        out.push(ch);' + "\n"
                    '        i += ch.len_utf8();'
                ),
            ),
        ),
    ),
    Guard(
        name='engine-custom-line-safe-splitting',
        file='EngineRust/src/engine.rs',
        checks=(
            'let Some(after_head) = trimmed.strip_prefix(head_ch) else {',
            'let (key_part, rest_part) = trimmed.split_at(delim_pos);',
            'let rest = rest_part.trim_start_matches(is_key_delim);',
        ),
        patches=(
            Patch(
                before='        let after_head = &trimmed[head_ch.len_utf8()..];',
                after=(
                    '        let Some(after_head) = trimmed.strip_prefix(head_ch) else {' + "\n"
                    '            continue;' + "\n"
                    '        };'
                ),
            ),
            Patch(
                before='        let key_en = trimmed[..delim_pos].trim().to_ascii_lowercase();',
                after=(
                    '        // `find(char predicate)` always returns a UTF-8 char boundary; split_at keeps the' + "\n"
                    '        // multibyte-safe split explicit and avoids raw byte-index syntax.' + "\n"
                    '        let (key_part, rest_part) = trimmed.split_at(delim_pos);' + "\n"
                    '        let key_en = key_part.trim().to_ascii_lowercase();'
                ),
            ),
            Patch(
                before='        let rest = trimmed[delim_pos..].trim_start_matches(is_key_delim);',
                after='        let rest = rest_part.trim_start_matches(is_key_delim);',
            ),
        ),
    ),
    Guard(
        name='engine-onekey-strip-prefix',
        file='EngineRust/src/engine.rs',
        checks=(
            (
                '        } else if let Some(hex_raw) = q' + "\n"
                "            .strip_prefix('u')" + "\n"
                "            .or_else(|| q.strip_prefix('U'))" + "\n"
                '            .filter(|rest| !rest.is_empty())' + "\n"
                '        {'
            ),
            (
                '        } else if let Some(canto_q) = q' + "\n"
                "            .strip_prefix('y')" + "\n"
                "            .or_else(|| q.strip_prefix('Y'))" + "\n"
                '            .filter(|rest| !rest.is_empty())' + "\n"
                '        {'
            ),
            (
                '        } else if let Some(raw_py_lower) = q' + "\n"
                "            .strip_prefix('p')" + "\n"
                "            .or_else(|| q.strip_prefix('P'))" + "\n"
                '            .filter(|rest| !rest.is_empty())' + "\n"
                '        {'
            ),
            (
                '        } else if let Some(keys) = q' + "\n"
                "            .strip_prefix('b')" + "\n"
                "            .or_else(|| q.strip_prefix('B'))" + "\n"
                '            .filter(|rest| !rest.is_empty())' + "\n"
                '        {'
            ),
            (
                '        } else if let Some(raw_rad_keys) = q' + "\n"
                "            .strip_prefix('c')" + "\n"
                "            .or_else(|| q.strip_prefix('C'))" + "\n"
                '            .filter(|rest| !rest.is_empty())' + "\n"
                '        {'
            ),
        ),
        patches=(
            Patch(
                before=(
                    "        } else if (q.starts_with('u') || q.starts_with('U')) && q.len() >= 2 {" + "\n"
                    '            let hex_raw = &q[1..];'
                ),
                after=(
                    '        } else if let Some(hex_raw) = q' + "\n"
                    "            .strip_prefix('u')" + "\n"
                    "            .or_else(|| q.strip_prefix('U'))" + "\n"
                    '            .filter(|rest| !rest.is_empty())' + "\n"
                    '        {'
                ),
            ),
            Patch(
                before=(
                    "        } else if (q.starts_with('y') || q.starts_with('Y')) && q.len() >= 2 {" + "\n"
                    '            let canto_q = &q[1..];'
                ),
                after=(
                    '        } else if let Some(canto_q) = q' + "\n"
                    "            .strip_prefix('y')" + "\n"
                    "            .or_else(|| q.strip_prefix('Y'))" + "\n"
                    '            .filter(|rest| !rest.is_empty())' + "\n"
                    '        {'
                ),
            ),
            Patch(
                before=(
                    "        } else if (q.starts_with('p') || q.starts_with('P')) && q.len() >= 2 {" + "\n"
                    '            let raw_py = q[1..].to_ascii_lowercase();'
                ),
                after=(
                    '        } else if let Some(raw_py_lower) = q' + "\n"
                    "            .strip_prefix('p')" + "\n"
                    "            .or_else(|| q.strip_prefix('P'))" + "\n"
                    '            .filter(|rest| !rest.is_empty())' + "\n"
                    '        {' + "\n"
                    '            let raw_py = raw_py_lower.to_ascii_lowercase();'
                ),
            ),
            Patch(
                before=(
                    "        } else if (q.starts_with('b') || q.starts_with('B')) && q.len() >= 2 {" + "\n"
                    '            let keys = &q[1..];'
                ),
                after=(
                    '        } else if let Some(keys) = q' + "\n"
                    "            .strip_prefix('b')" + "\n"
                    "            .or_else(|| q.strip_prefix('B'))" + "\n"
                    '            .filter(|rest| !rest.is_empty())' + "\n"
                    '        {'
                ),
            ),
            Patch(
                before=(
                    "        } else if (q.starts_with('c') || q.starts_with('C')) && q.len() >= 2 {" + "\n"
                    '            let raw_rad_keys = &q[1..];'
                ),
                after=(
                    '        } else if let Some(raw_rad_keys) = q' + "\n"
                    "            .strip_prefix('c')" + "\n"
                    "            .or_else(|| q.strip_prefix('C'))" + "\n"
                    '            .filter(|rest| !rest.is_empty())' + "\n"
                    '        {'
                ),
            ),
        ),
    ),
    Guard(
        name='engine-cin-range-strip-prefix',
        file='EngineRust/src/engine.rs',
        checks=(
            'let Some(rem_key) = k.strip_prefix(pat) else {',
            'let rem_rads: String = rem_key',
        ),
        patches=(
            Patch(
                before=(
                    '                if !k.starts_with(pat) {' + "\n"
                    '                    break;' + "\n"
                    '                }'
                ),
                after=(
                    '                let Some(rem_key) = k.strip_prefix(pat) else {' + "\n"
                    '                    break;' + "\n"
                    '                };'
                ),
            ),
            Patch(
                before='                let rem_rads: String = k[pat.len()..]',
                after='                let rem_rads: String = rem_key',
            ),
        ),
    ),
    Guard(
        name='cin-localized-name-checked-slice',
        file='EngineRust/src/cin.rs',
        checks=(
            'if let Some(middle) = id.get(8..end) {',
        ),
        patches=(
            Patch(
                before=(
                    '    if id.len() > 12 && id.starts_with("Generic-") && id.ends_with("-cin") {' + "\n"
                    '        return id[8..id.len() - 4].to_string();' + "\n"
                    '    }'
                ),
                after=(
                    '    if id.len() > 12 && id.starts_with("Generic-") && id.ends_with("-cin") {' + "\n"
                    '        // ASCII prefix/suffix guarantee these byte offsets are char boundaries, and the' + "\n"
                    '        // checked get keeps that invariant explicit for multibyte middle segments.' + "\n"
                    '        let end = id.len() - 4;' + "\n"
                    '        if let Some(middle) = id.get(8..end) {' + "\n"
                    '            return middle.to_string();' + "\n"
                    '        }' + "\n"
                    '    }'
                ),
            ),
        ),
    ),
    Guard(
        name='cin-split-key-val-safe',
        file='EngineRust/src/cin.rs',
        checks=(
            "if let Some((key, rest)) = line.split_once(|c: char| c == ' ' || c == '\\t') {",
        ),
        patches=(
            Patch(
                before=(
                    "    if let Some(pos) = line.find(|c: char| c == ' ' || c == '\\t') {" + "\n"
                    '        (&line[..pos], line[pos..].trim())'
                ),
                after=(
                    "    if let Some((key, rest)) = line.split_once(|c: char| c == ' ' || c == '\\t') {" + "\n"
                    '        (key, rest.trim())'
                ),
            ),
        ),
    ),
    Guard(
        name='cin-decode-slice-hardening',
        file='EngineRust/src/cin.rs',
        checks=(
            'let rest = bytes.get(3..).unwrap_or(&[]);',
            (
                'let units: Vec<u16> = bytes' + "\n"
                '                .get(2..)'
            ),
        ),
        patches=(
            Patch(
                before='            let rest = &bytes[3..];',
                after='            let rest = bytes.get(3..).unwrap_or(&[]);',
            ),
            Patch(
                before=(
                    '        if bytes.starts_with(&[0xFF, 0xFE]) {' + "\n"
                    '            if bytes.len() % 2 != 0 {' + "\n"
                    '                return Err("truncated UTF-16LE .cin file".to_string());' + "\n"
                    '            }' + "\n"
                    '            let units: Vec<u16> = bytes[2..]'
                ),
                after=(
                    '        if bytes.starts_with(&[0xFF, 0xFE]) {' + "\n"
                    '            if bytes.len() % 2 != 0 {' + "\n"
                    '                return Err("truncated UTF-16LE .cin file".to_string());' + "\n"
                    '            }' + "\n"
                    '            let units: Vec<u16> = bytes' + "\n"
                    '                .get(2..)' + "\n"
                    '                .unwrap_or(&[])'
                ),
            ),
            Patch(
                before=(
                    '        if bytes.starts_with(&[0xFE, 0xFF]) {' + "\n"
                    '            if bytes.len() % 2 != 0 {' + "\n"
                    '                return Err("truncated UTF-16BE .cin file".to_string());' + "\n"
                    '            }' + "\n"
                    '            let units: Vec<u16> = bytes[2..]'
                ),
                after=(
                    '        if bytes.starts_with(&[0xFE, 0xFF]) {' + "\n"
                    '            if bytes.len() % 2 != 0 {' + "\n"
                    '                return Err("truncated UTF-16BE .cin file".to_string());' + "\n"
                    '            }' + "\n"
                    '            let units: Vec<u16> = bytes' + "\n"
                    '                .get(2..)' + "\n"
                    '                .unwrap_or(&[])'
                ),
            ),
        ),
    ),
    Guard(
        name='lib-macos-module-cfg',
        file='EngineRust/src/lib.rs',
        checks=(
            (
                '#[cfg(windows)]' + "\n"
                'pub mod win_ffi;'
            ),
            (
                '#[cfg(target_os = "macos")]' + "\n"
                'pub mod macos_ffi;'
            ),
            'pub use macos_ffi as win_ffi;',
        ),
        patches=(),
    ),
    Guard(
        name='klm-windows-test-guard',
        file='EngineRust/src/klm.rs',
        checks=(
            'ERROR_SHARING_VIOLATION',
            '#[cfg(windows)]',
        ),
        patches=(),
    ),
    Guard(
        name='klm-arena-boundary-guard',
        file='EngineRust/src/klm.rs',
        checks=(
            'while max_len > 0 && !s.is_char_boundary(max_len) {',
        ),
        patches=(),
    ),
    Guard(
        name='engine-appearance-font-clamp-guard',
        file='EngineRust/src/engine.rs',
        checks=(
            'app.candidate_font_size = sz.clamp(11, 32);',
        ),
        patches=(),
    ),
    Guard(
        name='engine-cursor-follow-canonical-guard',
        file='EngineRust/src/engine.rs',
        checks=(
            'root.get_str("KeyboardFormShouldFollowCursor").is_some()',
            'root.get_bool("ShouldKeyboardFollowCursor", true)',
        ),
        patches=(),
    ),
    Guard(
        name='user-db-immutable-read-guard',
        file='EngineRust/src/user_db.rs',
        checks=(
            'pub fn is_checkpointed_for_immutable_read(&self) -> bool {',
            'last_verified_storage',
        ),
        patches=(),
    ),
    Guard(
        name='macos-ffi-path-prefix-guard',
        file='EngineRust/src/macos_ffi.rs',
        checks=(
            '.get(..8)',
            '&raw_str[8..]',
        ),
        patches=(),
    ),
    Guard(
        name='pinyin-inline-unicode-tests',
        file='EngineRust/src/pinyin.rs',
        checks=(
            'fn test_unicode_boundary_segment_alpha_run_never_panics() {',
            'fn test_unicode_boundary_consume_prefix_bytes() {',
        ),
        patches=(),
    ),
    Guard(
        name='cantonese-inline-unicode-tests',
        file='EngineRust/src/cantonese.rs',
        checks=(
            'fn test_unicode_boundary_newyale_prefix_helper() {',
            'fn test_unicode_boundary_shift_toggle_and_preedit_never_panic() {',
        ),
        patches=(),
    ),
    Guard(
        name='plist-inline-unicode-tests',
        file='EngineRust/src/plist.rs',
        checks=(
            'fn test_unicode_boundary_plist_entities_and_multibyte_tags() {',
        ),
        patches=(),
    ),
    Guard(
        name='engine-inline-unicode-tests',
        file='EngineRust/src/engine.rs',
        checks=(
            'fn test_unicode_boundary_onekey_prefixes_and_custom_lines() {',
        ),
        patches=(),
    ),
    Guard(
        name='cin-inline-unicode-tests',
        file='EngineRust/src/cin.rs',
        checks=(
            'fn test_unicode_boundary_cin_localized_name_and_decoding() {',
        ),
        patches=(),
    ),
    Guard(
        name='klm-plane2-arena-test',
        file='EngineRust/src/klm.rs',
        checks=(
            'let mut plane2 = String::new();',
        ),
        patches=(),
    ),
    Guard(
        name='macos-ffi-verbatim-unicode-test',
        file='EngineRust/src/macos_ffi.rs',
        checks=(
            '// Additional verbatim / UNC-like and mixed Unicode/space/percent/backslash paths.',
        ),
        patches=(),
    ),
)


def action_required(guard: Guard, detail: str) -> str:
    return (
        f"[ACTION REQUIRED] {guard.name} ({guard.file}): {detail}; "
        "upstream changed; port the fork fix/tests upstream to KeyKeyWin "
        "or update sync guard"
    )


def check_required_artifacts(repo_root: Path) -> list[str]:
    errors: list[str] = []
    for rel in REQUIRED_ARTIFACTS:
        path = repo_root / rel
        try:
            ok = path.is_file() and path.stat().st_size > 0
        except OSError:
            ok = False
        if not ok:
            errors.append(f"[ACTION REQUIRED] missing fork test/script artifact: {rel}")
    return errors


def apply_guards(repo_root: Path) -> int:
    errors = check_required_artifacts(repo_root)
    if errors:
        for message in errors:
            print(message, file=sys.stderr)
        print(
            f"[FAIL] Sync guards: {len(errors)} missing artifact(s); "
            "no files were modified",
            file=sys.stderr,
        )
        return 1

    files: dict[str, tuple[str, str] | None] = {}
    dirty: set[str] = set()
    applied: list[Guard] = []

    for guard in GUARDS:
        rel = guard.file
        if rel not in files:
            path = repo_root / rel
            if not path.is_file():
                files[rel] = None
                errors.append(action_required(guard, "file missing"))
                continue
            raw = path.read_bytes()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                files[rel] = None
                errors.append(action_required(guard, f"file is not valid UTF-8: {exc}"))
                continue
            eol = "\r\n" if b"\r\n" in raw else "\n"
            files[rel] = (eol, text.replace("\r\n", "\n"))

        entry = files[rel]
        if entry is None:
            continue
        eol, norm = entry

        if all(pattern in norm for pattern in guard.checks):
            continue

        if not guard.patches:
            errors.append(action_required(guard, "expected pattern not found"))
            continue

        updated = norm
        failure: str | None = None
        for index, patch in enumerate(guard.patches, 1):
            count = updated.count(patch.before)
            if count != 1:
                failure = action_required(
                    guard,
                    f"upstream anchor #{index} matched {count} times (expected 1)",
                )
                break
            updated = updated.replace(patch.before, patch.after, 1)
        if failure is not None:
            errors.append(failure)
            continue

        missing = [pattern for pattern in guard.checks if pattern not in updated]
        if missing:
            errors.append(
                action_required(
                    guard,
                    f"post-patch verification failed for {len(missing)} pattern(s)",
                )
            )
            continue

        files[rel] = (eol, updated)
        dirty.add(rel)
        applied.append(guard)

    if errors:
        for message in errors:
            print(message, file=sys.stderr)
        print(
            f"[FAIL] Sync guards: {len(errors)} error(s); no files were modified",
            file=sys.stderr,
        )
        return 1

    for rel in sorted(dirty):
        entry = files[rel]
        assert entry is not None
        eol, norm = entry
        (repo_root / rel).write_bytes(norm.replace("\n", eol).encode("utf-8"))

    for guard in applied:
        print(f"[GUARD] applied {guard.name} to {guard.file}")

    print(f"[PASS] Applied/verified {len(GUARDS)} sync guards")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Apply idempotent KeyKeyMac sync guards to EngineRust sources and "
            "verify required fork test/script artifacts."
        )
    )
    parser.add_argument(
        "--repo-root",
        default=".",
        help="Repository root containing EngineRust/ and Tools/ (default: cwd)",
    )
    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root).resolve()
    if not repo_root.is_dir():
        print(f"[ERROR] Repository root not found: {repo_root}", file=sys.stderr)
        return 1
    return apply_guards(repo_root)


if __name__ == "__main__":
    raise SystemExit(main())
