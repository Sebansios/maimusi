import Foundation

/// Spacing and candidate services shared by all input sessions.
///
/// The core calls back into `space` / `candidates` through `hc_backend`.
/// The built-in engine spaces text; the helper process looks up conversion
/// candidates (한자, 기호 …). Builds without the spacing model let the helper
/// space text too.
final class EngineHub {
    static let shared = EngineHub()

    private let spacer: OpaquePointer?
    /// The settings window asks for previews from another thread.
    private let spacerLock = NSLock()
    let helper: EngineHelper?
    private var lastSpace: UnsafeMutablePointer<CChar>?
    private var lastCandidates: UnsafeMutablePointer<CChar>?
    private var idleTimer: Timer?
    private let timeout: TimeInterval = 0.6
    /// Remembered spacings as they appear at a word start. Kept ready because the
    /// candidate window asks on every key of a conversion.
    private var rememberedSpacings: [String] = []
    /// How long Space may wait for the helper to load when there is no built-in engine.
    private let startupWait: TimeInterval = 5

    var builtIn: Bool { spacer != nil }
    /// 변환 후보를 끄면 후보 프로그램을 띄우지 않는다.
    private var needsHelper: Bool { !builtIn || Settings.shared.bool("candidatesEnabled") }

    private init() {
        let model = Bundle.main.url(forResource: "spacing", withExtension: "hctg")
        spacer = model.flatMap { url in url.path.withCString { hc_spacer_load($0) } }
        helper = EngineHelper(bundle: Bundle.main)
        reloadSettings()
        NotificationCenter.default.addObserver(forName: Settings.didChange, object: nil, queue: .main) { [weak self] _ in
            self?.settingsChanged()
        }
        idleTimer = Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in self?.unloadIfIdle() }
    }

    private func reloadSettings() {
        helper?.configure(Settings.shared.engineOptions)
        if let spacer {
            let rules = Settings.rulesText(Settings.shared.spacingRules)
            spacerLock.withLock { rules.withCString { hc_spacer_configure(spacer, $0) } }
        }
        rememberedSpacings = Settings.shared.learnedBoundaries.compactMap { $0["spaced"].map { " " + $0 } }
    }

    /// 기억한 띄어쓰기가 이 글에 쓰였는지.
    func usesRemembered(_ text: String) -> Bool {
        let padded = " " + text
        return rememberedSpacings.contains(where: padded.contains)
    }

    private func settingsChanged() {
        reloadSettings()
        if needsHelper { helper?.start() } else { helper?.stop() }
    }

    /// Called when an input session becomes active and when a composition begins
    /// (the helper may have been unloaded while the same app stayed in front).
    func warmUp() {
        if needsHelper { helper?.start() }
    }

    private func unloadIfIdle() {
        let minutes = Settings.shared.int("idleUnloadMinutes")
        guard minutes > 0, let helper, helper.state == .ready else { return }
        if Date().timeIntervalSince(helper.lastUse) > Double(minutes) * 60 {
            helper.stop()
        }
    }

    var engineStatus: String {
        let e = AppInfo.engineName
        guard builtIn else {
            switch helper?.state {
            case nil: return "띄어쓰기 엔진 없음"
            case .ready?: return "\(e) 엔진 준비됨"
            case .starting?: return "\(e) 엔진 준비 중"
            case .failed?: return "\(e) 엔진을 시작하지 못했습니다"
            case .stopped?: return "\(e) 엔진 대기 중 (입력하면 시작)"
            }
        }
        guard needsHelper, let helper else { return "\(e) 엔진 준비됨" }
        switch helper.state {
        case .ready: return "\(e) 엔진 준비됨"
        case .starting: return "\(e) 엔진 준비됨 · 변환 후보 준비 중"
        case .failed: return "\(e) 엔진 준비됨 · 변환 후보를 시작하지 못했습니다"
        case .stopped: return "\(e) 엔진 준비됨 · 변환 후보 대기 중 (입력하면 시작)"
        }
    }

    func space(_ text: String) -> String? {
        if let spacer {
            // 훈음 찾기를 켰을 때 훈음(배울학학교교)만 친 글은 붙여 두어야 한자 후보를 찾는다.
            if Settings.shared.bool("hanjaGlossSearch"), let helper, helper.state == .ready,
               helper.request(["op": "gloss", "text": text], timeout: timeout)?["whole"] as? Bool == true {
                return text
            }
            return spacerLock.withLock { taken(text.withCString { hc_spacer_space(spacer, $0) }) }
        }
        guard let helper else { return nil }
        if helper.state != .ready && helper.state != .failed {
            helper.start()
            let deadline = Date().addingTimeInterval(startupWait)
            while helper.state == .starting && Date() < deadline {
                Thread.sleep(forTimeInterval: 0.05)
            }
        }
        guard helper.state == .ready else { helper.start(); return nil }
        return helper.request(["op": "space", "text": text], timeout: timeout)?["text"] as? String
    }

    /// Copy a string of the core and free it.
    private func taken(_ raw: UnsafeMutablePointer<CChar>?) -> String? {
        guard let raw else { return nil }
        defer { hc_string_free(raw) }
        return String(cString: raw)
    }

    /// 설정 창의 띄어쓰기 예문을 `rules`로 띄운다. 엔진을 기다리지 않는다.
    func preview(_ text: String, rules: [String: Any]) -> String? {
        if let spacer {
            let lines = Settings.rulesText(rules)
            return spacerLock.withLock { taken(lines.withCString { r in text.withCString { hc_spacer_preview(spacer, r, $0) } }) }
        }
        guard let helper else { return nil }
        guard helper.state == .ready else { helper.start(); return nil }
        let reply = helper.request(["op": "space", "text": text, "spacing": rules], timeout: timeout)
        return reply?["text"] as? String
    }

    /// 손으로 고친 경계를 확정했을 때: 엔진에 기억할 어절과 단어를 물어 설정에 더한다.
    /// 후보 프로그램이 준비되지 않았으면 아무것도 하지 않는다(타자를 막지 않도록 뒤에서 처리).
    func learn(proposed: String, accepted: String) {
        guard Settings.shared.bool("rememberBoundaries"), let helper, helper.state == .ready else { return }
        DispatchQueue.global(qos: .utility).async {
            guard let reply = helper.request(["op": "learn", "proposed": proposed, "accepted": accepted],
                                             timeout: 2) else { return }
            let cases = reply["cases"] as? [[String: String]] ?? []
            let words = reply["words"] as? [String] ?? []
            DispatchQueue.main.async {
                Settings.shared.learned(cases: cases, words: words)
            }
        }
    }

    /// Engine candidates as (text, source). Romanizations are added by the core.
    func candidates(_ word: String) -> [(String, String)] {
        guard Settings.shared.bool("candidatesEnabled"), let helper, helper.state == .ready else { return [] }
        let reply = helper.request(["op": "candidates", "word": word], timeout: timeout)
        let items = reply?["items"] as? [String] ?? []
        let notes = reply?["notes"] as? [String] ?? []
        return items.enumerated().map { i, text in (text, i < notes.count ? notes[i] : "") }
    }

    // MARK: C callbacks

    fileprivate func spaceForCore(_ text: String) -> UnsafePointer<CChar>? {
        free(lastSpace)
        lastSpace = space(text).flatMap { strdup($0) }
        return UnsafePointer(lastSpace)
    }

    fileprivate func candidatesForCore(_ word: String) -> UnsafePointer<CChar>? {
        free(lastCandidates)
        lastCandidates = strdup(candidates(word).map { "\($0.0)\t\($0.1)" }.joined(separator: "\n"))
        return UnsafePointer(lastCandidates)
    }

    /// Run `body` with a backend whose callbacks reach this hub.
    func withBackend<T>(_ body: (UnsafePointer<hc_backend>) -> T) -> T {
        var backend = hc_backend(
            ctx: Unmanaged.passUnretained(self).toOpaque(),
            space: { ctx, text in
                guard let ctx, let text else { return nil }
                return Unmanaged<EngineHub>.fromOpaque(ctx).takeUnretainedValue().spaceForCore(String(cString: text))
            },
            candidates: { ctx, word in
                guard let ctx, let word else { return nil }
                return Unmanaged<EngineHub>.fromOpaque(ctx).takeUnretainedValue().candidatesForCore(String(cString: word))
            }
        )
        return withUnsafePointer(to: &backend) { body($0) }
    }
}
