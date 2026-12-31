import Foundation
import CryptoKit

// MARK: - Manual SHA-256-Verified GitHub Releases Updater (Preferences App ONLY — Never in IME!)
//
// Trust model / limitations:
// - Updates are user-initiated only; no startup, background, or periodic checks.
// - The release channel is fixed at build time by `KeyKeyBuildConfig`; there is no
//   runtime user-selectable channel. Metadata, release page, tag, and asset URLs must
//   all belong to the configured owner/repository/tag.
// - `SHA256SUMS.txt` parsing is strict and unambiguous. When GitHub supplies an asset
//   `digest` (`sha256:<64 hex>`), it must equal the accepted manifest digest.
// - No project signing key exists in this milestone. A future detached-signature hook
//   (`KeyKeyIntegrityHook`) is provided, but until it is implemented the manifest and
//   installer come from the same GitHub release channel: this is defense-in-depth,
//   not independent project-key authenticity, and never claims Apple-validated status.

public enum KeyKeyUpdateStatus: Equatable {
    case idle
    case checking
    case upToDate(current: String)
    case updateAvailable(KeyKeyReleaseCandidate)
    case downloading(progress: Double)
    case verifiedReady(installerURL: URL, assetName: String, sha256: String)
    case failed(KeyKeyUpdateFailure)
}

// MARK: - HTTP Transport & Redirect Guard

public protocol KeyKeyHTTPTransport {
    func get(_ url: URL, acceptJSON: Bool) async throws -> (Data, HTTPURLResponse)
}

/// Per-task redirect guard: hop accounting is keyed by `URLSessionTask.taskIdentifier`
/// so each transfer gets an independent 5-hop budget rather than sharing one counter.
public final class GitHubRedirectGuard: NSObject, URLSessionTaskDelegate {
    private let lock = NSLock()
    private var hopCounts: [Int: Int] = [:]

    public override init() {
        super.init()
    }

    private func nextHopCount(for taskIdentifier: Int) -> Int {
        lock.lock()
        defer { lock.unlock() }
        let next = (hopCounts[taskIdentifier] ?? 0) + 1
        hopCounts[taskIdentifier] = next
        return next
    }

    public func urlSession(
        _ session: URLSession,
        task: URLSessionTask,
        willPerformHTTPRedirection response: HTTPURLResponse,
        newRequest request: URLRequest,
        completionHandler: @escaping (URLRequest?) -> Void
    ) {
        let next = nextHopCount(for: task.taskIdentifier)
        guard let url = request.url,
              KeyKeyRedirectPolicy.allowsRedirect(nextHops: next, to: url) else {
            completionHandler(nil)
            return
        }
        completionHandler(request)
    }

    public func urlSession(
        _ session: URLSession,
        task: URLSessionTask,
        didCompleteWithError error: Error?
    ) {
        lock.lock()
        hopCounts.removeValue(forKey: task.taskIdentifier)
        lock.unlock()
    }
}

public final class KeyKeyURLSessionTransport: KeyKeyHTTPTransport {
    public init() {}

    public func get(_ url: URL, acceptJSON: Bool) async throws -> (Data, HTTPURLResponse) {
        guard KeyKeyRedirectPolicy.isAllowedURL(url) else {
            throw URLError(.badURL)
        }
        let guardDelegate = GitHubRedirectGuard()
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 20
        config.timeoutIntervalForResource = 180
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        let session = URLSession(configuration: config, delegate: guardDelegate, delegateQueue: nil)
        defer { session.invalidateAndCancel() }

        var req = URLRequest(url: url)
        req.setValue("KeyKeyMac/\(KeyKeyBuildConfig.appVersion)", forHTTPHeaderField: "User-Agent")
        if acceptJSON {
            req.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        }

        let (data, response) = try await session.data(for: req)
        guard let http = response as? HTTPURLResponse else {
            throw URLError(.badServerResponse)
        }
        if let finalURL = http.url, !KeyKeyRedirectPolicy.isAllowedURL(finalURL) {
            throw URLError(.badServerResponse)
        }
        return (data, http)
    }
}

// MARK: - Updater Checker

public enum KeyKeyUpdateChecker {
    public static let maxMetadataBytes = 1_048_576
    public static let maxInstallerBytes = 128 * 1024 * 1024

