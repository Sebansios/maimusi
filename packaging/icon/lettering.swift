// 설치 화면에 얹는 흰 글자 그림을 만든다. 구입한 글꼴은 저장소에 넣지 않고 그림만 둔다.
// swift lettering.swift <글꼴 파일> <글자> <자간(글자 크기 대비)> <출력.png>
import AppKit
import CoreText

let a = CommandLine.arguments
let size: CGFloat = 240
let descriptor = (CTFontManagerCreateFontDescriptorsFromURL(URL(fileURLWithPath: a[1]) as CFURL) as! [CTFontDescriptor])[0]
let font = CTFontCreateWithFontDescriptor(descriptor, size, nil)
let line = CTLineCreateWithAttributedString(NSAttributedString(string: a[2], attributes: [
    .font: font, .kern: size * CGFloat(Double(a[3])!), .foregroundColor: NSColor.white,
]))
for run in CTLineGetGlyphRuns(line) as! [CTRun] {
    let used = (CTRunGetAttributes(run) as NSDictionary)[kCTFontAttributeName] as! CTFont
    precondition(CTFontCopyPostScriptName(used) == CTFontCopyPostScriptName(font), "글꼴에 없는 글자")
}
let ink = CTLineGetBoundsWithOptions(line, .useGlyphPathBounds)
let context = CGContext(data: nil, width: Int(ceil(ink.width)) + 4, height: Int(ceil(ink.height)) + 4, bitsPerComponent: 8,
                        bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
context.textPosition = CGPoint(x: 2 - ink.minX, y: 2 - ink.minY)
CTLineDraw(line, context)
try NSBitmapImageRep(cgImage: context.makeImage()!).representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: a[4]))
