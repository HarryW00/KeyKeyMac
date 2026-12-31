import Foundation

// MARK: - Trilingual Updater Result & Failure Messages

public struct KeyKeyUpdateText: Equatable {
    public let title: String
    public let guidance: String
    public let detail: String

    public init(title: String, guidance: String, detail: String) {
        self.title = title
        self.guidance = guidance
        self.detail = detail
    }
}

public enum KeyKeyUpdateStrings {
    public static func failureText(_ failure: KeyKeyUpdateFailure, lang: String) -> KeyKeyUpdateText {
        let title: String
        let guidance: String
        switch failure.category {
        case .network:
            title = KeyKeyLocalization.t(
                lang,
                zhHK: "網絡連線或 HTTP 錯誤",
                zhCN: "网络连接或 HTTP 错误",
                en: "Network or HTTP error"
            )
            guidance = KeyKeyLocalization.t(
                lang,
                zhHK: "請檢查網絡連線後重試，或開啟發佈頁面手動下載並核對 SHA-256。",
                zhCN: "请检查网络连接后重试，或打开发布页面手动下载并核对 SHA-256。",
                en: "Check your connection and retry, or open the release page to verify manually."
            )
        case .invalidMetadata:
            title = KeyKeyLocalization.t(
                lang,
                zhHK: "發佈資訊無效",
                zhCN: "发布信息无效",
                en: "Invalid release metadata"
            )
            guidance = KeyKeyLocalization.t(
                lang,
                zhHK: "無法讀取此版本的發佈資訊；請稍後重試，或開啟發佈頁面手動確認。",
                zhCN: "无法读取此版本的发布信息；请稍后重试，或打开发布页面手动确认。",
                en: "The release metadata could not be validated; retry later or open the release page to verify manually."
            )
        case .missingChecksum:
            title = KeyKeyLocalization.t(
                lang,
                zhHK: "缺少校驗資訊",
                zhCN: "缺少校验信息",
                en: "Missing checksum information"
            )
            guidance = KeyKeyLocalization.t(
                lang,
                zhHK: "不要安裝此檔案；請重試，或開啟發佈頁面手動核對 SHA-256，亦可從原始碼自行建置。",
                zhCN: "不要安装此文件；请重试，或打开发布页面手动核对 SHA-256，亦可从源代码自行构建。",
                en: "Do not install this file; retry, verify SHA-256 manually on the release page, or build from source."
            )
        case .malformedChecksum:
            title = KeyKeyLocalization.t(
                lang,
                zhHK: "校驗資訊格式無效",
                zhCN: "校验信息格式无效",
                en: "Malformed checksum information"
            )
            guidance = KeyKeyLocalization.t(
                lang,
                zhHK: "不要安裝此檔案；請重試，或開啟發佈頁面手動核對 SHA-256，亦可從原始碼自行建置。",
                zhCN: "不要安装此文件；请重试，或打开发布页面手动核对 SHA-256，亦可从源代码自行构建。",
                en: "Do not install this file; retry, verify SHA-256 manually on the release page, or build from source."
            )
        case .checksumMismatch:
            title = KeyKeyLocalization.t(
                lang,
                zhHK: "SHA-256 校驗不符",
                zhCN: "SHA-256 校验不符",
                en: "SHA-256 checksum mismatch"
            )
            guidance = KeyKeyLocalization.t(
                lang,
                zhHK: "不要安裝此檔案；請重試下載，或開啟發佈頁面手動核對 SHA-256。",
                zhCN: "不要安装此文件；请重试下载，或打开发布页面手动核对 SHA-256。",
                en: "Do not install this file; retry the download or verify SHA-256 manually on the release page."
            )
        case .untrustedSource:
            title = KeyKeyLocalization.t(
                lang,
                zhHK: "發佈來源不受信任",
                zhCN: "发布来源不受信任",
                en: "Untrusted or mismatched release source"
            )
            guidance = KeyKeyLocalization.t(
                lang,
                zhHK: "此版本的來源、標籤或下載網址與設定通道不符；不要安裝。請開啟官方發佈頁面手動確認，或從原始碼自行建置。",
                zhCN: "此版本的来源、标签或下载网址与设定通道不符；不要安装。请打开官方发布页面手动确认，或从源代码自行构建。",
                en: "The release source, tag, or download URL does not match the configured channel; do not install. Open the official release page to verify, or build from source."
            )
        case .sizeLimit:
            title = KeyKeyLocalization.t(
                lang,
                zhHK: "檔案超出大小限制",
                zhCN: "文件超出大小限制",
                en: "Download exceeded the size limit"
            )
            guidance = KeyKeyLocalization.t(
                lang,
                zhHK: "下載內容為空或超出允許大小；請重試，或從原始碼自行建置。",
                zhCN: "下载内容为空或超出允许大小；请重试，或从源代码自行构建。",
                en: "The download was empty or exceeded the allowed size; retry or build from source."
            )
        case .diskWrite:
            title = KeyKeyLocalization.t(
                lang,
                zhHK: "無法寫入暫存安裝檔",
                zhCN: "无法写入暂存安装文件",
                en: "Could not stage the installer on disk"
            )
            guidance = KeyKeyLocalization.t(
                lang,
                zhHK: "請檢查磁碟空間與權限後重試，或開啟發佈頁面手動下載並核對 SHA-256。",
                zhCN: "请检查磁盘空间与权限后重试，或打开发布页面手动下载并核对 SHA-256。",
                en: "Check disk space and permissions and retry, or open the release page to download and verify manually."
            )
        case .launchFailed:
            title = KeyKeyLocalization.t(
                lang,
                zhHK: "無法開啟已驗證的安裝檔",
                zhCN: "无法打开已验证的安装文件",
                en: "Could not open the verified installer"
            )
            guidance = KeyKeyLocalization.t(
                lang,
                zhHK: "請重試，檢查檔案權限，或開啟已驗證檔案或發佈頁面手動處理。",
                zhCN: "请重试，检查文件权限，或打开已验证文件或发布页面手动处理。",
                en: "Retry, check file permissions, or open the verified file or release page manually."
            )
        }
        return KeyKeyUpdateText(
            title: title,
            guidance: guidance,
            detail: failure.technicalDetail
        )
    }

