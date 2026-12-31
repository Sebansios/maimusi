import AppKit
import ImageIO
import UniformTypeIdentifiers

/// README의 후보 창 데모. 창은 앱의 `CandidateView`로 그린다. 문장 칸은 `readme_demo.swift`와 같다.
struct Demo: Decodable {
    struct Step: Decodable { let words: [String]; let word: Int; let selected: Int?; let hold: Double }
    let frames: [[String]], steps: [Step], items: [String], notes: [String]
}

/// 시스템 글꼴만 쓰므로 앱의 글꼴 관리는 필요 없다.
enum CandidateFonts { static func font(family: String, size: CGFloat) -> NSFont? { nil } }

@main struct Render {
    static let width = 900, gap: CGFloat = 8.4, left: CGFloat = 96
    static let font = NSFont.systemFont(ofSize: 28)
    static func color(_ r: Int, _ g: Int, _ b: Int, _ a: CGFloat = 1) -> NSColor {
        NSColor(calibratedRed: CGFloat(r) / 255, green: CGFloat(g) / 255, blue: CGFloat(b) / 255, alpha: a)
    }
    /// 데모의 색에 맞춘 테마. 앱의 세부 설정에서 그대로 만들 수 있다.
    static let theme = CandidateTheme(corner: .square, radius: 0, backdrop: .solid, background: "#0D0F0E", border: "#3D4441",
                                      fontFamily: nil, fontSize: 16, text: "#E9E4D8", secondary: "#7F9A90", selection: .fill,
                                      selectionColor: "#2F4F4A", selectionText: "#F4F1E8",
                                      layout: .horizontal, showNumbers: false, showNotes: false, padding: 7).scaled(1.25)

    static func panel(_ demo: Demo, _ selected: Int) -> NSBitmapImageRep {
        let content = CandidateContent(items: demo.items, notes: demo.notes, selected: selected,
                                       segmentActions: UInt32(HC_SEGMENT_SHRINK | HC_SEGMENT_EXPAND))
        let view = CandidateView(theme: theme, content: content, offscreenDark: true)
        view.layoutSubtreeIfNeeded()
        view.frame = NSRect(origin: .zero, size: view.fittingSize)
        view.layoutSubtreeIfNeeded()
        let rep = bitmap(Int(ceil(view.bounds.width)), Int(ceil(view.bounds.height)))
        view.cacheDisplay(in: view.bounds, to: rep)
        return rep
    }
    static func bitmap(_ w: Int, _ h: Int) -> NSBitmapImageRep {
        NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: w, pixelsHigh: h, bitsPerSample: 8, samplesPerPixel: 4,
                         hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    }

    static func main() throws {
        _ = NSApplication.shared
        let demo = try JSONDecoder().decode(Demo.self, from: Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2])))
        var panels: [Int: NSBitmapImageRep] = [:]
        for case let s? in demo.steps.map(\.selected) where panels[s] == nil { panels[s] = panel(demo, s) }
        let height = 128 + (panels.values.map(\.pixelsHigh).max() ?? 0) + 36
        let base = CGFloat(height - 118)
        var shots: [(CGImage, Double)] = []

        func shot(_ delay: Double, fade: CGFloat = 1, _ body: (inout CGFloat, (String, CGFloat) -> CGFloat) -> Void) {
            let page = bitmap(width, height)
            NSGraphicsContext.saveGraphicsState()
            NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: page)
            color(13, 15, 14).setFill(); NSRect(x: 0, y: 0, width: width, height: height).fill()
            color(61, 68, 65).setStroke()
            let box = NSBezierPath(rect: NSRect(x: 45.5, y: base - 26.5, width: 809, height: 89)); box.lineWidth = 1; box.stroke()
            ("›" as NSString).draw(at: NSPoint(x: 65, y: base), withAttributes: [.font: font, .foregroundColor: color(157, 191, 178, fade)])
            var x = left
            body(&x) { text, x in
                let a: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: color(233, 228, 216, fade)]
                (text as NSString).draw(at: NSPoint(x: x, y: base), withAttributes: a)
                return (text as NSString).size(withAttributes: a).width
            }
            NSGraphicsContext.restoreGraphicsState()
            shots.append((page.cgImage!, delay))
        }

        for (i, f) in demo.frames.enumerated() {
            shot(0.05) { x, draw in
                x += draw(f[0], x)
                let start = x; x += draw(f[1], x)
                if !f[1].isEmpty { color(233, 228, 216).setFill(); NSRect(x: start, y: base - 2, width: x - start, height: 1).fill() }
                if Int(Double(i) * 0.05 / 0.55) % 2 == 0 { color(157, 191, 178).setFill(); NSRect(x: x + 1, y: base, width: 1, height: 29).fill() }
            }
        }
        /// 어절을 벌려 쓴다. word는 고른 어절(굵은 밑줄), 확정하면 -1.
        func line(_ step: Demo.Step, open: CGFloat, delay: Double, fade: CGFloat = 1) {
            shot(delay, fade: fade) { x, draw in
                var anchor = left
                for (i, w) in step.words.enumerated() {
                    if i > 0 { x += gap * open }
                    let start = x; x += draw(w, x)
                    if i == step.word { anchor = start }
                    if step.word >= 0 {
                        color(233, 228, 216, i == step.word ? 1 : 0.4).setFill()
                        NSRect(x: start, y: base - (i == step.word ? 3 : 2), width: x - start, height: i == step.word ? 2 : 1).fill()
                    }
                }
                if let s = step.selected, let p = panels[s] {
                    p.draw(in: NSRect(x: min(anchor.rounded(), 855 - CGFloat(p.pixelsWide)), y: base - 10 - CGFloat(p.pixelsHigh), width: CGFloat(p.pixelsWide), height: CGFloat(p.pixelsHigh)))
                }
            }
        }
        let first = demo.steps[0]
        for k in 0...7 { line(first, open: 1 - pow(1 - CGFloat(k) / 7, 3), delay: k == 0 ? 0.3 : 0.05) }
        for s in demo.steps { line(s, open: 1, delay: s.hold) }
        for k in 1...6 { line(demo.steps.last!, open: 1, delay: 0.05, fade: 1 - CGFloat(k) / 6) }

        let dest = CGImageDestinationCreateWithURL(URL(fileURLWithPath: CommandLine.arguments[1]) as CFURL, UTType.gif.identifier as CFString, shots.count, nil)!
        CGImageDestinationSetProperties(dest, [kCGImagePropertyGIFDictionary: [kCGImagePropertyGIFLoopCount: 0]] as CFDictionary)
        for (image, delay) in shots {
            CGImageDestinationAddImage(dest, image, [kCGImagePropertyGIFDictionary: [kCGImagePropertyGIFDelayTime: delay]] as CFDictionary)
        }
        precondition(CGImageDestinationFinalize(dest))
    }
}
