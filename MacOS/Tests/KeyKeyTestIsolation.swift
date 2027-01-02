import Foundation

/// Hermetic per-run temporary directory helpers shared by all Swift test suites.
///
/// The fixture runner / build script export `KEYKEY_TEST_ROOT` plus isolated
/// `TMPDIR`, `KEYKEY_USER_DIR`, `KEYKEY_DATA_DIR` and `KEYKEY_UPDATE_STAGING_ROOT`
/// paths. When a test binary is launched directly (without those variables) this
/// helper falls back to a unique process-scoped root under `NSTemporaryDirectory()`
/// that is removed on exit unless `KEYKEY_KEEP_TEST_TMP=1`.
public enum KeyKeyTestIsolation {
    private static let lock = NSLock()
    private static var sequence: UInt64 = 0

    fileprivate static let fallbackRootPath: String = {
        let base = NSTemporaryDirectory()
        let path = uniquePath(prefix: "kk-test-fallback-root", base: base)
        createPrivateDirectory(atPath: path)
        atexit(keyKeyTestIsolationCleanupAtExit)
        return path
    }()

    private static func nextSequence() -> UInt64 {
        lock.lock()
        defer { lock.unlock() }
        sequence += 1
        return sequence
    }

    fileprivate static func uniqueName(prefix: String) -> String {
        let trimmed = prefix.trimmingCharacters(in: .whitespacesAndNewlines)
        let effective = trimmed.isEmpty ? "kk-test" : trimmed
        let pid = ProcessInfo.processInfo.processIdentifier
        let seq = nextSequence()
        return "\(effective)_\(pid)_\(seq)_\(UUID().uuidString)"
    }

    fileprivate static func uniquePath(prefix: String, base: String) -> String {
        return (base as NSString).appendingPathComponent(uniqueName(prefix: prefix))
    }

    @discardableResult
    fileprivate static func createPrivateDirectory(atPath path: String) -> Bool {
        let fm = FileManager.default
        do {
            try fm.createDirectory(
                atPath: path,
                withIntermediateDirectories: true,
                attributes: [.posixPermissions: 0o700]
            )
            try? fm.setAttributes([.posixPermissions: 0o700], ofItemAtPath: path)
            return true
        } catch {
            return fm.fileExists(atPath: path)
        }
    }

    private static func standardized(_ path: String) -> String {
        return URL(fileURLWithPath: path).standardizedFileURL.path
    }

    private static func envValue(_ key: String) -> String? {
        guard let raw = ProcessInfo.processInfo.environment[key] else { return nil }
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? nil : raw
    }

    /// Root directory owned by the current test run.
    public static func runRoot() -> String {
        if let configured = envValue("KEYKEY_TEST_ROOT") {
            let root = standardized(configured)
            createPrivateDirectory(atPath: root)
            return root
        }
        let root = standardized(fallbackRootPath)
        createPrivateDirectory(atPath: root)
        return root
    }

    /// Per-run user data directory (`KEYKEY_USER_DIR` when set; otherwise `<runRoot>/user`).
    public static func userDir() -> String {
        if let configured = envValue("KEYKEY_USER_DIR") {
            let dir = standardized(configured)
            createPrivateDirectory(atPath: dir)
            return dir
        }
        let dir = standardized((runRoot() as NSString).appendingPathComponent("user"))
        createPrivateDirectory(atPath: dir)
        return dir
    }

    /// Per-run updater staging base (`KEYKEY_UPDATE_STAGING_ROOT` when absolute; otherwise `<runRoot>/staging`).
    public static func updateStagingRoot() -> String {
        if let configured = envValue("KEYKEY_UPDATE_STAGING_ROOT"), configured.hasPrefix("/") {
            let dir = standardized(configured)
            createPrivateDirectory(atPath: dir)
            return dir
        }
        let dir = standardized((runRoot() as NSString).appendingPathComponent("staging"))
        createPrivateDirectory(atPath: dir)
        return dir
    }

    /// Read-only fixture data directory override (`KEYKEY_DATA_DIR`) if provided.
    public static func dataDir() -> String? {
        guard let configured = envValue("KEYKEY_DATA_DIR") else { return nil }
        return standardized(configured)
    }

    private static func scratchDirectory() -> String {
        let dir = standardized((runRoot() as NSString).appendingPathComponent("scratch"))
        createPrivateDirectory(atPath: dir)
        return dir
    }

    /// Creates a unique 0700 directory owned by this test run under the run root.
    public static func makeDirectory(prefix: String = "kk-test") -> String {
        let base = scratchDirectory()
        let path = uniquePath(prefix: prefix, base: base)
        createPrivateDirectory(atPath: path)
        return path
    }

    /// Creates a unique 0600 file owned by this test run under the run root.
    public static func makeTempFile(prefix: String = "kk-test", contents: Data = Data()) throws -> String {
        let base = scratchDirectory()
        let path = uniquePath(prefix: prefix, base: base)
        try contents.write(to: URL(fileURLWithPath: path), options: .atomic)
        try? FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: path)
        return path
    }

    /// Removes a path only when it is strictly inside this run's root (never another run's data).
    public static func remove(_ path: String) {
        let root = runRoot()
        let target = standardized(path)
        guard target != root, target.hasPrefix(root + "/") else { return }
        let resolvedRoot = URL(fileURLWithPath: root).resolvingSymlinksInPath().path
        let resolvedTarget = URL(fileURLWithPath: target).resolvingSymlinksInPath().path
        guard resolvedTarget != resolvedRoot, resolvedTarget.hasPrefix(resolvedRoot + "/") else { return }
        let fm = FileManager.default
        guard fm.fileExists(atPath: target) else { return }
        try? fm.removeItem(atPath: target)
    }

    /// Runs `body` with a unique temporary directory that is removed on both success and failure.
    public static func withTestTempDirectory<T>(
        prefix: String = "kk-test",
        _ body: (String) throws -> T
    ) rethrows -> T {
        let dir = makeDirectory(prefix: prefix)
        defer { remove(dir) }
        return try body(dir)
    }

    /// Sets test-only directory environment overrides when they are absent; never touches the real home.
    public static func setEnvironmentOverridesIfNeeded() {
        let root = runRoot()
        if envValue("KEYKEY_TEST_ROOT") == nil {
            // Overwrite blank/whitespace values normalized as absent; nonblank caller
            // overrides never reach this branch and remain unchanged.
            setenv("KEYKEY_TEST_ROOT", root, 1)
        }
        let user = userDir()
        if envValue("KEYKEY_USER_DIR") == nil {
            setenv("KEYKEY_USER_DIR", user, 1)
        }
        let staging = updateStagingRoot()
        if envValue("KEYKEY_UPDATE_STAGING_ROOT") == nil
            || !(envValue("KEYKEY_UPDATE_STAGING_ROOT")?.hasPrefix("/") ?? false) {
            setenv("KEYKEY_UPDATE_STAGING_ROOT", staging, 1)
        }
        unsetenv("KEYKEYWIN_USER_DIR")
        unsetenv("KEYKEYWIN_DATA_DIR")
    }

    fileprivate static func cleanupFallbackRootOnExit() {
        let path = fallbackRootPath
        if envValue("KEYKEY_KEEP_TEST_TMP") == "1" {
            print("[INFO] Kept test root: \(path)")
        } else {
            try? FileManager.default.removeItem(atPath: path)
        }
    }
}

private func keyKeyTestIsolationCleanupAtExit() {
    KeyKeyTestIsolation.cleanupFallbackRootOnExit()
}
