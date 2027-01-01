//! Deterministic Unicode/UTF-8 string-boundary regression tests across public engine APIs.
//!
//! Corpus: CJK `"香港測試"`, HKSCS Plane-2 `"𨋢"`, emoji/ZWJ `"👨‍👩‍👧‍👦😀"`,
//! combining `"e\u{0301}"`, mixed `"香ABC港"`, odd paths, empty, single ASCII, max lengths,
//! and malformed/truncated byte sequences.

use std::collections::BTreeMap;
use std::fs;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};

use keykey_engine::cantonese::{
    cantonese_qstring_to_user_reading, is_valid_cantonese_prefix, jyutping_toned_to_scheme,
    parse_cantonese_syllable, parse_user_cantonese_qstring, split_jyutping_syllable,
    CantoneseScheme, SmartCantoneseComposer,
};
use keykey_engine::cin::{CinTable, UiLocale};
use keykey_engine::engine::{
    parse_custom_associated_phrases_bytes, parse_custom_associated_phrases_str,
    parse_custom_english_translation_bytes, parse_custom_english_translation_str, EngineRuntime,
    EngineSession, KEY_RETURN,
};
use keykey_engine::klm::{build_klm_bytes, KlmBuildInput, LexiconStore};
use keykey_engine::pinyin::{
    parse_pinyin_stream, split_pinyin_syllable_ascii, HanyuPinyinComposer,
};
use keykey_engine::plist::{parse_plist_str, PlistValue};
use keykey_engine::user_db::UserLearningCache;

const CORPUS: &[&str] = &[
    "香港測試",
    "𨋢",
    "👨‍👩‍👧‍👦😀",
    "e\u{0301}",
    "香ABC港",
    "",
    "a",
];

fn temp_dir(tag: &str) -> PathBuf {
    static SEQ: AtomicU64 = AtomicU64::new(0);
    let n = SEQ.fetch_add(1, Ordering::SeqCst);
    let path = std::env::temp_dir().join(format!(
        "kk_text_boundary_{}_{}_{}",
        std::process::id(),
        tag,
        n
    ));
    let _ = fs::remove_dir_all(&path);
    fs::create_dir_all(&path).expect("create temp dir");
    path
}

fn build_mini_store() -> LexiconStore {
    let mut unigrams = BTreeMap::new();
    for (q, text) in [
        ("@C:nei", "你"),
        ("@C:hoeng", "香"),
        ("@C:gong", "港"),
        ("@C:loeng", "兩"),
        ("@C:go", "個"),
        ("@C:m", "唔"),
        ("@C:goi", "該"),
        ("@C:saai", "晒"),
    ] {
        unigrams.insert(
            q.to_string(),
            vec![(text.to_string(), -1.5f32, -0.2f32)],
        );
    }
    let bytes = build_klm_bytes(&KlmBuildInput {
        version: "unicode-boundary-test".to_string(),
        unigrams,
        bigrams: Vec::new(),
        bpmf_fwd: BTreeMap::new(),
        bpmf_rev: BTreeMap::new(),
        assoc: BTreeMap::from([("香".to_string(), "港,𨋢,😀".to_string())]),
        tc2sc_stage0: BTreeMap::new(),
        tc2sc_stage1: BTreeMap::new(),
        system_cins: Vec::new(),
        canned_messages_xml: String::new(),
    })
    .expect("build mini KLM");
    LexiconStore::from_owned_bytes(bytes).expect("load mini KLM")
}

