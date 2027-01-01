import Foundation
import CryptoKit

// MARK: - Deterministic Updater Verification Tests (No Live Network)
//
// Covers strict SHA256SUMS.txt grammar, release metadata/asset provenance and API
// digest validation, build-time channel configuration, fail-closed staging/cleanup,
// trilingual failure guidance, and explicit "Open Installer" behavior.

private final class UpdaterMockTransport: KeyKeyHTTPTransport, @unchecked Sendable {
    typealias Handler = (URL, Bool) async throws -> (Data, HTTPURLResponse)

    var handler: Handler
    private let lock = NSLock()
    private var recordedRequests: [(url: URL, acceptJSON: Bool)] = []

    var requests: [(url: URL, acceptJSON: Bool)] {
        lock.lock()
        defer { lock.unlock() }
        return recordedRequests
    }

    init(handler: @escaping Handler) {
        self.handler = handler
    }

    func get(_ url: URL, acceptJSON: Bool) async throws -> (Data, HTTPURLResponse) {
        lock.lock()
        recordedRequests.append((url, acceptJSON))
        lock.unlock()
        return try await handler(url, acceptJSON)
    }
}

private final class UpdaterResultBox<T>: @unchecked Sendable {
    private let lock = NSLock()
    private var storedValue: T?
    private var finished = false

    func set(_ value: T) {
        lock.lock()
        storedValue = value
        finished = true
        lock.unlock()
    }

    var isFinished: Bool {
        lock.lock()
        defer { lock.unlock() }
        return finished
    }

    var value: T? {
        lock.lock()
        defer { lock.unlock() }
        return storedValue
    }
}

private final class UpdaterTestGate: @unchecked Sendable {
    private let lock = NSLock()
    private var isOpen = false
    private var waiters: [CheckedContinuation<Void, Never>] = []

    func wait() async {
        await withCheckedContinuation { continuation in
            lock.lock()
            if isOpen {
                lock.unlock()
                continuation.resume()
            } else {
                waiters.append(continuation)
                lock.unlock()
            }
        }
    }

    func open() {
        lock.lock()
        isOpen = true
        let pending = waiters
        waiters.removeAll()
        lock.unlock()
        for waiter in pending { waiter.resume() }
    }
}

private func updaterAwait<T>(_ operation: @escaping () async -> T, timeout: TimeInterval = 10.0) -> T? {
    let box = UpdaterResultBox<T>()
    Task {
        let value = await operation()
        box.set(value)
    }
    let completed = updaterWaitUntil(timeout: timeout) { box.isFinished }
    return completed ? box.value : nil
}

private func updaterWaitUntil(timeout: TimeInterval = 5.0, _ condition: () -> Bool) -> Bool {
    let deadline = Date().addingTimeInterval(timeout)
    while !condition() {
        if Date() >= deadline { return false }
        RunLoop.main.run(until: Date().addingTimeInterval(0.01))
    }
    return true
}

private func updaterSHA256Hex(_ data: Data) -> String {
    return SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
}

private func updaterHTTPResponse(
    _ data: Data,
    status: Int = 200,
    headers: [String: String] = [:],
    url: URL? = nil
) -> HTTPURLResponse {
    let fallback = URL(string: "https://api.github.com/")!
    return HTTPURLResponse(
        url: url ?? fallback,
        statusCode: status,
        httpVersion: "HTTP/1.1",
        headerFields: headers
    )!
}

private func updaterChannel() -> KeyKeyUpdateChannel {
    return KeyKeyUpdateChannel.configured!
}

private func updaterStagingDirs() -> [URL] {
    return KeyKeyUpdateChecker.stagingDirectories()
}

private func updaterManifestLine(_ digest: String, _ name: String) -> String {
    return "\(digest)  \(name)\n"
}

private func updaterReleaseJSON(
    tag: String = "v1.2.0",
    version: String = "1.2.0",
    htmlURL: String? = nil,
    includeHTMLURL: Bool = true,
    owner: String? = nil,
    repo: String? = nil,
    includePkg: Bool = true,
    includeDMG: Bool = false,
    includeSums: Bool = true,
    pkgURL: String? = nil,
    dmgURL: String? = nil,
    sumsURL: String? = nil,
    pkgDigest: Any? = nil,
    dmgDigest: Any? = nil,
    sumsDigest: Any? = nil,
    tagValue: Any? = nil,
    assetsOverride: Any? = nil
) -> Data {
    let ch = updaterChannel()
    let effectiveOwner = owner ?? ch.owner
    let effectiveRepo = repo ?? ch.repo
    var obj: [String: Any] = [:]
    if let tagValue = tagValue {
        obj["tag_name"] = tagValue
    } else {
        obj["tag_name"] = tag
    }
    if includeHTMLURL {
        obj["html_url"] = htmlURL ?? "https://github.com/\(effectiveOwner)/\(effectiveRepo)/releases/tag/\(tag)"
    }
    let base = "https://github.com/\(effectiveOwner)/\(effectiveRepo)/releases/download/\(tag)"
    var assets: [[String: Any]] = []
    if includeSums {
        var a: [String: Any] = [
            "name": "SHA256SUMS.txt",
            "browser_download_url": sumsURL ?? "\(base)/SHA256SUMS.txt"
        ]
        if let d = sumsDigest { a["digest"] = d }
        assets.append(a)
    }
    if includePkg {
        var a: [String: Any] = [
            "name": "KeyKeyMac-\(version).pkg",
            "browser_download_url": pkgURL ?? "\(base)/KeyKeyMac-\(version).pkg"
        ]
        if let d = pkgDigest { a["digest"] = d }
        assets.append(a)
    }
    if includeDMG {
        var a: [String: Any] = [
            "name": "KeyKeyMac-\(version)-Universal.dmg",
            "browser_download_url": dmgURL ?? "\(base)/KeyKeyMac-\(version)-Universal.dmg"
        ]
        if let d = dmgDigest { a["digest"] = d }
        assets.append(a)
    }
    if let override = assetsOverride {
        obj["assets"] = override
    } else {
        obj["assets"] = assets
    }
    return try! JSONSerialization.data(withJSONObject: obj)
}

private func updaterCandidate(
    version: String = "1.2.0",
    rawTag: String? = nil,
    installerName: String? = nil,
    apiDigest: String? = nil
) -> KeyKeyReleaseCandidate {
    let ch = updaterChannel()
    let tag = rawTag ?? "v\(version)"
    let assetName = installerName ?? "KeyKeyMac-\(version).pkg"
    let page = URL(string: "https://github.com/\(ch.owner)/\(ch.repo)/releases/tag/\(tag)")!
    let sums = URL(string: "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/\(tag)/SHA256SUMS.txt")!
    let installerURL = URL(string: "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/\(tag)/\(assetName)")!
    return KeyKeyReleaseCandidate(
        rawTag: tag,
        version: version,
        releasePageURL: page,
        installer: KeyKeyReleaseAsset(name: assetName, downloadURL: installerURL, apiDigest: apiDigest),
        checksum: KeyKeyReleaseAsset(name: "SHA256SUMS.txt", downloadURL: sums, apiDigest: nil)
    )
}

private func updaterStatusFor(_ operation: @escaping () async -> KeyKeyUpdateStatus) -> KeyKeyUpdateStatus {
    if let result = updaterAwait(operation) {
        return result
    }
    return .failed(.network(statusCode: nil, detail: "Test timeout"))
}

private func updaterFailureCategory(_ status: KeyKeyUpdateStatus) -> KeyKeyUpdateFailureCategory? {
    if case .failed(let failure) = status { return failure.category }
    return nil
}

private func updaterCandidateFrom(_ status: KeyKeyUpdateStatus) -> KeyKeyReleaseCandidate? {
    if case .updateAvailable(let candidate) = status { return candidate }
    return nil
}

private func updaterExpectedFailure(_ result: Result<String, KeyKeyUpdateFailure>, _ label: String) {
    switch result {
    case .success:
        expect(false, label)
    case .failure(let failure):
        expect(true, "\(label) [\(failure.category)]")
    }
}

private func updaterDownloadTransport(
    manifestData: Data,
    installerData: Data,
    manifestStatus: Int = 200,
    installerStatus: Int = 200,
    manifestHeaders: [String: String] = [:],
    installerHeaders: [String: String] = [:],
    throwOnManifest: Error? = nil,
    throwOnInstaller: Error? = nil
) -> UpdaterMockTransport {
    return UpdaterMockTransport { url, _ in
        if url.lastPathComponent == "SHA256SUMS.txt" {
            if let err = throwOnManifest { throw err }
            return (manifestData, updaterHTTPResponse(manifestData, status: manifestStatus, headers: manifestHeaders))
        }
        if let err = throwOnInstaller { throw err }
        return (installerData, updaterHTTPResponse(installerData, status: installerStatus, headers: installerHeaders))
    }
}