    public static func verifiedText(
        assetName: String,
        sha256: String,
        lang: String
    ) -> KeyKeyUpdateText {
        let title = KeyKeyLocalization.t(
            lang,
            zhHK: "SHA-256 驗證通過",
            zhCN: "SHA-256 校验通过",
            en: "SHA-256 verified"
        )
        let guidance = KeyKeyLocalization.t(
            lang,
            zhHK: "已驗證安裝檔 \(assetName) 的 SHA-256：\(sha256)。請核對無誤後，再點擊「開啟安裝檔」。",
            zhCN: "已验证安装文件 \(assetName) 的 SHA-256：\(sha256)。请核对无误后，再点击“打开安装文件”。",
            en: "Verified SHA-256 for \(assetName): \(sha256). Review it before clicking Open Installer."
        )
        return KeyKeyUpdateText(title: title, guidance: guidance, detail: sha256)
    }

    public static func updateAvailableText(version: String, lang: String) -> KeyKeyUpdateText {
        let title = KeyKeyLocalization.t(
            lang,
            zhHK: "發現新版本",
            zhCN: "发现新版本",
            en: "New version available"
        )
        let guidance = KeyKeyLocalization.t(
            lang,
            zhHK: "新版本 v\(version) 已可供下載與驗證。",
            zhCN: "新版本 v\(version) 已可供下载与验证。",
            en: "Version v\(version) is available to download and verify."
        )
        return KeyKeyUpdateText(title: title, guidance: guidance, detail: "v\(version)")
    }
}
