import AppKit

// MARK: - Strictly Separated Reverse-Lookup Tooltip (10,000 ms) vs Status Toast (750 ms)

public enum KeyKeyPanelPositioning {
    public static func bestVisibleFrame(
        for caretRect: NSRect,
        screens: [(frame: NSRect, visibleFrame: NSRect)],
        fallback: NSRect = NSRect(x: 0, y: 0, width: 1440, height: 900)
    ) -> NSRect {
        guard !screens.isEmpty else { return fallback }
        let mid = NSPoint(x: caretRect.midX, y: caretRect.midY)
        for sc in screens {
            if mid.x >= sc.frame.minX && mid.x <= sc.frame.maxX
                && mid.y >= sc.frame.minY && mid.y <= sc.frame.maxY {
                return sc.visibleFrame
            }
        }
        var bestOverlapArea: CGFloat = 0
        var bestOverlapVisible: NSRect? = nil
        for sc in screens {
            let inter = caretRect.intersection(sc.frame)
            if !inter.isNull && inter.width >= 0 && inter.height >= 0 {
                let area = max(inter.width, 1) * max(inter.height, 1)
                if (inter.width > 0 || inter.height > 0) && area > bestOverlapArea {
                    bestOverlapArea = area
                    bestOverlapVisible = sc.visibleFrame
                }
            }
        }
        if let vis = bestOverlapVisible {
            return vis
        }
        var bestDistSq = CGFloat.greatestFiniteMagnitude
        var nearestVisible = screens[0].visibleFrame
        for sc in screens {
            let clampedX = min(max(mid.x, sc.frame.minX), sc.frame.maxX)
            let clampedY = min(max(mid.y, sc.frame.minY), sc.frame.maxY)
            let dx = mid.x - clampedX
            let dy = mid.y - clampedY
            let d2 = dx * dx + dy * dy
            if d2 < bestDistSq {
                bestDistSq = d2
                nearestVisible = sc.visibleFrame
            }
        }
        return nearestVisible
    }

    public static func screenFrame(for caretRect: NSRect) -> NSRect {
        let pairs = NSScreen.screens.map { (frame: $0.frame, visibleFrame: $0.visibleFrame) }
        let fallback = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        return bestVisibleFrame(for: caretRect, screens: pairs, fallback: fallback)
    }

    public static func screenFrame(containing point: NSPoint) -> NSRect {
        return screenFrame(for: NSRect(origin: point, size: .zero))
    }

    public static func anchorBelowOrAbove(
        panelSize: NSSize,
        caretRect: NSRect,
        visibleFrame visible: NSRect,
        verticalGap: CGFloat = 6.0
    ) -> NSPoint {
        var x = caretRect.origin.x
        if x + panelSize.width > visible.maxX - 8 {
            x = visible.maxX - panelSize.width - 8
        }
        if x < visible.minX + 8 {
            x = visible.minX + 8
        }

        let minY = visible.minY + 8
        let maxY = max(minY, visible.maxY - panelSize.height - 8)
        let belowY = caretRect.minY - panelSize.height - verticalGap
        let aboveY = caretRect.maxY + verticalGap
        let spaceBelow = caretRect.minY - verticalGap - minY
        let spaceAbove = (visible.maxY - 8) - (caretRect.maxY + verticalGap)

        let y: CGFloat
        if panelSize.height <= spaceBelow {
            y = max(minY, min(belowY, maxY))
        } else if panelSize.height <= spaceAbove {
            y = max(minY, min(aboveY, maxY))
        } else if spaceAbove > spaceBelow {
            y = max(minY, min(aboveY, maxY))
        } else {
            y = max(minY, min(belowY, maxY))
        }
        return NSPoint(x: floor(x), y: floor(y))
    }

    public static func anchorBelowOrAbove(
        panelSize: NSSize,
        caretRect: NSRect,
        verticalGap: CGFloat = 6.0
    ) -> NSPoint {
        return anchorBelowOrAbove(
            panelSize: panelSize,
            caretRect: caretRect,
            visibleFrame: screenFrame(for: caretRect),
            verticalGap: verticalGap
        )
    }
}

/// Single Source of Truth for macOS Spaces/Desktop panel membership and active-Space re-attachment.
/// - AppKit forbids setting both `.canJoinAllSpaces` and `.moveToActiveSpace` on the same window.
/// - `.stationary` pins a window like a desktop widget and can strand IME overlays on Space 1 on
///   macOS 26+; `.transient` is the canonical AppKit flag for floating IME HUDs and palettes.
public enum KeyKeyPanelSpacePolicy {
    /// Persistent Floating Status Bar: spans all Desktops and Full-Screen Spaces.
    public static let persistentOverlayCollectionBehavior: NSWindow.CollectionBehavior = [
        .canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle, .transient
    ]

    /// On-demand caret and auxiliary popups (Candidate, FloatingInputBuffer, ToolTip/Toast,
    /// Symbol, Punctuation Keyboard): migrate directly onto the active Space when shown.
    public static let transientPopupCollectionBehavior: NSWindow.CollectionBehavior = [
        .moveToActiveSpace, .fullScreenAuxiliary, .ignoresCycle, .transient
    ]

