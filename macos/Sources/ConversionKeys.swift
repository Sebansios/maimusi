import Carbon
import Cocoa

/// 변환 중에만 ↑↓←→, ⇧←⇧→, Esc를 앱보다 먼저 받는다.
///
/// 입력기는 앱이 넘겨주는 키만 받는데, 화살표와 Esc를 넘기지 않고 제 목록을 움직이거나 창을 닫는 앱이 있다
/// (Alfred는 애플 입력기의 후보 창이 떠 있을 때만 양보한다). 시스템 단축키는 앱보다 앞서고, 손쉬운 사용이나
/// 입력 모니터링 권한 없이 등록한 이 키들만 알려 준다. 다른 키는 전처럼 앱을 거쳐 `handle`로 온다.
final class ConversionKeys {
    static let shared = ConversionKeys()

    /// (가상 키, Carbon 보조 키, 코어의 키, 누르고 있으면 되풀이하는가)
    static let keys: [(code: UInt16, modifiers: Int, core: Int, repeats: Bool)] = [
        (KeyMapping.down, 0, HC_KEY_DOWN, true),
        (KeyMapping.up, 0, HC_KEY_UP, true),
        (KeyMapping.left, 0, HC_KEY_LEFT, true),
        (KeyMapping.right, 0, HC_KEY_RIGHT, true),
        (KeyMapping.left, shiftKey, HC_KEY_SHRINK_SEGMENT, true),
        (KeyMapping.right, shiftKey, HC_KEY_EXPAND_SEGMENT, true),
        (KeyMapping.escape, 0, HC_KEY_ESCAPE, false),
    ]
    /// 확정도 취소도 하지 않고 두면 이만큼 뒤에 놓는다. 다음 키를 치면 다시 잡는다.
    private static let idleLimit: TimeInterval = 30
    private static let signature: OSType = 0x4D4D_5355 // MMSU

    private weak var owner: InputController?
    private var refs: [EventHotKeyRef] = []
    private var handlerInstalled = false
    private var repeating: Timer?
    private var idle: Timer?

    private init() {
        // 입력하던 앱이 끝내기를 알리지 않아도 다른 앱의 화살표를 붙들지 않는다.
        for name in [NSWorkspace.didActivateApplicationNotification, NSWorkspace.sessionDidResignActiveNotification] {
            NSWorkspace.shared.notificationCenter.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                self?.release()
            }
        }
    }

    /// `controller`가 변환 중이다. 이미 잡고 있으면 시간만 새로 잰다.
    func hold(for controller: InputController) {
        owner = controller
        idle?.invalidate()
        idle = Timer.scheduledTimer(withTimeInterval: Self.idleLimit, repeats: false) { [weak self] _ in self?.release() }
        guard refs.isEmpty else { return }
        installHandler()
        for (i, key) in Self.keys.enumerated() {
            var ref: EventHotKeyRef?
            let id = EventHotKeyID(signature: Self.signature, id: UInt32(i))
            // 실패하면(다른 앱이 독점) 그 키는 전처럼 앱을 거쳐 온다.
            if RegisterEventHotKey(UInt32(key.code), UInt32(key.modifiers), id, GetEventDispatcherTarget(), 0, &ref) == noErr, let ref {
                refs.append(ref)
            }
        }
    }

    func release() {
        repeating?.invalidate()
        repeating = nil
        idle?.invalidate()
        idle = nil
        refs.forEach { UnregisterEventHotKey($0) }
        refs = []
        owner = nil
    }

    /// 그 컨트롤러의 변환이 끝났다. 다른 입력란이 이미 넘겨받았으면 두고 본다.
    func release(_ controller: InputController) {
        if owner == nil || owner === controller { release() }
    }

    private func installHandler() {
        guard !handlerInstalled else { return }
        handlerInstalled = true
        var events = [kEventHotKeyPressed, kEventHotKeyReleased].map {
            EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32($0))
        }
        InstallEventHandler(GetEventDispatcherTarget(), { _, event, _ in
            var id = EventHotKeyID()
            guard GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                                    MemoryLayout<EventHotKeyID>.size, nil, &id) == noErr,
                  id.signature == ConversionKeys.signature, Int(id.id) < ConversionKeys.keys.count
            else { return OSStatus(eventNotHandledErr) }
            ConversionKeys.shared.received(Int(id.id), pressed: GetEventKind(event) == UInt32(kEventHotKeyPressed))
            return noErr
        }, events.count, &events, nil, nil)
    }

    private func received(_ index: Int, pressed: Bool) {
        repeating?.invalidate()
        repeating = nil
        guard pressed else { return }
        guard press(index), Self.keys[index].repeats else { return }
        // 시스템 단축키는 누르고 있어도 한 번만 온다. 사용자가 정한 키 반복 빠르기로 되풀이한다.
        repeating = Timer.scheduledTimer(withTimeInterval: NSEvent.keyRepeatDelay, repeats: false) { [weak self] _ in
            self?.repeating = Timer.scheduledTimer(withTimeInterval: max(NSEvent.keyRepeatInterval, 0.02), repeats: true) { [weak self] timer in
                if self?.press(index) != true { timer.invalidate() }
            }
        }
    }

    /// 변환 중인 입력란에 키를 보낸다. 변환이 이미 끝났으면 단축키를 놓는다.
    private func press(_ index: Int) -> Bool {
        guard let owner, owner.conversionKey(UInt32(Self.keys[index].core)) else {
            release()
            return false
        }
        return true
    }
}