    public static func compareSemVer(_ a: String, _ b: String) -> ComparisonResult {
        let pa = a.trimmingCharacters(in: CharacterSet(charactersIn: "vV ")).split(separator: ".").map { Int($0) ?? 0 }
        let pb = b.trimmingCharacters(in: CharacterSet(charactersIn: "vV ")).split(separator: ".").map { Int($0) ?? 0 }
        let n = max(pa.count, pb.count)
        for i in 0..<n {
            let va = i < pa.count ? pa[i] : 0
            let vb = i < pb.count ? pb[i] : 0
            if va < vb { return .orderedAscending }
            if va > vb { return .orderedDescending }
        }
        return .orderedSame
    }

    private static func isValidVersion(_ value: String) -> Bool {
        return KeyKeyUpdateValidation.matchesFullPattern("^[0-9]+\\.[0-9]+\\.[0-9]+$", value)
    }

    private static func versionFromRawTag(_ rawTag: String) -> String? {
        var trimmed = rawTag.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.hasPrefix("v") || trimmed.hasPrefix("V") {
            trimmed.removeFirst()
        }
        trimmed = trimmed.trimmingCharacters(in: .whitespacesAndNewlines)
        guard isValidVersion(trimmed) else { return nil }
        return trimmed
    }

    private static func declaredContentLength(_ response: HTTPURLResponse) -> Int64? {
        if let raw = response.value(forHTTPHeaderField: "Content-Length") {
            let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
            if let n = Int64(trimmed) { return n }
        }
        return nil
    }

    private static func networkFailure(for error: Error) -> KeyKeyUpdateFailure {
        if let urlError = error as? URLError, urlError.code == .cancelled {
            return .network(statusCode: nil, detail: "Cancelled")
        }
        return .network(statusCode: nil, detail: error.localizedDescription)
    }

    private static func isCancellation(_ error: Error) -> Bool {
        if error is CancellationError { return true }
        if let urlError = error as? URLError, urlError.code == .cancelled { return true }
        return Task.isCancelled
    }

    /// Checks the build-time configured channel for the latest release metadata.
    public static func checkLatestRelease(
        transport: KeyKeyHTTPTransport = KeyKeyURLSessionTransport()
    ) async -> KeyKeyUpdateStatus {
        guard let channel = KeyKeyUpdateChannel.configured else {
            return .failed(.untrustedSource("Invalid build update channel configuration."))
        }
        return await checkLatestRelease(channel: channel, transport: transport)
    }