    /// Applies shared non-activating floating panel settings.
    /// Sets `isFloatingPanel = true` strictly BEFORE `level` so AppKit's setter never clobbers
    /// `.statusBar` / `.popUpMenu` back down to `.floating` (3).
    public static func configurePanel(
        _ panel: NSPanel,
        level: NSWindow.Level,
        collectionBehavior: NSWindow.CollectionBehavior
    ) {
        panel.isFloatingPanel = true
        panel.level = level
        panel.becomesKeyOnlyIfNeeded = true
        panel.canHide = false
        panel.hidesOnDeactivate = false
        panel.collectionBehavior = collectionBehavior
    }

    /// Orders `panel` onto the currently active Space. Re-attaches via `orderOut(nil)` first only
    /// when `forceReattach` is requested (e.g. `activeSpaceDidChangeNotification`) or when a
    /// visible panel has drifted off the active Space (`!panel.isOnActiveSpace`).
    public static func orderFrontOnActiveSpace(
        _ panel: NSPanel,
        collectionBehavior: NSWindow.CollectionBehavior,
        forceReattach: Bool = false
    ) {
        if panel.collectionBehavior != collectionBehavior {
            panel.collectionBehavior = collectionBehavior
        }
        if forceReattach || (panel.isVisible && !panel.isOnActiveSpace) {
            panel.orderOut(nil)
        }
        panel.orderFrontRegardless()
    }
}

private final class ClickDismissBubbleView: NSView {
    var palette: KeyKeyThemePalette?
    var text: String = ""
    var fontSize: CGFloat = 13
    var onMouseDownDismiss: (() -> Void)?

    override var isFlipped: Bool { true }

    override func mouseDown(with event: NSEvent) {
        onMouseDownDismiss?()
    }

    override func rightMouseDown(with event: NSEvent) {
        onMouseDownDismiss?()
    }

    override func draw(_ dirtyRect: NSRect) {
        guard let pal = palette else { return }
        let bgPath = NSBezierPath(roundedRect: bounds.insetBy(dx: 0.5, dy: 0.5), xRadius: 8, yRadius: 8)
        pal.background.setFill()
        bgPath.fill()
        pal.border.setStroke()
        bgPath.lineWidth = 1.0
        bgPath.stroke()

        let attrs: [NSAttributedString.Key: Any] = [
            .font: NSFont.systemFont(ofSize: fontSize, weight: .medium),
            .foregroundColor: pal.primaryText
        ]
        let textRect = bounds.insetBy(dx: 12, dy: 7)
        (text as NSString).draw(in: textRect, withAttributes: attrs)
    }
}

public final class KeyKeyToolTipAndToastController {
    public static let kToolTipHoldMs: Int = 10_000
    public static let kStatusToastHoldMs: Int = 750

    private var toolTipPanel: NSPanel?
    private var toolTipView: ClickDismissBubbleView?
    private var toolTipTimer: Timer?

    private var toastPanel: NSPanel?
    private var toastView: ClickDismissBubbleView?
    private var toastTimer: Timer?
    internal var hostToolTipPanel: NSPanel? { toolTipPanel }
    internal var hostToastPanel: NSPanel? { toastPanel }
    public var toolTipCollectionBehavior: NSWindow.CollectionBehavior { toolTipPanel?.collectionBehavior ?? [] }
    public var toolTipLevel: NSWindow.Level { toolTipPanel?.level ?? .normal }
    public var toolTipHidesOnDeactivate: Bool { toolTipPanel?.hidesOnDeactivate ?? true }
    public var toastCollectionBehavior: NSWindow.CollectionBehavior { toastPanel?.collectionBehavior ?? [] }
    public var toastLevel: NSWindow.Level { toastPanel?.level ?? .normal }
    public var toastHidesOnDeactivate: Bool { toastPanel?.hidesOnDeactivate ?? true }

    public private(set) var isToolTipVisible: Bool = false
    public private(set) var isToastVisible: Bool = false
    public private(set) var lastToolTipText: String = ""
    public private(set) var lastToolTipHoldMs: Int = 0
    public private(set) var lastToastHoldMs: Int = 0

    public init() {}