#[test]
fn plist_public_unicode_and_malformed_boundaries_never_panic() {
    let valid = "\u{FEFF}<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<plist version=\"1.0\"><dict>
<key>香😀𨋢</key><string>香港測試 &amp; 𨋢 &lt;😀&gt; e&#x0301;</string>
<key>CDATA</key><string><![CDATA[👨‍👩‍👧‍👦<&𨋢>]]></string>
<key>Mix</key><string>香ABC港</string>
<key>Empty</key><string/>
</dict></plist>";
    let parsed = parse_plist_str(valid).expect("unicode plist parses");
    assert_eq!(
        parsed.get_str("香😀𨋢"),
        Some("香港測試 & 𨋢 <😀> e\u{0301}")
    );
    assert_eq!(parsed.get_str("CDATA"), Some("👨‍👩‍👧‍👦<&𨋢>"));
    assert_eq!(parsed.get_str("Mix"), Some("香ABC港"));
    assert_eq!(parsed.get_str("Empty"), Some(""));

    let max_xml = format!(
        "<plist version=\"1.0\"><dict><key>Max</key><string>{}</string></dict></plist>",
        "香".repeat(1024)
    );
    assert_eq!(
        parse_plist_str(&max_xml)
            .ok()
            .and_then(|p| p.get_str("Max").map(|s| s.chars().count())),
        Some(1024)
    );

    let malformed = [
        "",
        "&",
        "<",
        "<plist",
        "<string>&#x;</string>",
        "<string>&#xD800;</string>",
        "<string>&#x110000;</string>",
        "<string>&香;</string>",
        "<string>&𨋢",
        "<string>香😀𨋢",
        "<string><!-- 香😀",
        "<string><![CDATA[👨‍👩‍👧‍👦",
        "<plist><dict><key>😀</key>",
        "<?xml",
        "<!-- 香😀",
        "<string>e\u{0301}&amp;香",
    ];
    for input in malformed {
        let _ = parse_plist_str(input);
    }
    // Malformed documents surface an Err rather than panicking (or may parse a valid prefix).
    let truncated = parse_plist_str("<plist><dict><key>香😀");
    assert!(!matches!(truncated, Ok(PlistValue::Dict(_))));
}

#[test]
fn cin_public_unicode_ids_and_byte_decoding() {
    for (id, want) in [
        ("Generic-𨋢-cin", "𨋢"),
        ("Generic-香港測試-cin", "香港測試"),
        ("Generic-😀-cin", "😀"),
        ("Generic-e\u{0301}-cin", "e\u{0301}"),
        ("Generic-香ABC港-cin", "香ABC港"),
        ("Generic--cin", "Generic--cin"),
        ("", ""),
    ] {
        let tbl = CinTable::parse_str(id, "%gen_inp\n%chardef begin\na 日\n%chardef end\n")
            .expect("minimal cin");
        assert_eq!(tbl.localized_name("en"), want);
    }

    assert_eq!(CinTable::decode_cin_bytes(&[0xEF, 0xBB, 0xBF]).unwrap(), "");
    assert_eq!(CinTable::decode_cin_bytes(&[0xFF, 0xFE]).unwrap(), "");
    assert_eq!(CinTable::decode_cin_bytes(&[0xFE, 0xFF]).unwrap(), "");
    assert!(CinTable::decode_cin_bytes(&[]).is_err());
    assert!(CinTable::decode_cin_bytes(&[0xFF, 0xFE, 0x41]).is_err());
    assert!(CinTable::decode_cin_bytes(&[0xFE, 0xFF, 0x00]).is_err());
    assert!(CinTable::decode_cin_bytes(&[0xEF, 0xBB, 0xBF, 0xE9]).is_err());
    assert!(CinTable::decode_cin_bytes(&[0xFF, 0xFE, 0x00, 0xD8]).is_err());

    let mut le = vec![0xFFu8, 0xFE];
    let sample = "%gen_inp\n%ename 測試𨋢\n%chardef begin\na 香𨋢😀\n%chardef end\n";
    for u in sample.encode_utf16() {
        le.extend_from_slice(&u.to_le_bytes());
    }
    assert_eq!(CinTable::decode_cin_bytes(&le).unwrap(), sample);

    let mut big5 = b"%ename HK\n%chardef begin\nhk ".to_vec();
    big5.extend_from_slice(&[0xAD, 0xBB, 0xB4, 0xE4]); // 香港
    big5.extend_from_slice(b"\n%chardef end\n");
    let decoded = CinTable::decode_cin_bytes(&big5).expect("cp950 decode");
    assert!(decoded.contains("香港"));
    assert_eq!(UiLocale::from_tag("zh_HK"), UiLocale::ZhHk);
}