    /// Channel-explicit overload used by the configured entry point and deterministic tests.
    public static func checkLatestRelease(
        channel: KeyKeyUpdateChannel,
        transport: KeyKeyHTTPTransport = KeyKeyURLSessionTransport()
    ) async -> KeyKeyUpdateStatus {
        guard let apiURL = channel.apiURL else {
            return .failed(.untrustedSource("Invalid build update channel configuration."))
        }

        do {
            let (data, http) = try await transport.get(apiURL, acceptJSON: true)
            guard http.statusCode == 200 else {
                return .failed(.network(statusCode: http.statusCode, detail: "HTTP \(http.statusCode)"))
            }
            if let declared = declaredContentLength(http), declared > Int64(maxMetadataBytes) {
                return .failed(.sizeLimitExceeded("Release metadata exceeds 1 MiB."))
            }
            guard data.count <= maxMetadataBytes else {
                return .failed(.sizeLimitExceeded("Release metadata exceeds 1 MiB."))
            }

            let jsonObject: Any
            do {
                jsonObject = try JSONSerialization.jsonObject(with: data)
            } catch {
                return .failed(.invalidMetadata("Release metadata is not valid JSON."))
            }
            guard let obj = jsonObject as? [String: Any] else {
                return .failed(.invalidMetadata("Release metadata is not a JSON object."))
            }
            guard let tagName = obj["tag_name"] as? String else {
                return .failed(.invalidMetadata("Release metadata is missing tag_name."))
            }
            let rawTag = tagName.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !rawTag.isEmpty, KeyKeyUpdateValidation.isSafeName(rawTag) else {
                return .failed(.invalidMetadata("Malformed release tag."))
            }
            guard let latestVersion = versionFromRawTag(rawTag) else {
                return .failed(.invalidMetadata("Malformed release tag."))
            }

            let currentVersion = KeyKeyBuildConfig.appVersion
            guard compareSemVer(currentVersion, latestVersion) == .orderedAscending else {
                return .upToDate(current: currentVersion)
            }

            guard let htmlString = obj["html_url"] as? String,
                  let htmlURL = URL(string: htmlString),
                  channel.matchesReleasePage(htmlURL, rawTag: rawTag) else {
                return .failed(.untrustedSource("Release page URL does not match configured channel/tag."))
            }

            guard let assetsRaw = obj["assets"] as? [Any] else {
                return .failed(.invalidMetadata("Release metadata is missing an assets array."))
            }

            let checksumName = KeyKeyChecksumManifest.checksumAssetName
            let pkgName = "KeyKeyMac-\(latestVersion).pkg"
            let dmgName = "KeyKeyMac-\(latestVersion)-Universal.dmg"

            var checksumAssets: [[String: Any]] = []
            var pkgAssets: [[String: Any]] = []
            var dmgAssets: [[String: Any]] = []

            for item in assetsRaw {
                guard let asset = item as? [String: Any] else {
                    return .failed(.invalidMetadata("Release metadata contains a malformed asset entry."))
                }
                guard let name = asset["name"] as? String else {
                    return .failed(.invalidMetadata("Release metadata contains an asset without a name."))
                }
                if name == checksumName {
                    checksumAssets.append(asset)
                } else if name == pkgName {
                    pkgAssets.append(asset)
                } else if name == dmgName {
                    dmgAssets.append(asset)
                }
                // Unrelated assets are ignored.
            }

            guard checksumAssets.count <= 1 else {
                return .failed(.invalidMetadata("Release contains duplicate SHA256SUMS.txt assets."))
            }
            guard let checksumAssetDict = checksumAssets.first else {
                return .failed(.missingChecksumEntry("Release is missing SHA256SUMS.txt."))
            }

            let installerAssetDict: [String: Any]
            if !pkgAssets.isEmpty {
                guard pkgAssets.count == 1 else {
                    return .failed(.invalidMetadata("Release contains duplicate installer assets."))
                }
                installerAssetDict = pkgAssets[0]
            } else if !dmgAssets.isEmpty {
                guard dmgAssets.count == 1 else {
                    return .failed(.invalidMetadata("Release contains duplicate installer assets."))
                }
                installerAssetDict = dmgAssets[0]
            } else {
                return .failed(.invalidMetadata("Release is missing a KeyKeyMac-\(latestVersion) installer asset."))
            }

            let checksumResult = parseAsset(
                dict: checksumAssetDict,
                expectedName: checksumName,
                channel: channel,
                rawTag: rawTag,
                parseDigest: false
            )
            let checksumAsset: KeyKeyReleaseAsset
            switch checksumResult {
            case .success(let asset): checksumAsset = asset
            case .failure(let failure): return .failed(failure)
            }

            let installerResult = parseAsset(
                dict: installerAssetDict,
                expectedName: pkgAssets.isEmpty ? dmgName : pkgName,
                channel: channel,
                rawTag: rawTag,
                parseDigest: true
            )
            let installerAsset: KeyKeyReleaseAsset
            switch installerResult {
            case .success(let asset): installerAsset = asset
            case .failure(let failure): return .failed(failure)
            }

            let candidate = KeyKeyReleaseCandidate(
                rawTag: rawTag,
                version: latestVersion,
                releasePageURL: htmlURL,
                installer: installerAsset,
                checksum: checksumAsset
            )
            return .updateAvailable(candidate)
        } catch {
            if isCancellation(error) { return .idle }
            return .failed(networkFailure(for: error))
        }
    }

    private static func parseAsset(
        dict: [String: Any],
        expectedName: String,
        channel: KeyKeyUpdateChannel,
        rawTag: String,
        parseDigest: Bool
    ) -> Result<KeyKeyReleaseAsset, KeyKeyUpdateFailure> {
        guard let name = dict["name"] as? String,
              name == expectedName,
              KeyKeyUpdateValidation.isSafeName(name) else {
            return .failure(.untrustedSource("Release asset name does not match the configured release."))
        }
        guard let urlString = dict["browser_download_url"] as? String,
              let url = URL(string: urlString),
              channel.matchesDownloadURL(url, rawTag: rawTag, assetName: name) else {
            return .failure(.untrustedSource("Asset download URL does not match configured channel/tag."))
        }

        var apiDigest: String? = nil
        if parseDigest {
            let rawDigest: Any? = dict["digest"]
            switch parseAPIDigest(rawDigest) {
            case .success(let digest):
                apiDigest = digest
            case .failure(let failure):
                return .failure(failure)
            }
        }
        return .success(KeyKeyReleaseAsset(name: name, downloadURL: url, apiDigest: apiDigest))
    }