    private func makePanel() -> (NSPanel, ClickDismissBubbleView) {
        let panel = NSPanel(
            contentRect: NSRect(x: 0, y: 0, width: 200, height: 36),
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        KeyKeyPanelSpacePolicy.configurePanel(
            panel,
            level: .popUpMenu,
            collectionBehavior: KeyKeyPanelSpacePolicy.transientPopupCollectionBehavior
        )
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true

        let view = ClickDismissBubbleView(frame: panel.contentView?.bounds ?? .zero)
        view.autoresizingMask = [.width, .height]
        panel.contentView = view
        return (panel, view)
    }

    private func measureBubble(text: String, fontSize: CGFloat, maxWidth: CGFloat) -> NSSize {
        let attrs: [NSAttributedString.Key: Any] = [
            .font: NSFont.systemFont(ofSize: fontSize, weight: .medium)
        ]
        let rect = (text as NSString).boundingRect(
            with: NSSize(width: maxWidth, height: 400),
            options: [.usesLineFragmentOrigin, .usesFontLeading],
            attributes: attrs
        )
        return NSSize(width: ceil(rect.width) + 26, height: max(30, ceil(rect.height) + 16))
    }

    /// Shows the Reverse-Lookup (`反查`) tooltip for 10,000 ms (dismissed immediately on click/next-key/popup toggle).
    public func showToolTip(
        text: String,
        caretRect: NSRect,
        appearance: KeyKeyAppearanceSettings,
        headlessTestMode: Bool = false
    ) {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            dismissToolTip()
            return
        }
        toolTipTimer?.invalidate()
        lastToolTipText = trimmed
        lastToolTipHoldMs = Self.kToolTipHoldMs
        isToolTipVisible = true

        if !headlessTestMode {
            if toolTipPanel == nil {
                let (p, v) = makePanel()
                v.onMouseDownDismiss = { [weak self] in self?.dismissToolTip() }
                toolTipPanel = p
                toolTipView = v
            }
            let pal = KeyKeyThemePalette.resolve(appearance: appearance)
            let fontSize = CGFloat(max(12, min(22, appearance.candidateFontSize - 1)))
            let sz = measureBubble(text: trimmed, fontSize: fontSize, maxWidth: 420)
            let origin = KeyKeyPanelPositioning.anchorBelowOrAbove(panelSize: sz, caretRect: caretRect, verticalGap: 10)
            toolTipView?.palette = pal
            toolTipView?.text = trimmed
            toolTipView?.fontSize = fontSize
            toolTipPanel?.setFrame(NSRect(origin: origin, size: sz), display: true)
            toolTipView?.needsDisplay = true
            if let p = toolTipPanel {
                KeyKeyPanelSpacePolicy.orderFrontOnActiveSpace(
                    p,
                    collectionBehavior: KeyKeyPanelSpacePolicy.transientPopupCollectionBehavior
                )
            }
        }

        toolTipTimer = Timer.scheduledTimer(withTimeInterval: Double(Self.kToolTipHoldMs) / 1000.0, repeats: false) { [weak self] _ in
            self?.dismissToolTip()
        }
    }

    public func dismissToolTip() {
        toolTipTimer?.invalidate()
        toolTipTimer = nil
        isToolTipVisible = false
        toolTipPanel?.orderOut(nil)
    }

    /// Shows a brief 750 ms mode-switch toast (only when `ShouldUseNotifyWindow == true`).
    public func showStatusToast(
        text: String,
        caretRect: NSRect,
        appearance: KeyKeyAppearanceSettings,
        headlessTestMode: Bool = false
    ) {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, appearance.showNotifyWindow else { return }
        toastTimer?.invalidate()
        lastToastHoldMs = Self.kStatusToastHoldMs
        isToastVisible = true

        if !headlessTestMode {
            if toastPanel == nil {
                let (p, v) = makePanel()
                v.onMouseDownDismiss = { [weak self] in self?.dismissToast() }
                toastPanel = p
                toastView = v
            }
            let pal = KeyKeyThemePalette.resolve(appearance: appearance)
            let sz = measureBubble(text: trimmed, fontSize: 14, maxWidth: 280)
            let visible = KeyKeyPanelPositioning.screenFrame(containing: caretRect.origin)
            let origin = NSPoint(
                x: floor(visible.midX - sz.width * 0.5),
                y: floor(visible.minY + 110)
            )
            toastView?.palette = pal
            toastView?.text = trimmed
            toastView?.fontSize = 14
            toastPanel?.setFrame(NSRect(origin: origin, size: sz), display: true)
            toastView?.needsDisplay = true
            if let p = toastPanel {
                KeyKeyPanelSpacePolicy.orderFrontOnActiveSpace(
                    p,
                    collectionBehavior: KeyKeyPanelSpacePolicy.transientPopupCollectionBehavior
                )
            }
        }

        toastTimer = Timer.scheduledTimer(withTimeInterval: Double(Self.kStatusToastHoldMs) / 1000.0, repeats: false) { [weak self] _ in
            self?.dismissToast()
        }
    }

    public func dismissToast() {
        toastTimer?.invalidate()
        toastTimer = nil
        isToastVisible = false
        toastPanel?.orderOut(nil)
    }

    public func reassertOnActiveSpace(forceReattach: Bool = true) {
        if let p = toolTipPanel, p.isVisible {
            KeyKeyPanelSpacePolicy.orderFrontOnActiveSpace(
                p,
                collectionBehavior: KeyKeyPanelSpacePolicy.transientPopupCollectionBehavior,
                forceReattach: forceReattach
            )
        }
        if let p = toastPanel, p.isVisible {
            KeyKeyPanelSpacePolicy.orderFrontOnActiveSpace(
                p,
                collectionBehavior: KeyKeyPanelSpacePolicy.transientPopupCollectionBehavior,
                forceReattach: forceReattach
            )
        }
    }

    public func dismissAll() {
        dismissToolTip()
        dismissToast()
    }
}