#[test]
fn pinyin_public_unicode_corpus_and_composer_bounds() {
    for s in CORPUS {
        if !s.is_ascii() {
            assert!(
                parse_pinyin_stream(s).is_empty(),
                "non-ASCII pinyin stream {s:?} must be rejected"
            );
            assert_eq!(split_pinyin_syllable_ascii(s), None);
        }
        let _ = split_pinyin_syllable_ascii(s);
    }
    for raw in [
        "香港測試",
        "𨋢",
        "👨‍👩‍👧‍👦😀",
        "e\u{0301}",
        "香ABC港",
        "xiang港",
        "a'香",
        "'",
        "a1'",
    ] {
        let _ = parse_pinyin_stream(raw);
    }
    assert_eq!(parse_pinyin_stream("xianggang")[0].len(), 2);
    assert_eq!(parse_pinyin_stream("xi'an")[0].len(), 2);
    assert_eq!(parse_pinyin_stream("a")[0][0].text, "a");
    assert!(parse_pinyin_stream("").is_empty());
    assert!(parse_pinyin_stream(&"a".repeat(1024)).is_empty());

    let mut composer = HanyuPinyinComposer::new();
    for ch in "xiang".chars() {
        assert!(composer.push_letter(ch));
    }
    for ch in ['香', '𨋢', '😀', '\u{0301}'] {
        // Non-ASCII scalars are rejected without slicing into multibyte UTF-8.
        assert!(!composer.push_letter(ch));
    }
    let mut punct = HanyuPinyinComposer::new();
    for ch in "xiang".chars() {
        assert!(punct.push_letter(ch));
    }
    let _ = punct.push_apostrophe();
    let _ = punct.push_tone_digit('1');
    let _ = punct.raw_ascii_text();
    composer.consume_prefix_bytes(2);
    assert_eq!(composer.raw_ascii_text(), "ang");
    composer.consume_prefix_bytes(3);
    assert!(composer.is_empty());
    composer.consume_prefix_bytes(999);
    assert!(composer.is_empty());
}

#[test]
fn cantonese_public_unicode_strings_and_composer_literal_mix() {
    for raw in [
        "香港測試",
        "𨋢",
        "👨‍👩‍👧‍👦😀",
        "e\u{0301}",
        "香ABC港",
        "",
        "a",
        "heoi1",
        "nei5",
    ] {
        let _ = split_jyutping_syllable(raw);
        let _ = parse_cantonese_syllable(CantoneseScheme::NewYale, raw);
        let _ = parse_cantonese_syllable(CantoneseScheme::Yale, raw);
        let _ = parse_cantonese_syllable(CantoneseScheme::Jyutping, raw);
        let _ = parse_cantonese_syllable(CantoneseScheme::EduHK, raw);
        let _ = parse_cantonese_syllable(CantoneseScheme::SidneyLau, raw);
        let _ = is_valid_cantonese_prefix(CantoneseScheme::Jyutping, raw);
        let _ = parse_user_cantonese_qstring(raw, 3, true);
        let _ = cantonese_qstring_to_user_reading(raw);
        let _ = jyutping_toned_to_scheme(CantoneseScheme::NewYale, raw, false);
    }
    let (heoi_base, heoi_tone) = split_jyutping_syllable("heoi3").expect("valid syllable");
    assert_eq!(heoi_base, "heoi");
    assert_eq!(heoi_tone, Some(3));
    assert!(split_jyutping_syllable("香").is_none());
    assert!(split_jyutping_syllable("e\u{0301}").is_none());

    let store = build_mini_store();
    let cache = UserLearningCache::default();
    let mut composer = SmartCantoneseComposer::new(CantoneseScheme::NewYale, true, 24, false);
    for ch in "nei".chars() {
        composer.insert_key_char(ch, &store, &cache);
    }
    composer.insert_literal_slot(
        "@X:emoji".to_string(),
        "😀".to_string(),
        "😀".to_string(),
        false,
        &store,
        &cache,
    );
    for ch in "hoeng".chars() {
        composer.insert_key_char(ch, &store, &cache);
    }
    let text = composer.full_text();
    assert!(text.contains('😀'));
    let (utf16_text, cursor_utf16, highlights) = composer.build_utf16_view();
    assert_eq!(utf16_text, text);
    assert!(cursor_utf16 <= utf16_text.encode_utf16().count());
    for (start, len) in highlights {
        assert!(start + len <= utf16_text.encode_utf16().count());
    }
    let raw = composer.shift_toggle_raw_text(|s| s.to_string());
    assert!(raw.contains('😀'));
    let _ = composer.formatted_preedit();

    // Malformed pins / direct non-ASCII literal state must never panic.
    composer.insert_literal_slot(
        "@X:hkscs".to_string(),
        "𨋢".to_string(),
        "𨋢".to_string(),
        false,
        &store,
        &cache,
    );
    let _ = composer.shift_toggle_raw_text(|s| s.to_string());
    let _ = composer.formatted_preedit();
    let _ = composer.build_utf16_view();
}