@MainActor
func runUpdaterTests() {
    // Hermetic isolation: never touch the real home or shared system temp even when
    // this suite is launched directly without the runner's environment contract.
    KeyKeyTestIsolation.setEnvironmentOverridesIfNeeded()
    let validHex = String(repeating: "a", count: 64)
    let upperHex = String(repeating: "A", count: 64)
    let zeroHex = String(repeating: "0", count: 64)
    let installerAssetName = "KeyKeyMac-1.2.0.pkg"

    // MARK: U-MAN — Strict SHA256SUMS.txt grammar

    do {
        let withLF = KeyKeyChecksumManifest.digest(
            for: installerAssetName,
            from: Data(updaterManifestLine(validHex, installerAssetName).utf8)
        )
        expect(withLF == .success(validHex), "U-MAN-01: manifest accepts exact 64-hex entry with trailing LF")

        let withoutLF = KeyKeyChecksumManifest.digest(
            for: installerAssetName,
            from: Data("\(validHex)  \(installerAssetName)".utf8)
        )
        expect(withoutLF == .success(validHex), "U-MAN-01: manifest accepts exact entry without trailing LF")

        let uppercase = KeyKeyChecksumManifest.digest(
            for: installerAssetName,
            from: Data(updaterManifestLine(upperHex, installerAssetName).utf8)
        )
        expect(uppercase == .success(validHex), "U-MAN-01: uppercase hex is normalized to lowercase")

        let multi = "\(upperHex)  Other-1.2.0.dmg\n\(validHex)  \(installerAssetName)\n"
        let multiResult = KeyKeyChecksumManifest.digest(for: installerAssetName, from: Data(multi.utf8))
        expect(multiResult == .success(validHex), "U-MAN-01: selects exact entry among multiple entries")

        updaterExpectedFailure(
            KeyKeyChecksumManifest.digest(for: "", from: Data(updaterManifestLine(validHex, installerAssetName).utf8)),
            "U-MAN-01: manifest rejects empty asset name"
        )
        updaterExpectedFailure(
            KeyKeyChecksumManifest.digest(for: "../x", from: Data(updaterManifestLine(validHex, "../x").utf8)),
            "U-MAN-01: manifest rejects traversal asset name"
        )
        expect(KeyKeyChecksumManifest.isValidDigestHex(validHex), "U-MAN-01: isValidDigestHex accepts 64 hex")
        expect(!KeyKeyChecksumManifest.isValidDigestHex(String(repeating: "a", count: 63)), "U-MAN-01: isValidDigestHex rejects 63 hex")
        expect(!KeyKeyChecksumManifest.isValidDigestHex(String(repeating: "g", count: 64)), "U-MAN-01: isValidDigestHex rejects non-hex")

        // Missing entry
        let missing = KeyKeyChecksumManifest.digest(
            for: installerAssetName,
            from: Data(updaterManifestLine(validHex, "Other-1.2.0.dmg").utf8)
        )
        if case .failure(let failure) = missing {
            expect(failure.category == .missingChecksum, "U-MAN-02: missing entry reports missingChecksum")
        } else {
            expect(false, "U-MAN-02: missing entry rejected")
        }

        // Digest length / non-hex variants
        let shortHex = String(repeating: "a", count: 63)
        let longHex = String(repeating: "a", count: 65)
        let nonHex = String(repeating: "g", count: 64)
        let badDigestManifests = [
            shortHex,
            longHex,
            nonHex
        ]
        for (idx, badHex) in badDigestManifests.enumerated() {
            updaterExpectedFailure(
                KeyKeyChecksumManifest.digest(
                    for: installerAssetName,
                    from: Data("\(badHex)  \(installerAssetName)\n".utf8)
                ),
                "U-MAN-02: malformed digest variant \(idx)"
            )
        }

        // Separator and prefix variants
        let malformedLines = [
            "\(validHex) \(installerAssetName)\n",        // one space
            "\(validHex)   \(installerAssetName)\n",      // three spaces
            "\(validHex)\t\(installerAssetName)\n",       // tab
            "\(validHex)  *\(installerAssetName)\n",      // star prefix
            " \(validHex)  \(installerAssetName)\n",      // leading space
            "\(validHex)  \(installerAssetName) \n",      // trailing space
            "\(validHex)  \(installerAssetName)\(String(repeating: "a", count: 0))\n\(validHex)  \(installerAssetName)\n"
        ]
        for (idx, line) in malformedLines.enumerated() {
            updaterExpectedFailure(
                KeyKeyChecksumManifest.digest(for: installerAssetName, from: Data(line.utf8)),
                "U-MAN-02: rejects malformed manifest line \(idx)"
            )
        }

        // Duplicate filenames (same and conflicting digests)
        let duplicateSame = "\(validHex)  \(installerAssetName)\n\(validHex)  \(installerAssetName)\n"
        updaterExpectedFailure(
            KeyKeyChecksumManifest.digest(for: installerAssetName, from: Data(duplicateSame.utf8)),
            "U-MAN-03: rejects duplicate filename with same digest"
        )
        let duplicateConflict = "\(validHex)  \(installerAssetName)\n\(zeroHex)  \(installerAssetName)\n"
        updaterExpectedFailure(
            KeyKeyChecksumManifest.digest(for: installerAssetName, from: Data(duplicateConflict.utf8)),
            "U-MAN-03: rejects duplicate filename with conflicting digest"
        )

        // Encoding and line-ending rules
        let body = Data(updaterManifestLine(validHex, installerAssetName).utf8)
        updaterExpectedFailure(
            KeyKeyChecksumManifest.digest(for: installerAssetName, from: Data([0xEF, 0xBB, 0xBF]) + body),
            "U-MAN-03: rejects UTF-8 BOM"
        )
        updaterExpectedFailure(
            KeyKeyChecksumManifest.digest(for: installerAssetName, from: Data("\(validHex)  \(installerAssetName)\r\n".utf8)),
            "U-MAN-03: rejects CRLF line endings"
        )
        updaterExpectedFailure(
            KeyKeyChecksumManifest.digest(
                for: installerAssetName,
                from: Data("\(validHex)  Other.dmg\n\n\(validHex)  \(installerAssetName)\n".utf8)
            ),
            "U-MAN-03: rejects blank interior line"
        )
        updaterExpectedFailure(
            KeyKeyChecksumManifest.digest(
                for: installerAssetName,
                from: Data("\(validHex)  Other.dmg\n   \n\(validHex)  \(installerAssetName)\n".utf8)
            ),
            "U-MAN-03: rejects whitespace-only line"
        )
        updaterExpectedFailure(
            KeyKeyChecksumManifest.digest(for: installerAssetName, from: Data([0xFF])),
            "U-MAN-03: rejects invalid UTF-8"
        )
        updaterExpectedFailure(
            KeyKeyChecksumManifest.digest(for: installerAssetName, from: Data()),
            "U-MAN-03: rejects empty manifest data"
        )
        updaterExpectedFailure(
            KeyKeyChecksumManifest.digest(for: installerAssetName, from: Data("\n".utf8)),
            "U-MAN-03: rejects newline-only manifest"
        )
        updaterExpectedFailure(
            KeyKeyChecksumManifest.digest(
                for: installerAssetName,
                from: Data("\(validHex)  \(installerAssetName)\n\n".utf8)
            ),
            "U-MAN-03: rejects double trailing newline"
        )
        let oversized = Data(repeating: 0x61, count: KeyKeyChecksumManifest.maxBytes + 1)
        let oversizedResult = KeyKeyChecksumManifest.digest(for: installerAssetName, from: oversized)
        if case .failure(let failure) = oversizedResult {
            expect(failure.category == .sizeLimit, "U-MAN-03: rejects oversized manifest with sizeLimit")
        } else {
            expect(false, "U-MAN-03: rejects oversized manifest")
        }

        // Path-like / query-like filenames (both as target and as an extra entry)
        let unsafeNames = ["../x", "a/b", "a\\b", ".", "..", "a?b", "a#b", "a%20b", "a b", "a*b"]
        for (idx, unsafe) in unsafeNames.enumerated() {
            let line = "\(validHex)  \(unsafe)\n"
            updaterExpectedFailure(
                KeyKeyChecksumManifest.digest(for: installerAssetName, from: Data(line.utf8)),
                "U-MAN-04: rejects unsafe entry filename variant \(idx)"
            )
            let mixed = "\(validHex)  \(installerAssetName)\n\(line)"
            updaterExpectedFailure(
                KeyKeyChecksumManifest.digest(for: installerAssetName, from: Data(mixed.utf8)),
                "U-MAN-04: rejects manifest containing unsafe filename variant \(idx)"
            )
        }
    }

    // MARK: U-META / U-CHAN — Release metadata, provenance, digest, redirect policy

    do {
        let ch = updaterChannel()
        expect(ch.owner == KeyKeyBuildConfig.updateChannelOwner, "U-CHAN-01: configured owner matches generated config")
        expect(ch.repo == KeyKeyBuildConfig.updateChannelRepo, "U-CHAN-01: configured repo matches generated config")
        expect(ch.apiURL?.absoluteString == KeyKeyBuildConfig.updateChannelAPIURL, "U-CHAN-01: apiURL matches generated config")
        expect(ch.pageURL?.absoluteString == KeyKeyBuildConfig.updateChannelPageURL, "U-CHAN-01: pageURL matches generated config")
        expect(ch.downloadBaseURL?.absoluteString == KeyKeyBuildConfig.updateChannelDownloadBaseURL, "U-CHAN-01: downloadBaseURL matches generated config")
        expect(KeyKeyBuildConfig.updateChannelAPIURL.contains(ch.owner) && KeyKeyBuildConfig.updateChannelAPIURL.contains(ch.repo), "U-CHAN-01: generated API URL contains owner/repo")

        let invalidComponents = ["", ".", "..", "a/b", "a\\b", "a b", "a..b", ".hidden", "-dash", "a@b", "a?b"]
        var allInvalidRejected = true
        for value in invalidComponents {
            if KeyKeyUpdateChannel(owner: value, repo: ch.repo) != nil { allInvalidRejected = false }
            if KeyKeyUpdateChannel(owner: ch.owner, repo: value) != nil { allInvalidRejected = false }
        }
        expect(allInvalidRejected, "U-CHAN-01: channel rejects invalid owner/repo components")
        let otherChannel = KeyKeyUpdateChannel(owner: "other-owner", repo: ch.repo)
        expect(otherChannel != nil && otherChannel?.apiURL == nil, "U-CHAN-01: non-configured channel rejects generated API URL")
        let wrongChannel = otherChannel!
        let noRequestTransport = UpdaterMockTransport { _, _ in
            throw URLError(.badServerResponse)
        }
        let wrongChannelStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(channel: wrongChannel, transport: noRequestTransport)
        }
        expect(updaterFailureCategory(wrongChannelStatus) == .untrustedSource && noRequestTransport.requests.isEmpty,
               "U-META-01: invalid/mismatched channel fails untrustedSource before network")

        let expectedAPI = ch.apiURL!

        // Non-200 HTTP
        let non200Transport = UpdaterMockTransport { _, _ in
            (Data(), updaterHTTPResponse(Data(), status: 503))
        }
        let non200 = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: non200Transport)
        }
        if case .failed(.network(let code, _)) = non200 {
            expect(code == 503, "U-META-01: non-200 response maps to network failure with status code")
        } else {
            expect(false, "U-META-01: non-200 response fails")
        }
        expect(non200Transport.requests.first?.url == expectedAPI && non200Transport.requests.first?.acceptJSON == true,
               "U-META-01: metadata request uses configured API URL and JSON Accept header")

        // Timeout/throw
        let throwTransport = UpdaterMockTransport { _, _ in
            throw URLError(.notConnectedToInternet)
        }
        let thrown = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: throwTransport)
        }
        expect(updaterFailureCategory(thrown) == .network, "U-META-01: transport error maps to network failure")

        // Invalid JSON / non-object / missing or malformed tag
        let invalidJSON = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (Data("{not-json".utf8), updaterHTTPResponse(Data(), status: 200))
            })
        }
        expect(updaterFailureCategory(invalidJSON) == .invalidMetadata, "U-META-01: invalid JSON maps to invalidMetadata")

        let arrayJSON = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (Data("[]".utf8), updaterHTTPResponse(Data(), status: 200))
            })
        }
        expect(updaterFailureCategory(arrayJSON) == .invalidMetadata, "U-META-01: non-object JSON maps to invalidMetadata")

        let missingTag = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                let obj: [String: Any] = ["html_url": "https://github.com/\(ch.owner)/\(ch.repo)/releases/tag/v1.2.0", "assets": []]
                let data = try! JSONSerialization.data(withJSONObject: obj)
                return (data, updaterHTTPResponse(data, status: 200))
            })
        }
        expect(updaterFailureCategory(missingTag) == .invalidMetadata, "U-META-01: missing tag_name maps to invalidMetadata")

        let nonStringTag = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                let data = updaterReleaseJSON(tagValue: 123)
                return (data, updaterHTTPResponse(data, status: 200))
            })
        }
        expect(updaterFailureCategory(nonStringTag) == .invalidMetadata, "U-META-01: non-string tag_name maps to invalidMetadata")

        let malformedTags = ["v../../1.0", "v1.2", "1.2.3.4", "v1.2.3-beta", "vv1.2.3", ""]
        for (idx, badTag) in malformedTags.enumerated() {
            let status = updaterStatusFor {
                await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                    let data = updaterReleaseJSON(tag: badTag, version: badTag)
                    return (data, updaterHTTPResponse(data, status: 200))
                })
            }
            expect(updaterFailureCategory(status) == .invalidMetadata, "U-META-02: malformed tag variant \(idx) rejected")
        }

        // Oversized metadata (data count and Content-Length)
        let oversizedMeta = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                let data = Data(repeating: 0x61, count: KeyKeyUpdateChecker.maxMetadataBytes + 1)
                return (data, updaterHTTPResponse(data, status: 200))
            })
        }
        expect(updaterFailureCategory(oversizedMeta) == .sizeLimit, "U-META-02: oversized metadata maps to sizeLimit")

        let declaredMeta = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                let data = updaterReleaseJSON()
                return (data, updaterHTTPResponse(data, status: 200, headers: ["Content-Length": "\(KeyKeyUpdateChecker.maxMetadataBytes + 1)"]))
            })
        }
        expect(updaterFailureCategory(declaredMeta) == .sizeLimit, "U-META-02: declared oversized metadata maps to sizeLimit")

        // Equal / older versions -> upToDate
        let equalData = updaterReleaseJSON(tag: "v\(KeyKeyBuildConfig.appVersion)", version: KeyKeyBuildConfig.appVersion)
        let equalStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (equalData, updaterHTTPResponse(equalData, status: 200))
            })
        }
        expect(equalStatus == .upToDate(current: KeyKeyBuildConfig.appVersion), "U-META-02: equal version reports upToDate")
        let olderData = updaterReleaseJSON(tag: "v1.1.2", version: "1.1.2")
        let olderStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (olderData, updaterHTTPResponse(olderData, status: 200))
            })
        }
        expect(olderStatus == .upToDate(current: KeyKeyBuildConfig.appVersion), "U-META-02: older version reports upToDate")

        // Valid newer release (pkg preferred over dmg), absent digest
        let validMetaData = updaterReleaseJSON(includePkg: true, includeDMG: true)
        let validMetaStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (validMetaData, updaterHTTPResponse(validMetaData, status: 200))
            })
        }
        if let candidate = updaterCandidateFrom(validMetaStatus) {
            expect(candidate.version == "1.2.0" && candidate.rawTag == "v1.2.0", "U-META-03: candidate parses tag/version")
            expect(candidate.installer.name == "KeyKeyMac-1.2.0.pkg", "U-META-03: .pkg is preferred over .dmg")
            expect(candidate.checksum.name == "SHA256SUMS.txt", "U-META-03: exact SHA256SUMS.txt companion selected")
            expect(candidate.installer.apiDigest == nil, "U-META-03: absent API digest accepted")
            expect(ch.matchesReleasePage(candidate.releasePageURL, rawTag: candidate.rawTag), "U-META-03: candidate release URL matches channel")
            expect(ch.matchesDownloadURL(candidate.installer.downloadURL, rawTag: candidate.rawTag, assetName: candidate.installer.name), "U-META-03: candidate installer URL matches channel")
            expect(ch.matchesDownloadURL(candidate.checksum.downloadURL, rawTag: candidate.rawTag, assetName: candidate.checksum.name), "U-META-03: candidate checksum URL matches channel")
        } else {
            expect(false, "U-META-03: valid newer release returns candidate")
        }

        // Digest variants
        let digestHex = String(repeating: "AB", count: 32)
        let digestData = updaterReleaseJSON(pkgDigest: "sha256:\(digestHex)")
        let digestStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (digestData, updaterHTTPResponse(digestData, status: 200))
            })
        }
        expect(updaterCandidateFrom(digestStatus)?.installer.apiDigest == "sha256:" + digestHex.lowercased(),
               "U-META-03: valid API digest is normalized to lowercase")

        let nullDigestData = updaterReleaseJSON(pkgDigest: NSNull())
        let nullDigestStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (nullDigestData, updaterHTTPResponse(nullDigestData, status: 200))
            })
        }
        expect(updaterCandidateFrom(nullDigestStatus)?.installer.apiDigest == nil, "U-META-03: null API digest accepted as absent")

        let malformedDigests: [Any] = ["sha256:abc", "md5:" + zeroHex, "SHA256:" + zeroHex, 42, ["x"]]
        for (idx, badDigest) in malformedDigests.enumerated() {
            let data = updaterReleaseJSON(pkgDigest: badDigest)
            let status = updaterStatusFor {
                await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                    (data, updaterHTTPResponse(data, status: 200))
                })
            }
            expect(updaterFailureCategory(status) == .malformedChecksum, "U-META-03: malformed API digest variant \(idx) rejected")
        }

        // Malformed digest on the SHA256SUMS.txt asset itself is rejected too.
        let badSumsDigestData = updaterReleaseJSON(sumsDigest: "sha256:nothex")
        let badSumsDigestStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (badSumsDigestData, updaterHTTPResponse(badSumsDigestData, status: 200))
            })
        }
        expect(updaterFailureCategory(badSumsDigestStatus) == .malformedChecksum,
               "U-META-03: malformed checksum asset API digest rejected")

        // .dmg fallback when no pkg
        let dmgData = updaterReleaseJSON(includePkg: false, includeDMG: true)
        let dmgStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (dmgData, updaterHTTPResponse(dmgData, status: 200))
            })
        }
        expect(updaterCandidateFrom(dmgStatus)?.installer.name == "KeyKeyMac-1.2.0-Universal.dmg",
               "U-META-03: .dmg fallback selected when no .pkg exists")

        // Missing html_url / wrong owner/repo/tag / unsafe URLs -> untrustedSource
        let missingHTMLData = updaterReleaseJSON(includeHTMLURL: false)
        let missingHTMLStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (missingHTMLData, updaterHTTPResponse(missingHTMLData, status: 200))
            })
        }
        expect(updaterFailureCategory(missingHTMLStatus) == .untrustedSource, "U-META-04: missing html_url maps to untrustedSource")

        let badHTMLURLs = [
            "https://github.com/other-owner/\(ch.repo)/releases/tag/v1.2.0",
            "https://github.com/\(ch.owner)/other-repo/releases/tag/v1.2.0",
            "https://github.com/\(ch.owner)/\(ch.repo)/releases/tag/v9.9.9",
            "http://github.com/\(ch.owner)/\(ch.repo)/releases/tag/v1.2.0",
            "https://evil.example/\(ch.owner)/\(ch.repo)/releases/tag/v1.2.0",
            "https://user:pass@github.com/\(ch.owner)/\(ch.repo)/releases/tag/v1.2.0",
            "https://github.com:8443/\(ch.owner)/\(ch.repo)/releases/tag/v1.2.0",
            "https://github.com/\(ch.owner)/\(ch.repo)/releases/tag/v1.2.0?x=1",
            "https://github.com/\(ch.owner)/\(ch.repo)/releases/tag/v1.2.0#frag"
        ]
        for (idx, url) in badHTMLURLs.enumerated() {
            let data = updaterReleaseJSON(htmlURL: url)
            let status = updaterStatusFor {
                await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                    (data, updaterHTTPResponse(data, status: 200))
                })
            }
            expect(updaterFailureCategory(status) == .untrustedSource, "U-META-04: untrusted html_url variant \(idx) rejected")
        }

        // Missing checksum asset
        let missingSums = updaterReleaseJSON(includeSums: false)
        let missingSumsStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (missingSums, updaterHTTPResponse(missingSums, status: 200))
            })
        }
        expect(updaterFailureCategory(missingSumsStatus) == .missingChecksum, "U-META-04: missing SHA256SUMS.txt rejected")

        // Missing installer asset
        let missingInstaller = updaterReleaseJSON(includePkg: false, includeDMG: false)
        let missingInstallerStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (missingInstaller, updaterHTTPResponse(missingInstaller, status: 200))
            })
        }
        expect(updaterFailureCategory(missingInstallerStatus) == .invalidMetadata, "U-META-04: missing installer asset rejected")

        // Non-array assets / malformed asset entries / duplicates
        let nonArrayAssets = updaterReleaseJSON(assetsOverride: "not-an-array")
        let nonArrayStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (nonArrayAssets, updaterHTTPResponse(nonArrayAssets, status: 200))
            })
        }
        expect(updaterFailureCategory(nonArrayStatus) == .invalidMetadata, "U-META-04: non-array assets rejected")

        let duplicateAssets: [[String: Any]] = [
            ["name": "SHA256SUMS.txt", "browser_download_url": "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/SHA256SUMS.txt"],
            ["name": "SHA256SUMS.txt", "browser_download_url": "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/SHA256SUMS.txt"],
            ["name": "KeyKeyMac-1.2.0.pkg", "browser_download_url": "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-1.2.0.pkg"]
        ]
        let duplicateData = updaterReleaseJSON(assetsOverride: duplicateAssets)
        let duplicateStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (duplicateData, updaterHTTPResponse(duplicateData, status: 200))
            })
        }
        expect(updaterFailureCategory(duplicateStatus) == .invalidMetadata, "U-META-04: duplicate checksum asset rejected")

        // Wrong asset download URLs -> untrustedSource
        let badPkgURLs = [
            "https://github.com/other-owner/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-1.2.0.pkg",
            "https://github.com/\(ch.owner)/other-repo/releases/download/v1.2.0/KeyKeyMac-1.2.0.pkg",
            "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v9.9.9/KeyKeyMac-1.2.0.pkg",
            "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-9.9.9.pkg",
            "http://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-1.2.0.pkg",
            "https://evil.example/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-1.2.0.pkg",
            "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-1.2.0.pkg?token=1",
            "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-1%2E2.0.pkg"
        ]
        for (idx, url) in badPkgURLs.enumerated() {
            let data = updaterReleaseJSON(pkgURL: url)
            let status = updaterStatusFor {
                await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                    (data, updaterHTTPResponse(data, status: 200))
                })
            }
            expect(updaterFailureCategory(status) == .untrustedSource, "U-META-04: untrusted asset URL variant \(idx) rejected")
        }

        let badSumsURL = "https://github.com/other-owner/\(ch.repo)/releases/download/v1.2.0/SHA256SUMS.txt"
        let badSumsData = updaterReleaseJSON(sumsURL: badSumsURL)
        let badSumsStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (badSumsData, updaterHTTPResponse(badSumsData, status: 200))
            })
        }
        expect(updaterFailureCategory(badSumsStatus) == .untrustedSource, "U-META-04: untrusted checksum asset URL rejected")

        // Unrelated assets ignored, wrong-version installer ignored
        let extraAssets: [[String: Any]] = [
            ["name": "SHA256SUMS.txt", "browser_download_url": "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/SHA256SUMS.txt"],
            ["name": "KeyKeyMac-1.2.0.pkg", "browser_download_url": "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-1.2.0.pkg"],
            ["name": "notes.txt", "browser_download_url": "http://evil.example/notes.txt"]
        ]
        let extraData = updaterReleaseJSON(assetsOverride: extraAssets)
        let extraStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (extraData, updaterHTTPResponse(extraData, status: 200))
            })
        }
        expect(updaterCandidateFrom(extraStatus) != nil, "U-META-04: unrelated assets are ignored")
        let wrongVersionAssets: [[String: Any]] = [
            ["name": "SHA256SUMS.txt", "browser_download_url": "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/SHA256SUMS.txt"],
            ["name": "KeyKeyMac-9.9.9.pkg", "browser_download_url": "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-9.9.9.pkg"]
        ]
        let wrongVersionData = updaterReleaseJSON(assetsOverride: wrongVersionAssets)
        let wrongVersionStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.checkLatestRelease(transport: UpdaterMockTransport { _, _ in
                (wrongVersionData, updaterHTTPResponse(wrongVersionData, status: 200))
            })
        }
        expect(updaterFailureCategory(wrongVersionStatus) == .invalidMetadata, "U-META-04: wrong-version installer asset rejected")

        // Redirect policy pure checks (each hop validated against the initial request URL)
        let allowedURL = URL(string: "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-1.2.0.pkg")!
        let otherRepoURL = URL(string: "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.1/KeyKeyMac-1.2.1.pkg")!
        let otherOwnerURL = URL(string: "https://github.com/other-org/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-1.2.0.pkg")!
        let cdnURL = URL(string: "https://objects.githubusercontent.com/asset?sig=1")!
        let apiURL = ch.apiURL!
        expect(KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: allowedURL, from: allowedURL), "U-META-05: redirect hop 1 allowed")
        expect(KeyKeyRedirectPolicy.allowsRedirect(nextHops: 5, to: allowedURL, from: allowedURL), "U-META-05: redirect hop 5 allowed (per-transfer cap)")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 6, to: allowedURL, from: allowedURL), "U-META-05: redirect hop 6 rejected")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 0, to: allowedURL, from: allowedURL), "U-META-05: redirect hop 0 rejected")
        expect(KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: cdnURL, from: allowedURL), "U-META-05: allowlisted GitHub CDN host allowed")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: URL(string: "https://foo.githubusercontent.com/asset")!, from: allowedURL), "U-META-05: arbitrary githubusercontent subdomain rejected (exact allowlist)")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: URL(string: "https://githubusercontent.com/asset")!, from: allowedURL), "U-META-05: bare githubusercontent domain rejected")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: otherRepoURL, from: allowedURL), "U-META-05: github.com redirect to different tag/asset rejected")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: otherOwnerURL, from: allowedURL), "U-META-05: github.com redirect to different owner/repo rejected")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: URL(string: "http://github.com/\(ch.owner)/\(ch.repo)")!, from: allowedURL), "U-META-05: plain HTTP redirect rejected")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: URL(string: "https://evil.example/x")!, from: allowedURL), "U-META-05: off-host redirect rejected")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: URL(string: "https://user:pass@github.com/x")!, from: allowedURL), "U-META-05: userinfo redirect rejected")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: URL(string: "https://github.com:8443/x")!, from: allowedURL), "U-META-05: non-443 port redirect rejected")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: URL(string: "file:///tmp/x")!, from: allowedURL), "U-META-05: file scheme redirect rejected")
        expect(KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: apiURL, from: apiURL), "U-META-05: API request kept on same URL")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: otherOwnerURL, from: apiURL), "U-META-05: API redirect to a different URL rejected")
        expect(!KeyKeyRedirectPolicy.allowsRedirect(nextHops: 1, to: cdnURL, from: apiURL), "U-META-05: API redirect to CDN host rejected")
        expect(KeyKeyRedirectPolicy.isAllowedURL(URL(string: "https://github.com:443/x")!), "U-META-05: explicit port 443 allowed")
    }

    // MARK: U-DL — Fail-closed download/verify/staging/cleanup

    do {
        let pkgData = Data("KeyKeyMac verified installer payload".utf8)
        let pkgHex = updaterSHA256Hex(pkgData)
        let manifest = Data(updaterManifestLine(pkgHex, installerAssetName).utf8)
        let candidate = updaterCandidate()
        let fm = FileManager.default

        KeyKeyUpdateChecker.cleanupStaleStagingDirectories()
        let successTransport = updaterDownloadTransport(manifestData: manifest, installerData: pkgData)
        let successStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: candidate, transport: successTransport)
        }
        if case .verifiedReady(let installerURL, let assetName, let sha256) = successStatus {
            expect(assetName == installerAssetName, "U-DL-01: verified assetName matches selected installer")
            expect(sha256 == pkgHex, "U-DL-01: verified sha256 matches manifest/installer digest")
            expect(fm.fileExists(atPath: installerURL.path), "U-DL-01: staged installer exists")
            let contents = (try? Data(contentsOf: installerURL)) ?? Data()
            expect(contents == pkgData, "U-DL-01: staged installer bytes equal downloaded payload")
            let attrs = try? fm.attributesOfItem(atPath: installerURL.path)
            let perms = (attrs?[.posixPermissions] as? NSNumber)?.intValue ?? 0
            expect(perms == 0o600, "U-DL-01: staged installer POSIX mode is 0600")
            let stageDir = installerURL.deletingLastPathComponent()
            expect(stageDir.lastPathComponent.hasPrefix("KeyKeyMac-Update-"), "U-DL-01: staging directory uses KeyKeyMac-Update prefix")
            expect(successTransport.requests.count == 2
                   && successTransport.requests[0].url == candidate.checksum.downloadURL
                   && successTransport.requests[1].url == candidate.installer.downloadURL
                   && successTransport.requests[0].acceptJSON == false,
                   "U-DL-01: manifest is downloaded before installer without JSON Accept header")
            KeyKeyUpdateChecker.cleanupStagingDirectory(containing: installerURL)
            expect(!fm.fileExists(atPath: installerURL.path) && !fm.fileExists(atPath: stageDir.path),
                   "U-DL-01: cleanup helper removes staged file and staging directory")
            KeyKeyUpdateChecker.cleanupStagingDirectory(containing: installerURL)
            expect(true, "U-DL-01: cleanup helper is safe for already-removed staging path")

            // Cleanup must never delete unrelated temp files or another run's staging base.
            let activeBase = KeyKeyUpdateChecker.stagingBaseDirectory().standardizedFileURL
            let marker = activeBase.appendingPathComponent("KeyKeyUpdateTestMarker-\(UUID().uuidString).txt")
            try? Data("keep".utf8).write(to: marker)
            KeyKeyUpdateChecker.cleanupStaleStagingDirectories()
            expect(fm.fileExists(atPath: marker.path), "U-DL-01: stale cleanup leaves unrelated temp files untouched")
            try? fm.removeItem(at: marker)
        } else {
            expect(false, "U-DL-01: valid manifest and installer return verifiedReady (got \(successStatus))")
        }

        // Manifest failures happen before installer download
        let validOtherManifest = Data(updaterManifestLine(validHex, "Other-1.2.0.dmg").utf8)
        let missingEntryTransport = updaterDownloadTransport(manifestData: validOtherManifest, installerData: pkgData)
        let missingEntryStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: candidate, transport: missingEntryTransport)
        }
        expect(updaterFailureCategory(missingEntryStatus) == .missingChecksum
               && missingEntryTransport.requests.count == 1
               && updaterStagingDirs().isEmpty,
               "U-DL-02: missing manifest entry fails before installer fetch with no staging")

        let badManifest = Data("\(String(repeating: "a", count: 63))  \(installerAssetName)\n".utf8)
        let malformedTransport = updaterDownloadTransport(manifestData: badManifest, installerData: pkgData)
        let malformedStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: candidate, transport: malformedTransport)
        }
        expect(updaterFailureCategory(malformedStatus) == .malformedChecksum
               && malformedTransport.requests.count == 1
               && updaterStagingDirs().isEmpty,
               "U-DL-02: malformed manifest fails before installer fetch with no staging")

        let manifest500Transport = updaterDownloadTransport(manifestData: manifest, installerData: pkgData, manifestStatus: 500)
        let manifest500Status = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: candidate, transport: manifest500Transport)
        }
        if case .failed(.network(let code, _)) = manifest500Status {
            expect(code == 500 && manifest500Transport.requests.count == 1, "U-DL-02: manifest HTTP 500 maps to network failure")
        } else {
            expect(false, "U-DL-02: manifest HTTP 500 fails")
        }

        let manifestBigHeaderTransport = updaterDownloadTransport(
            manifestData: manifest,
            installerData: pkgData,
            manifestHeaders: ["Content-Length": "\(KeyKeyChecksumManifest.maxBytes + 1)"]
        )
        let manifestBigHeaderStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: candidate, transport: manifestBigHeaderTransport)
        }
        expect(updaterFailureCategory(manifestBigHeaderStatus) == .sizeLimit
               && manifestBigHeaderTransport.requests.count == 1,
               "U-DL-02: declared oversized manifest maps to sizeLimit before installer fetch")

        // API digest mismatch between GitHub digest and manifest digest
        let apiMismatchCandidate = updaterCandidate(apiDigest: "sha256:" + zeroHex)
        let apiMismatchTransport = updaterDownloadTransport(manifestData: manifest, installerData: pkgData)
        let apiMismatchStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: apiMismatchCandidate, transport: apiMismatchTransport)
        }
        if case .failed(.checksumMismatch(let expected, let actual)) = apiMismatchStatus {
            expect(expected == zeroHex && actual == pkgHex, "U-DL-02: API digest mismatch reports expected/actual")
        } else {
            expect(false, "U-DL-02: API digest mismatch fails")
        }
        expect(apiMismatchTransport.requests.count == 1 && updaterStagingDirs().isEmpty,
               "U-DL-02: API digest mismatch fails before installer fetch with no staging")

        // Valid GitHub API installer digest must equal the manifest digest (sha256: prefix stripped).
        let sumsHex = updaterSHA256Hex(manifest)
        let apiMatchCandidate = updaterCandidate(apiDigest: "sha256:" + pkgHex.uppercased())
        expect(apiMatchCandidate.checksum.apiDigest == nil, "U-DL-02: candidate checksum digest absent by default")
        let apiMatchTransport = updaterDownloadTransport(manifestData: manifest, installerData: pkgData)
        let apiMatchStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: apiMatchCandidate, transport: apiMatchTransport)
        }
        if case .verifiedReady(_, let assetName, let sha256) = apiMatchStatus {
            expect(assetName == installerAssetName && sha256 == pkgHex,
                   "U-DL-01: valid GitHub API installer digest matching manifest verifies")
        } else {
            expect(false, "U-DL-01: valid GitHub API installer digest matching manifest verifies (got \(apiMatchStatus))")
        }

        // Checksum asset API digest: valid matching digest succeeds; mismatch fails before installer fetch.
        let sumsDigestHex = sumsHex
        let checksumDigestCandidate = KeyKeyReleaseCandidate(
            rawTag: candidate.rawTag,
            version: candidate.version,
            releasePageURL: candidate.releasePageURL,
            installer: candidate.installer,
            checksum: KeyKeyReleaseAsset(
                name: candidate.checksum.name,
                downloadURL: candidate.checksum.downloadURL,
                apiDigest: "sha256:" + sumsDigestHex
            )
        )
        let checksumDigestTransport = updaterDownloadTransport(manifestData: manifest, installerData: pkgData)
        let checksumDigestStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: checksumDigestCandidate, transport: checksumDigestTransport)
        }
        if case .verifiedReady = checksumDigestStatus {
            expect(checksumDigestTransport.requests.count == 2, "U-DL-01: matching checksum asset API digest verifies manifest")
        } else {
            expect(false, "U-DL-01: matching checksum asset API digest verifies manifest (got \(checksumDigestStatus))")
        }
        let badChecksumDigestCandidate = KeyKeyReleaseCandidate(
            rawTag: candidate.rawTag,
            version: candidate.version,
            releasePageURL: candidate.releasePageURL,
            installer: candidate.installer,
            checksum: KeyKeyReleaseAsset(
                name: candidate.checksum.name,
                downloadURL: candidate.checksum.downloadURL,
                apiDigest: "sha256:" + zeroHex
            )
        )
        let badChecksumDigestTransport = updaterDownloadTransport(manifestData: manifest, installerData: pkgData)
        let badChecksumDigestStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: badChecksumDigestCandidate, transport: badChecksumDigestTransport)
        }
        expect(updaterFailureCategory(badChecksumDigestStatus) == .checksumMismatch
               && badChecksumDigestTransport.requests.count == 1
               && updaterStagingDirs().isEmpty,
               "U-DL-02: checksum asset API digest mismatch fails before installer fetch with no staging")

        // Installer hash mismatch
        let mismatchedManifest = Data(updaterManifestLine(zeroHex, installerAssetName).utf8)
        let hashMismatchTransport = updaterDownloadTransport(manifestData: mismatchedManifest, installerData: pkgData)
        let hashMismatchStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: candidate, transport: hashMismatchTransport)
        }
        if case .failed(.checksumMismatch(let expected, let actual)) = hashMismatchStatus {
            expect(expected == zeroHex && actual == pkgHex, "U-DL-02: installer hash mismatch reports expected/actual and leaks no staging")
        } else {
            expect(false, "U-DL-02: installer hash mismatch fails")
        }
        expect(hashMismatchTransport.requests.count == 2 && updaterStagingDirs().isEmpty,
               "U-DL-02: installer hash mismatch leaves no staging directory")

        // Empty installer
        let emptyHex = updaterSHA256Hex(Data())
        let emptyManifest = Data(updaterManifestLine(emptyHex, installerAssetName).utf8)
        let emptyTransport = updaterDownloadTransport(manifestData: emptyManifest, installerData: Data())
        let emptyStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: candidate, transport: emptyTransport)
        }
        expect(updaterFailureCategory(emptyStatus) == .sizeLimit && updaterStagingDirs().isEmpty,
               "U-DL-02: empty installer payload maps to sizeLimit with no staging")

        // Oversized installer (declared Content-Length checked before body cap)
        let oversizedTransport = updaterDownloadTransport(
            manifestData: manifest,
            installerData: pkgData,
            installerHeaders: ["Content-Length": "\(KeyKeyUpdateChecker.maxInstallerBytes + 1)"]
        )
        let oversizedStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: candidate, transport: oversizedTransport)
        }
        expect(updaterFailureCategory(oversizedStatus) == .sizeLimit && updaterStagingDirs().isEmpty,
               "U-DL-02: oversized installer maps to sizeLimit with no staging")

        let installer500Transport = updaterDownloadTransport(manifestData: manifest, installerData: pkgData, installerStatus: 500)
        let installer500Status = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: candidate, transport: installer500Transport)
        }
        if case .failed(.network(let code, _)) = installer500Status {
            expect(code == 500 && updaterStagingDirs().isEmpty, "U-DL-02: installer HTTP 500 maps to network failure with no staging")
        } else {
            expect(false, "U-DL-02: installer HTTP 500 fails")
        }

        // Cancellation during manifest and installer fetch
        let cancelManifestTransport = updaterDownloadTransport(
            manifestData: manifest,
            installerData: pkgData,
            throwOnManifest: CancellationError()
        )
        let cancelManifestStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: candidate, transport: cancelManifestTransport)
        }
        expect(cancelManifestStatus == .idle && updaterStagingDirs().isEmpty && cancelManifestTransport.requests.count == 1,
               "U-DL-03: cancellation during manifest fetch returns idle with no staging")

        let cancelInstallerTransport = updaterDownloadTransport(
            manifestData: manifest,
            installerData: pkgData,
            throwOnInstaller: CancellationError()
        )
        let cancelInstallerStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: candidate, transport: cancelInstallerTransport)
        }
        expect(cancelInstallerStatus == .idle && updaterStagingDirs().isEmpty && cancelInstallerTransport.requests.count == 2,
               "U-DL-03: cancellation during installer fetch returns idle with no staging")

        // Malformed candidate API digest fails before network
        let malformedDigestCandidate = updaterCandidate(apiDigest: "sha256:xyz")
        let noNetwork = UpdaterMockTransport { _, _ in
            throw URLError(.badServerResponse)
        }
        let malformedDigestStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: malformedDigestCandidate, transport: noNetwork)
        }
        expect(updaterFailureCategory(malformedDigestStatus) == .malformedChecksum && noNetwork.requests.isEmpty,
               "U-DL-03: malformed candidate API digest rejected before network")

        // Untrusted candidate URLs (owner/repo/tag/asset mismatch)
        let ch = updaterChannel()
        let baseCandidate = updaterCandidate()
        let badCandidateURLs: [URL] = [
            URL(string: "https://github.com/other-owner/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-1.2.0.pkg")!,
            URL(string: "https://github.com/\(ch.owner)/other-repo/releases/download/v1.2.0/KeyKeyMac-1.2.0.pkg")!,
            URL(string: "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v9.9.9/KeyKeyMac-1.2.0.pkg")!,
            URL(string: "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-9.9.9.pkg")!,
            URL(string: "http://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/KeyKeyMac-1.2.0.pkg")!
        ]
        for (idx, badURL) in badCandidateURLs.enumerated() {
            let badCandidate = KeyKeyReleaseCandidate(
                rawTag: baseCandidate.rawTag,
                version: baseCandidate.version,
                releasePageURL: baseCandidate.releasePageURL,
                installer: KeyKeyReleaseAsset(name: baseCandidate.installer.name, downloadURL: badURL, apiDigest: nil),
                checksum: baseCandidate.checksum
            )
            let transport = UpdaterMockTransport { _, _ in
                throw URLError(.badServerResponse)
            }
            let status = updaterStatusFor {
                await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: badCandidate, transport: transport)
            }
            expect(updaterFailureCategory(status) == .untrustedSource && transport.requests.isEmpty && updaterStagingDirs().isEmpty,
                   "U-CHAN-03: candidate URL mismatch variant \(idx) rejected before network")
        }

        // Bad page/checksum URLs also rejected before network
        let badPageCandidate = KeyKeyReleaseCandidate(
            rawTag: baseCandidate.rawTag,
            version: baseCandidate.version,
            releasePageURL: URL(string: "https://github.com/other-owner/\(ch.repo)/releases/tag/v1.2.0")!,
            installer: baseCandidate.installer,
            checksum: baseCandidate.checksum
        )
        let badPageTransport = UpdaterMockTransport { _, _ in throw URLError(.badServerResponse) }
        let badPageStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: badPageCandidate, transport: badPageTransport)
        }
        expect(updaterFailureCategory(badPageStatus) == .untrustedSource && badPageTransport.requests.isEmpty,
               "U-CHAN-03: candidate release page mismatch rejected before network")

        let badChecksumCandidate = KeyKeyReleaseCandidate(
            rawTag: baseCandidate.rawTag,
            version: baseCandidate.version,
            releasePageURL: baseCandidate.releasePageURL,
            installer: baseCandidate.installer,
            checksum: KeyKeyReleaseAsset(
                name: "SHA256SUMS.txt",
                downloadURL: URL(string: "https://github.com/other-owner/\(ch.repo)/releases/download/v1.2.0/SHA256SUMS.txt")!,
                apiDigest: nil
            )
        )
        let badChecksumTransport = UpdaterMockTransport { _, _ in throw URLError(.badServerResponse) }
        let badChecksumStatus = updaterStatusFor {
            await KeyKeyUpdateChecker.downloadAndVerifyInstaller(candidate: badChecksumCandidate, transport: badChecksumTransport)
        }
        expect(updaterFailureCategory(badChecksumStatus) == .untrustedSource && badChecksumTransport.requests.isEmpty,
               "U-CHAN-03: candidate checksum URL mismatch rejected before network")
    }

    // MARK: T-ISO-02 — Per-run updater staging base scoping and scoped cleanup

    do {
        KeyKeyTestIsolation.setEnvironmentOverridesIfNeeded()
        let fm = FileManager.default
        let activeBaseURL = KeyKeyUpdateChecker.stagingBaseDirectory()
        let activeBasePath = activeBaseURL.standardizedFileURL.path

        // A foreign base simulating another concurrent run or real host temp artifacts.
        let foreignBase = KeyKeyTestIsolation.makeDirectory(prefix: "ForeignStagingBase")
        defer { KeyKeyTestIsolation.remove(foreignBase) }
        let foreignUpdateDir = (foreignBase as NSString).appendingPathComponent("KeyKeyMac-Update-foreign-run")
        try? fm.createDirectory(atPath: foreignUpdateDir, withIntermediateDirectories: true)
        let foreignMarker = (foreignUpdateDir as NSString).appendingPathComponent("owner-marker.txt")
        try? Data("foreign-run".utf8).write(to: URL(fileURLWithPath: foreignMarker))

        // A sibling base next to the active base must also remain untouched.
        let siblingBase = KeyKeyTestIsolation.makeDirectory(prefix: "SiblingStagingBase")
        defer { KeyKeyTestIsolation.remove(siblingBase) }
        let siblingUpdateDir = (siblingBase as NSString).appendingPathComponent("KeyKeyMac-Update-sibling")
        try? fm.createDirectory(atPath: siblingUpdateDir, withIntermediateDirectories: true)

        // Active-base stale staging dir, unrelated non-prefix marker, and an escaping symlink.
        let staleDir = (activeBasePath as NSString).appendingPathComponent("KeyKeyMac-Update-stale-\(UUID().uuidString)")
        try? fm.createDirectory(atPath: staleDir, withIntermediateDirectories: true)
        let unrelatedMarker = (activeBasePath as NSString).appendingPathComponent("KeyKeyUpdateTestMarker-\(UUID().uuidString).txt")
        try? Data("keep".utf8).write(to: URL(fileURLWithPath: unrelatedMarker))
        defer { try? fm.removeItem(atPath: unrelatedMarker) }
        let escapeLink = (activeBasePath as NSString).appendingPathComponent("KeyKeyMac-Update-link-\(UUID().uuidString)")
        try? fm.createSymbolicLink(atPath: escapeLink, withDestinationPath: foreignUpdateDir)
        defer { try? fm.removeItem(atPath: escapeLink) }

        let listedBefore = updaterStagingDirs()
        expect(listedBefore.contains { $0.standardizedFileURL.path == staleDir },
               "T-ISO-02: staging enumeration uses per-run base and includes active stale staging dir")
        expect(!listedBefore.contains {
            $0.standardizedFileURL.path == foreignUpdateDir || $0.standardizedFileURL.path == escapeLink
        },
               "T-ISO-02: staging enumeration never scans sibling/foreign base or symlink entries")

        KeyKeyUpdateChecker.cleanupStaleStagingDirectories()
        expect(!fm.fileExists(atPath: staleDir),
               "T-ISO-02: scoped stale cleanup removes active-base staging dir")
        expect(fm.fileExists(atPath: unrelatedMarker),
               "T-ISO-02: scoped stale cleanup leaves unrelated non-prefix file inside base intact")
        expect(fm.fileExists(atPath: foreignMarker) && fm.fileExists(atPath: siblingUpdateDir),
               "T-ISO-02: scoped stale cleanup leaves foreign and sibling KeyKeyMac-Update-* dirs intact")
        expect(fm.fileExists(atPath: foreignMarker),
               "T-ISO-02: symlink entry inside base is never followed to delete outside target")

        // Explicit baseDir overload cleans only the requested base.
        let siblingStale = (siblingBase as NSString).appendingPathComponent("KeyKeyMac-Update-sibling-stale")
        try? fm.createDirectory(atPath: siblingStale, withIntermediateDirectories: true)
        let siblingMarker = (siblingBase as NSString).appendingPathComponent("KeyKeyUpdateSiblingMarker-\(UUID().uuidString).txt")
        try? Data("keep-sibling".utf8).write(to: URL(fileURLWithPath: siblingMarker))
        let otherBaseStale = (activeBasePath as NSString).appendingPathComponent("KeyKeyMac-Update-other-\(UUID().uuidString)")
        try? fm.createDirectory(atPath: otherBaseStale, withIntermediateDirectories: true)
        defer { try? fm.removeItem(atPath: otherBaseStale) }
        KeyKeyUpdateChecker.cleanupStaleStagingDirectories(baseDir: URL(fileURLWithPath: siblingBase, isDirectory: true))
        expect(!fm.fileExists(atPath: siblingStale)
               && !fm.fileExists(atPath: siblingUpdateDir)
               && fm.fileExists(atPath: siblingMarker)
               && fm.fileExists(atPath: otherBaseStale)
               && fm.fileExists(atPath: foreignMarker),
               "T-ISO-02: baseDir overload cleans only the requested base and preserves non-staging markers and other bases")

        // cleanupStagingDirectory(containing:) refuses targets outside the resolved base.
        let foreignInstaller = (foreignUpdateDir as NSString).appendingPathComponent("KeyKeyMac-1.2.0.pkg")
        try? Data("foreign".utf8).write(to: URL(fileURLWithPath: foreignInstaller))
        KeyKeyUpdateChecker.cleanupStagingDirectory(
            containing: URL(fileURLWithPath: foreignInstaller),
            baseDir: activeBaseURL
        )
        expect(fm.fileExists(atPath: foreignUpdateDir) && fm.fileExists(atPath: foreignMarker),
               "T-ISO-02: scoped cleanupStagingDirectory refuses target outside resolved base")

        // Invalid/relative/empty env overrides fall back to the production default temp dir.
        let envKey = "KEYKEY_UPDATE_STAGING_ROOT"
        let savedRaw = ProcessInfo.processInfo.environment[envKey]
        defer {
            if let saved = savedRaw {
                setenv(envKey, saved, 1)
            } else {
                unsetenv(envKey)
            }
        }
        let defaultTempPath = FileManager.default.temporaryDirectory.standardizedFileURL.path
        setenv(envKey, "relative/staging", 1)
        expect(KeyKeyUpdateChecker.stagingBaseDirectory().standardizedFileURL.path == defaultTempPath,
               "T-ISO-02: relative KEYKEY_UPDATE_STAGING_ROOT override is ignored (default temp base)")
        setenv(envKey, "", 1)
        expect(KeyKeyUpdateChecker.stagingBaseDirectory().standardizedFileURL.path == defaultTempPath,
               "T-ISO-02: empty KEYKEY_UPDATE_STAGING_ROOT override is ignored (default temp base)")
        setenv(envKey, foreignBase, 1)
        expect(KeyKeyUpdateChecker.stagingBaseDirectory().standardizedFileURL.path
                 == URL(fileURLWithPath: foreignBase).standardizedFileURL.path,
               "T-ISO-02: absolute KEYKEY_UPDATE_STAGING_ROOT override is honored")
        if let saved = savedRaw {
            setenv(envKey, saved, 1)
        } else {
            unsetenv(envKey)
        }
        expect(KeyKeyUpdateChecker.stagingBaseDirectory().standardizedFileURL.path == activeBasePath,
               "T-ISO-02: restored per-run staging base remains active for subsequent updater tests")
    }

    // MARK: U-UI — Trilingual strings and explicit Open Installer coordinator

    do {
        struct FailureExpectation {
            let failure: KeyKeyUpdateFailure
            let detailToken: String
            let enTokens: [String]
            let hkTokens: [String]
            let cnTokens: [String]
        }

        let expectations: [FailureExpectation] = [
            FailureExpectation(
                failure: .network(statusCode: 404, detail: "HTTP 404"),
                detailToken: "HTTP 404",
                enTokens: ["retry", "release page"],
                hkTokens: ["重試", "發佈頁面"],
                cnTokens: ["重试", "发布页面"]
            ),
            FailureExpectation(
                failure: .network(statusCode: nil, detail: "offline"),
                detailToken: "offline",
                enTokens: ["retry"],
                hkTokens: ["重試"],
                cnTokens: ["重试"]
            ),
            FailureExpectation(
                failure: .invalidMetadata("bad metadata"),
                detailToken: "bad metadata",
                enTokens: ["retry"],
                hkTokens: ["重試"],
                cnTokens: ["重试"]
            ),
            FailureExpectation(
                failure: .untrustedSource("owner mismatch"),
                detailToken: "owner mismatch",
                enTokens: ["do not install", "build from source"],
                hkTokens: ["不要安裝", "從原始碼"],
                cnTokens: ["不要安装", "从源代码"]
            ),
            FailureExpectation(
                failure: .missingChecksumEntry("missing entry"),
                detailToken: "missing entry",
                enTokens: ["do not install", "retry", "build from source"],
                hkTokens: ["不要安裝", "重試", "從原始碼"],
                cnTokens: ["不要安装", "重试", "从源代码"]
            ),
            FailureExpectation(
                failure: .malformedChecksum("bad hex"),
                detailToken: "bad hex",
                enTokens: ["do not install", "retry", "build from source"],
                hkTokens: ["不要安裝", "重試", "從原始碼"],
                cnTokens: ["不要安装", "重试", "从源代码"]
            ),
            FailureExpectation(
                failure: .checksumMismatch(expected: validHex, actual: zeroHex),
                detailToken: validHex,
                enTokens: ["do not install", "retry", "release page"],
                hkTokens: ["不要安裝", "重試", "發佈頁面"],
                cnTokens: ["不要安装", "重试", "发布页面"]
            ),
            FailureExpectation(
                failure: .sizeLimitExceeded("too large"),
                detailToken: "too large",
                enTokens: ["retry", "build from source"],
                hkTokens: ["重試", "從原始碼"],
                cnTokens: ["重试", "从源代码"]
            ),
            FailureExpectation(
                failure: .diskWrite("no space"),
                detailToken: "no space",
                enTokens: ["retry", "disk"],
                hkTokens: ["重試", "磁碟"],
                cnTokens: ["重试", "磁盘"]
            ),
            FailureExpectation(
                failure: .launchFailed("open failed"),
                detailToken: "open failed",
                enTokens: ["retry", "permission"],
                hkTokens: ["重試", "權限"],
                cnTokens: ["重试", "权限"]
            )
        ]

        for (idx, exp) in expectations.enumerated() {
            let hk = KeyKeyUpdateStrings.failureText(exp.failure, lang: "zh-HK")
            let cn = KeyKeyUpdateStrings.failureText(exp.failure, lang: "zh-CN")
            let en = KeyKeyUpdateStrings.failureText(exp.failure, lang: "en")
            expect(!hk.title.isEmpty && !hk.guidance.isEmpty && hk.detail.contains(exp.detailToken),
                   "U-UI-01: zh-HK failure \(idx) title/guidance/detail populated")
            expect(!cn.title.isEmpty && !cn.guidance.isEmpty && cn.detail.contains(exp.detailToken),
                   "U-UI-01: zh-CN failure \(idx) title/guidance/detail populated")
            expect(!en.title.isEmpty && !en.guidance.isEmpty && en.detail.contains(exp.detailToken),
                   "U-UI-01: en failure \(idx) title/guidance/detail populated")
            expect(exp.hkTokens.allSatisfy { hk.guidance.contains($0) },
                   "U-UI-01: zh-HK failure \(idx) guidance actionable")
            expect(exp.cnTokens.allSatisfy { cn.guidance.contains($0) },
                   "U-UI-01: zh-CN failure \(idx) guidance actionable")
            let lowerEN = en.guidance.lowercased()
            expect(exp.enTokens.allSatisfy { lowerEN.contains($0.lowercased()) },
                   "U-UI-01: en failure \(idx) guidance actionable")
        }
        let mismatchDetail = KeyKeyUpdateStrings.failureText(
            .checksumMismatch(expected: validHex, actual: zeroHex),
            lang: "en"
        ).detail
        expect(mismatchDetail.contains(validHex) && mismatchDetail.contains(zeroHex),
               "U-UI-01: mismatch technical detail includes full expected/actual digests")

        let verifiedHK = KeyKeyUpdateStrings.verifiedText(assetName: installerAssetName, sha256: validHex, lang: "zh-HK")
        let verifiedCN = KeyKeyUpdateStrings.verifiedText(assetName: installerAssetName, sha256: validHex, lang: "zh-CN")
        let verifiedEN = KeyKeyUpdateStrings.verifiedText(assetName: installerAssetName, sha256: validHex, lang: "en")
        for (lang, text) in [("zh-HK", verifiedHK), ("zh-CN", verifiedCN), ("en", verifiedEN)] {
            expect(!text.title.isEmpty && text.guidance.contains(installerAssetName) && text.guidance.contains(validHex) && text.detail.contains(validHex),
                   "U-UI-02: \(lang) verified text includes full sha256 and asset name")
        }
        let availableEN = KeyKeyUpdateStrings.updateAvailableText(version: "1.2.0", lang: "en")
        expect(availableEN.guidance.contains("1.2.0") && availableEN.detail.contains("1.2.0"),
               "U-UI-02: updateAvailableText includes version")

        // Coordinator: check does not open anything
        let pkgData = Data("coordinator installer bytes".utf8)
        let pkgHex = updaterSHA256Hex(pkgData)
        let manifestData = Data(updaterManifestLine(pkgHex, installerAssetName).utf8)
        let metaData = updaterReleaseJSON()
        var openCalls: [URL] = []
        let coordinatorTransport = UpdaterMockTransport { url, _ in
            if url == updaterChannel().apiURL {
                return (metaData, updaterHTTPResponse(metaData, status: 200))
            }
            if url.lastPathComponent == "SHA256SUMS.txt" {
                return (manifestData, updaterHTTPResponse(manifestData, status: 200))
            }
            return (pkgData, updaterHTTPResponse(pkgData, status: 200))
        }
        let coordinator = KeyKeyUpdateCoordinator(
            transport: coordinatorTransport,
            opener: { url in
                openCalls.append(url)
                return true
            }
        )
        var statuses: [KeyKeyUpdateStatus] = []
        coordinator.startCheck { statuses.append($0) }
        expect(statuses.first == .checking, "U-UI-02: coordinator emits checking state")
        let gotCandidate = updaterWaitUntil {
            if case .updateAvailable = statuses.last { return true }
            return false
        }
        expect(gotCandidate && openCalls.isEmpty, "U-UI-02: metadata check completes without opening any installer")
        var downloadedCandidate: KeyKeyReleaseCandidate?
        if case .updateAvailable(let candidate) = statuses.last {
            downloadedCandidate = candidate
        }
        expect(downloadedCandidate != nil, "U-UI-02: coordinator exposes candidate for download")
        guard let candidateToDownload = downloadedCandidate else {
            expect(false, "U-UI-02: missing candidate blocks remaining coordinator tests")
            return
        }
        coordinator.startDownload(candidate: candidateToDownload) { statuses.append($0) }
        expect(statuses.last == .downloading(progress: 0.3), "U-UI-02: coordinator emits downloading state")
        let gotVerified = updaterWaitUntil {
            if case .verifiedReady = statuses.last { return true }
            return false
        }
        expect(gotVerified && openCalls.isEmpty, "U-UI-02: verified download does not auto-open installer")
        var stagedURL: URL?
        if case .verifiedReady(let url, let assetName, let sha256) = statuses.last {
            stagedURL = url
            expect(assetName == installerAssetName && sha256 == pkgHex && FileManager.default.fileExists(atPath: url.path),
                   "U-UI-02: verified status reports asset/digest and staged file")
        }
        guard let firstStaged = stagedURL else {
            expect(false, "U-UI-02: missing staged URL blocks remaining coordinator tests")
            return
        }
        let openResult = coordinator.openVerifiedInstaller()
        expect(openResult == nil && openCalls.count == 1 && openCalls.first == firstStaged,
               "U-UI-02: explicit Open Installer calls opener exactly once and keeps verified state")
        let cancelStatus = coordinator.cancel()
        expect(cancelStatus == .idle && !FileManager.default.fileExists(atPath: firstStaged.path)
               && !FileManager.default.fileExists(atPath: firstStaged.deletingLastPathComponent().path),
               "U-UI-02: cancel returns idle and removes staged artifacts")

        // Coordinator: failed open surfaces launchFailed, cleans staging, and clears state
        var failingOpenCount = 0
        let failingCoordinator = KeyKeyUpdateCoordinator(
            transport: updaterDownloadTransport(manifestData: manifestData, installerData: pkgData),
            opener: { _ in
                failingOpenCount += 1
                return false
            }
        )
        var failingStatuses: [KeyKeyUpdateStatus] = []
        failingCoordinator.startDownload(candidate: candidateToDownload) { failingStatuses.append($0) }
        let failingVerified = updaterWaitUntil {
            if case .verifiedReady = failingStatuses.last { return true }
            return false
        }
        var failingStagedURL: URL?
        if case .verifiedReady(let url, _, _) = failingStatuses.last {
            failingStagedURL = url
        }
        expect(failingVerified && failingStagedURL != nil && failingOpenCount == 0,
               "U-UI-03: failed-open setup verifies without auto-opening")
        let failedOpenStatus = failingCoordinator.openVerifiedInstaller()
        if case .failed(.launchFailed) = failedOpenStatus {
            expect(failingOpenCount == 1, "U-UI-03: failed explicit open reports launchFailed")
        } else {
            expect(false, "U-UI-03: failed explicit open returns launchFailed")
        }
        if let staged = failingStagedURL {
            expect(!FileManager.default.fileExists(atPath: staged.path)
                   && !FileManager.default.fileExists(atPath: staged.deletingLastPathComponent().path),
                   "U-UI-03: failed explicit open cleans up staged installer")
        }
        let secondOpen = failingCoordinator.openVerifiedInstaller()
        expect(secondOpen == nil && failingOpenCount == 1, "U-UI-03: state cleared after failed open (no repeat open)")

        // Coordinator: cancellation race with an in-flight download that still completes
        // must not leave a staged installer behind.
        do {
            let racePkg = Data("cancellation race payload".utf8)
            let raceHex = updaterSHA256Hex(racePkg)
            let raceManifest = Data(updaterManifestLine(raceHex, installerAssetName).utf8)
            let raceGate = UpdaterTestGate()
            let raceTransport = UpdaterMockTransport { url, _ in
                if url.lastPathComponent == "SHA256SUMS.txt" {
                    return (raceManifest, updaterHTTPResponse(raceManifest, status: 200))
                }
                await raceGate.wait()
                return (racePkg, updaterHTTPResponse(racePkg, status: 200))
            }
            let raceCoordinator = KeyKeyUpdateCoordinator(
                transport: raceTransport,
                opener: { _ in true }
            )
            var raceStatuses: [KeyKeyUpdateStatus] = []
            raceCoordinator.startDownload(candidate: candidateToDownload) { raceStatuses.append($0) }
            let reachedInstaller = updaterWaitUntil { raceTransport.requests.count >= 2 }
            expect(reachedInstaller, "U-UI-03: cancellation-race download reaches installer fetch")
            _ = raceCoordinator.cancel()
            raceGate.open()
            let cleaned = updaterWaitUntil { updaterStagingDirs().isEmpty }
            expect(cleaned, "U-UI-03: cancellation race removes late staged installer directory")
            var sawVerified = false
            if case .verifiedReady = raceStatuses.last { sawVerified = true }
            expect(!sawVerified, "U-UI-03: cancellation race never reports verifiedReady")
        }

        // Coordinator: starting a new download removes the previous staged directory
        var dynamicPayload = Data("first payload".utf8)
        var dynamicManifest = Data(updaterManifestLine(updaterSHA256Hex(dynamicPayload), installerAssetName).utf8)
        let dynamicTransport = UpdaterMockTransport { url, _ in
            if url.lastPathComponent == "SHA256SUMS.txt" {
                return (dynamicManifest, updaterHTTPResponse(dynamicManifest, status: 200))
            }
            return (dynamicPayload, updaterHTTPResponse(dynamicPayload, status: 200))
        }
        let dynamicCoordinator = KeyKeyUpdateCoordinator(
            transport: dynamicTransport,
            opener: { _ in true }
        )
        var dynamicStatuses: [KeyKeyUpdateStatus] = []
        dynamicCoordinator.startDownload(candidate: candidateToDownload) { dynamicStatuses.append($0) }
        let firstReady = updaterWaitUntil {
            if case .verifiedReady = dynamicStatuses.last { return true }
            return false
        }
        var firstDynamicURL: URL?
        if case .verifiedReady(let url, _, _) = dynamicStatuses.last { firstDynamicURL = url }
        expect(firstReady && firstDynamicURL != nil, "U-UI-03: first dynamic download verifies")

        dynamicPayload = Data("second payload".utf8)
        dynamicManifest = Data(updaterManifestLine(updaterSHA256Hex(dynamicPayload), installerAssetName).utf8)
        dynamicCoordinator.startDownload(candidate: candidateToDownload) { dynamicStatuses.append($0) }
        if let oldURL = firstDynamicURL {
            expect(!FileManager.default.fileExists(atPath: oldURL.path)
                   && !FileManager.default.fileExists(atPath: oldURL.deletingLastPathComponent().path),
                   "U-UI-03: starting a new download removes prior staging directory")
        }
        let secondReady = updaterWaitUntil {
            if case .verifiedReady(let url, _, let sha256) = dynamicStatuses.last {
                return url != firstDynamicURL && sha256 == updaterSHA256Hex(Data("second payload".utf8))
            }
            if case .failed = dynamicStatuses.last { return true }
            return false
        }
        if case .verifiedReady(let secondURL, _, _) = dynamicStatuses.last {
            expect(secondReady && FileManager.default.fileExists(atPath: secondURL.path),
                   "U-UI-03: superseding download stages new verified installer")
            _ = dynamicCoordinator.cancel()
            expect(!FileManager.default.fileExists(atPath: secondURL.path)
                   && !FileManager.default.fileExists(atPath: secondURL.deletingLastPathComponent().path),
                   "U-UI-03: final cancel removes superseding staging directory")
        } else {
            expect(false, "U-UI-03: superseding download verifies (got \(String(describing: dynamicStatuses.last)))")
        }
    }

    // MARK: U-CHAN — Channel matching helpers

    do {
        let ch = updaterChannel()
        let page = URL(string: "https://github.com/\(ch.owner.lowercased())/\(ch.repo.lowercased())/releases/tag/v1.2.0")!
        expect(ch.matchesReleasePage(page, rawTag: "v1.2.0"), "U-CHAN-02: release page path matches owner/repo case-insensitively")
        expect(!ch.matchesReleasePage(page, rawTag: "v1.2.1"), "U-CHAN-02: release page tag mismatch rejected")
        expect(!ch.matchesReleasePage(URL(string: "https://github.com/\(ch.owner)/\(ch.repo)/releases/tag/v1.2.0?x=1")!, rawTag: "v1.2.0"),
               "U-CHAN-02: release page with query rejected")
        expect(!ch.matchesReleasePage(URL(string: "https://github.com/\(ch.owner)/\(ch.repo)/releases/tag/../v1.2.0")!, rawTag: "v1.2.0"),
               "U-CHAN-02: release page with traversal path rejected")

        let pkgName = "KeyKeyMac-1.2.0.pkg"
        let dl = URL(string: "https://github.com/\(ch.owner.uppercased())/\(ch.repo.uppercased())/releases/download/v1.2.0/\(pkgName)")!
        expect(ch.matchesDownloadURL(dl, rawTag: "v1.2.0", assetName: pkgName), "U-CHAN-02: download URL matches owner/repo case-insensitively")
        expect(!ch.matchesDownloadURL(dl, rawTag: "v1.2.1", assetName: pkgName), "U-CHAN-02: download URL tag mismatch rejected")
        expect(!ch.matchesDownloadURL(dl, rawTag: "v1.2.0", assetName: "KeyKeyMac-9.9.9.pkg"), "U-CHAN-02: download URL asset mismatch rejected")
        expect(!ch.matchesDownloadURL(URL(string: "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/\(pkgName)#frag")!, rawTag: "v1.2.0", assetName: pkgName),
               "U-CHAN-02: download URL with fragment rejected")
        expect(!ch.matchesDownloadURL(URL(string: "https://github.com/\(ch.owner)/\(ch.repo)/releases/download/v1.2.0/..%2F\(pkgName)")!, rawTag: "v1.2.0", assetName: pkgName),
               "U-CHAN-02: percent-encoded download path rejected")
        expect(!KeyKeyUpdateValidation.isSafeName("KeyKeyMac-1.2.0.pkg?x"), "U-CHAN-02: safe name rejects query-like characters")
        expect(KeyKeyUpdateValidation.isSafeName(pkgName), "U-CHAN-02: safe name accepts expected installer filename")
    }
}