    private static func parseAPIDigest(_ raw: Any?) -> Result<String?, KeyKeyUpdateFailure> {
        guard let raw = raw, !(raw is NSNull) else {
            return .success(nil)
        }
        guard let digest = raw as? String,
              KeyKeyUpdateValidation.isValidAPIDigest(digest) else {
            return .failure(.malformedChecksum("Malformed GitHub asset digest."))
        }
        return .success(digest.lowercased())
    }

    /// Downloads and verifies the release checksum manifest and installer, then stages
    /// the verified installer atomically with 0600 permissions. Never opens the installer.
    public static func downloadAndVerifyInstaller(
        candidate: KeyKeyReleaseCandidate,
        transport: KeyKeyHTTPTransport = KeyKeyURLSessionTransport()
    ) async -> KeyKeyUpdateStatus {
        guard let channel = KeyKeyUpdateChannel.configured,
              let _ = channel.apiURL else {
            return .failed(.untrustedSource("Invalid build update channel configuration."))
        }

        // Re-validate the entire candidate provenance before any network access.
        guard KeyKeyUpdateValidation.isSafeName(candidate.rawTag),
              let expectedVersion = versionFromRawTag(candidate.rawTag),
              expectedVersion == candidate.version,
              KeyKeyUpdateValidation.isSafeName(candidate.installer.name),
              KeyKeyUpdateValidation.isSafeName(candidate.checksum.name),
              candidate.checksum.name == KeyKeyChecksumManifest.checksumAssetName,
              candidate.installer.name == "KeyKeyMac-\(candidate.version).pkg"
                || candidate.installer.name == "KeyKeyMac-\(candidate.version)-Universal.dmg" else {
            return .failed(.untrustedSource("Release candidate metadata does not match the configured channel."))
        }
        guard channel.matchesReleasePage(candidate.releasePageURL, rawTag: candidate.rawTag),
              channel.matchesDownloadURL(
                candidate.checksum.downloadURL,
                rawTag: candidate.rawTag,
                assetName: candidate.checksum.name
              ),
              channel.matchesDownloadURL(
                candidate.installer.downloadURL,
                rawTag: candidate.rawTag,
                assetName: candidate.installer.name
              ) else {
            return .failed(.untrustedSource("Release URLs do not match configured channel/tag."))
        }

        var normalizedAPIDigest: String? = nil
        if let rawDigest = candidate.installer.apiDigest {
            guard KeyKeyUpdateValidation.isValidAPIDigest(rawDigest) else {
                return .failed(.malformedChecksum("Malformed GitHub asset digest."))
            }
            normalizedAPIDigest = rawDigest.lowercased()
        }

        // Best-effort cleanup of stale app-owned staging directories before downloading.
        cleanupStaleStagingDirectories()

        var createdStagingDir: URL? = nil
        do {
            // 1. Download mandatory SHA256SUMS.txt and parse strictly.
            let (sumsData, sumsHTTP) = try await transport.get(candidate.checksum.downloadURL, acceptJSON: false)
            guard sumsHTTP.statusCode == 200 else {
                return .failed(.network(statusCode: sumsHTTP.statusCode, detail: "HTTP \(sumsHTTP.statusCode)"))
            }
            if let declared = declaredContentLength(sumsHTTP),
               declared > Int64(KeyKeyChecksumManifest.maxBytes) {
                return .failed(.sizeLimitExceeded("SHA256SUMS.txt exceeds 1 MiB."))
            }
            guard sumsData.count <= KeyKeyChecksumManifest.maxBytes else {
                return .failed(.sizeLimitExceeded("SHA256SUMS.txt exceeds 1 MiB."))
            }

            let manifestDigest: String
            switch KeyKeyChecksumManifest.digest(for: candidate.installer.name, from: sumsData) {
            case .success(let digest):
                manifestDigest = digest
            case .failure(let failure):
                return .failed(failure)
            }

            if let apiDigest = normalizedAPIDigest, apiDigest != manifestDigest {
                return .failed(.checksumMismatch(expected: apiDigest, actual: manifestDigest))
            }
            let expectedDigest = manifestDigest

            // 2. Download installer bytes (strict cap enforced before/after fetch).
            let (pkgData, pkgHTTP) = try await transport.get(candidate.installer.downloadURL, acceptJSON: false)
            guard pkgHTTP.statusCode == 200 else {
                return .failed(.network(statusCode: pkgHTTP.statusCode, detail: "HTTP \(pkgHTTP.statusCode)"))
            }
            if let declared = declaredContentLength(pkgHTTP),
               declared > Int64(maxInstallerBytes) {
                return .failed(.sizeLimitExceeded("Installer exceeds the 128 MiB size limit."))
            }
            guard !pkgData.isEmpty else {
                return .failed(.sizeLimitExceeded("Installer download is empty."))
            }
            guard pkgData.count <= maxInstallerBytes else {
                return .failed(.sizeLimitExceeded("Installer exceeds the 128 MiB size limit."))
            }

            let digest = SHA256.hash(data: pkgData)
            let actualHex = digest.map { String(format: "%02x", $0) }.joined()
            guard actualHex == expectedDigest else {
                return .failed(.checksumMismatch(expected: expectedDigest, actual: actualHex))
            }

            if let verifier = KeyKeyIntegrityHook.detachedSignatureVerifier {
                guard verifier.verify(
                    installerData: pkgData,
                    manifestData: sumsData,
                    assetName: candidate.installer.name
                ) else {
                    return .failed(.untrustedSource("Detached signature verification failed."))
                }
            }

            // 3. Stage verified installer atomically with 0600 permissions.
            let stageDir = FileManager.default.temporaryDirectory
                .appendingPathComponent("KeyKeyMac-Update-\(UUID().uuidString)", isDirectory: true)
            do {
                try FileManager.default.createDirectory(at: stageDir, withIntermediateDirectories: true)
            } catch {
                try? FileManager.default.removeItem(at: stageDir)
                return .failed(.diskWrite(error.localizedDescription))
            }
            createdStagingDir = stageDir
            let outURL = stageDir.appendingPathComponent(candidate.installer.name)
            do {
                try KeyKeyPlistStore.writeDataAtomic(
                    path: outURL.path,
                    data: pkgData,
                    requireNonEmpty: true,
                    newFileMode: 0o600
                )
            } catch {
                try? FileManager.default.removeItem(at: stageDir)
                createdStagingDir = nil
                return .failed(.diskWrite(error.localizedDescription))
            }
            createdStagingDir = nil
            return .verifiedReady(
                installerURL: outURL,
                assetName: candidate.installer.name,
                sha256: actualHex
            )
        } catch {
            if let dir = createdStagingDir {
                try? FileManager.default.removeItem(at: dir)
            }
            if isCancellation(error) { return .idle }
            return .failed(networkFailure(for: error))
        }
    }