#[test]
fn engine_public_custom_line_parsers_and_runtime_unicode_commit() {
    let assoc = parse_custom_associated_phrases_str(
        "香\t𨋢,😀,e\u{0301}\n😀\t香ABC港\n港\t測試\n",
    );
    assert_eq!(
        assoc.get("香"),
        Some(&vec![
            "𨋢".to_string(),
            "😀".to_string(),
            "e\u{0301}".to_string()
        ])
    );
    assert_eq!(assoc.get("😀"), Some(&vec!["香ABC港".to_string()]));
    assert_eq!(assoc.get("港"), Some(&vec!["測試".to_string()]));
    let assoc_bytes = parse_custom_associated_phrases_bytes(
        "\u{FEFF}香\t𨋢,😀\n".as_bytes(),
    )
    .expect("BOM + unicode assoc bytes");
    assert_eq!(assoc_bytes.get("香").map(Vec::len), Some(2));
    assert!(parse_custom_associated_phrases_bytes(&[0xEF, 0xBB, 0xBF, 0xE9]).is_err());
    for bad in [
        "",
        "香",
        "香\t",
        "香\t𨋢\u{0001}",
        "😀",
        "香\t香港測試香港測試香港測試香港測試香港測試",
    ] {
        let _ = parse_custom_associated_phrases_str(bad);
    }

    let en = parse_custom_english_translation_str(
        "lift = 𨋢, 😀, e\u{0301}\nbut = 但係, 測試\n",
    );
    assert_eq!(
        en.get("lift"),
        Some(&vec![
            "𨋢".to_string(),
            "😀".to_string(),
            "e\u{0301}".to_string()
        ])
    );
    assert_eq!(en.get("but"), Some(&vec!["但係".to_string(), "測試".to_string()]));
    assert!(en.get("香").is_none());
    assert!(parse_custom_english_translation_bytes(&[0xFF, 0xFE, 0x41]).is_err());
    for bad in [
        "",
        "lift",
        "lift =",
        "𨋢 = 香",
        "lift = 𨋢\u{0001}",
        "lift = 香港測試香港測試香港測試香港測試香港測試香港測試香港測試香港測試香港測試香港測試香港測試香港測試香港測試",
    ] {
        let _ = parse_custom_english_translation_str(bad);
    }

    // Public runtime/session Unicode direct commit + empty/max boundaries.
    let root = temp_dir("runtime");
    let data_dir = root.join("data");
    let db_dir = data_dir.join("Databases");
    fs::create_dir_all(&db_dir).expect("create data dir");
    let klm_bytes = build_klm_bytes(&KlmBuildInput {
        version: "unicode-boundary-test".to_string(),
        unigrams: BTreeMap::new(),
        bigrams: Vec::new(),
        bpmf_fwd: BTreeMap::new(),
        bpmf_rev: BTreeMap::new(),
        assoc: BTreeMap::new(),
        tc2sc_stage0: BTreeMap::new(),
        tc2sc_stage1: BTreeMap::new(),
        system_cins: Vec::new(),
        canned_messages_xml: String::new(),
    })
    .expect("build empty test KLM");
    fs::write(db_dir.join("KeyKeyLexicon.klm"), klm_bytes).expect("write KLM");
    let user_dir = root.join("user");
    fs::create_dir_all(&user_dir).expect("create user dir");

    let mut rt = EngineRuntime::initialize(data_dir, user_dir, "zh_HK".to_string())
        .expect("initialize runtime");
    let mut sess = EngineSession::new();
    sess.activate(&mut rt);

    for text in [
        "香港測試",
        "𨋢",
        "👨‍👩‍👧‍👦😀",
        "e\u{0301}",
        "香ABC港",
        "",
        "a",
        &"香".repeat(1024),
    ] {
        let snap = sess.commit_direct_text(&mut rt, text);
        assert_eq!(snap.committed_text, text);
        let after = sess.handle_ov_key(&mut rt, KEY_RETURN, 0, "");
        let _ = after;
    }
    let (_, _, _) = (sess.is_composing(), rt.is_simplified_chinese_enabled(), 0u8);

    let _ = fs::remove_dir_all(&root);
}
