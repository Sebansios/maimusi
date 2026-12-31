import Carbon
import Foundation

/// Input-source registration used by the installer scripts.
///   --register   make macOS aware of this bundle (no logout needed)
///   --enable     also add it to the user's input menu
///   --select     switch to it if it is already in the input menu (upgrades)
///   --unregister disable and remove it from the input menu
enum Installer {
    private static var sourceID: String { (Bundle.main.bundleIdentifier ?? "") + ".dubeolsik" }

    private static func sources() -> [TISInputSource] {
        let filter = [kTISPropertyBundleID as String: Bundle.main.bundleIdentifier ?? ""] as CFDictionary
        guard let list = TISCreateInputSourceList(filter, true)?.takeRetainedValue() as? [TISInputSource] else { return [] }
        return list
    }

    private static func id(_ s: TISInputSource) -> String? {
        TISGetInputSourceProperty(s, kTISPropertyInputSourceID)
            .map { Unmanaged<CFString>.fromOpaque($0).takeUnretainedValue() as String }
    }

    private static func enabledSource() -> TISInputSource? {
        let filter = [kTISPropertyInputSourceID as String: sourceID] as CFDictionary
        return (TISCreateInputSourceList(filter, false)?.takeRetainedValue() as? [TISInputSource])?.first
    }

    private static func current() -> String? {
        TISCopyCurrentKeyboardInputSource().flatMap { id($0.takeRetainedValue()) }
    }

    /// Running apps keep their own list of input sources. One that was in front while the installer
    /// replaced this bundle has marked the source as gone and leaves it right after it is selected,
    /// until it hears that the list has changed (as when the user removes the source and adds it again).
    private static func announce() {
        for name in [kTISNotifyEnabledKeyboardInputSourcesChanged as String, "AppleEnabledInputSourcesChangedNotification"] {
            DistributedNotificationCenter.default().postNotificationName(.init(name), object: nil, userInfo: nil,
                                                                         options: [.deliverImmediately, .postToAllSessions])
        }
    }

    /// The entries of the input menu, which macOS shares between processes on a pasteboard; nil when empty.
    private static func menuEntries(_ pasteboard: Pasteboard) -> Data? {
        PasteboardSynchronize(pasteboard)
        var item: PasteboardItemID?
        var data: CFData?
        guard PasteboardGetItemIdentifier(pasteboard, 1, &item) == noErr, let item,
              PasteboardCopyItemFlavorData(pasteboard, item, "AppleInputSourcesInUIOrderFlavor" as CFString, &data) == noErr
        else { return nil }
        return data as Data?
    }

    /// While an upgrade replaces this bundle macOS writes the menu's entries without this source, and
    /// enabling a source that is already enabled does not write them again: the source would stay
    /// enabled but missing from the menu. Entries without it are emptied; the next reader rebuilds them.
    static func refreshMenu() {
        announce()
        var pasteboard: Pasteboard?
        guard enabledSource() != nil,
              PasteboardCreate("AppleInputSourcesInUIOrderPasteboard" as CFString, &pasteboard) == noErr, let pasteboard
        else { return }
        let bundleID = Data((Bundle.main.bundleIdentifier ?? "").utf8)
        for turn in 0..<10 {
            RunLoop.current.run(until: Date().addingTimeInterval(0.2))
            guard let entries = menuEntries(pasteboard), entries.range(of: bundleID) == nil else {
                if turn > 0 { print("input menu refreshed") }
                return
            }
            PasteboardClear(pasteboard)
            announce()
        }
        print("input menu not refreshed")
    }

    static func run(_ args: [String]) -> Int32 {
        if args.contains("--register") || args.contains("--enable") {
            let status = TISRegisterInputSource(Bundle.main.bundleURL as CFURL)
            if status != noErr {
                print("register failed: \(status)")
                return 1
            }
        }
        if args.contains("--enable") {
            for s in sources() where id(s) == sourceID {
                TISEnableInputSource(s)
            }
            refreshMenu()
        }
        if args.contains("--select") {
            // Right after its bundle was replaced the source can be missing for a moment, and
            // the app in front can still switch back: done when it stays selected.
            var stayed = 0
            for _ in 0..<20 {
                if current() == sourceID {
                    stayed += 1
                    if stayed == 3 { return 0 }
                } else {
                    stayed = 0
                    if let s = enabledSource() { TISSelectInputSource(s) }
                }
                RunLoop.current.run(until: Date().addingTimeInterval(0.2))
            }
            print("select failed")
            return 1
        }
        if args.contains("--unregister") {
            for s in sources() {
                TISDisableInputSource(s)
            }
        }
        return 0
    }
}