    // MARK: - Staging Cleanup Helpers

    /// Removes the app-owned staging directory containing `url` if and only if the
    /// directory itself is a direct child of the system temporary directory with the
    /// `KeyKeyMac-Update-` prefix. Never deletes other temporary files.
    public static func cleanupStagingDirectory(containing url: URL) {
        let fm = FileManager.default
        let dir = url.deletingLastPathComponent().standardizedFileURL
        let temp = fm.temporaryDirectory.standardizedFileURL
        guard dir.lastPathComponent.hasPrefix("KeyKeyMac-Update-") else { return }
        let parent = dir.deletingLastPathComponent()
        let sameParent = parent.path == temp.path
            || parent.resolvingSymlinksInPath().path == temp.resolvingSymlinksInPath().path
        guard sameParent else { return }
        try? fm.removeItem(at: dir)
    }

    /// Best-effort removal of stale `KeyKeyMac-Update-*` directories under the system
    /// temporary directory. Only app-owned prefix directories are touched.
    public static func cleanupStaleStagingDirectories() {
        let fm = FileManager.default
        let temp = fm.temporaryDirectory
        guard let items = try? fm.contentsOfDirectory(
            at: temp,
            includingPropertiesForKeys: [.isDirectoryKey],
            options: []
        ) else {
            return
        }
        for item in items {
            guard item.lastPathComponent.hasPrefix("KeyKeyMac-Update-") else { continue }
            var isDir: ObjCBool = false
            guard fm.fileExists(atPath: item.path, isDirectory: &isDir), isDir.boolValue else {
                continue
            }
            try? fm.removeItem(at: item)
        }
    }
}
