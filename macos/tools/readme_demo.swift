import AppKit
import Foundation
import ImageIO
import UniformTypeIdentifiers

struct Demo: Decodable { let text: String; let frames: [[String]] }
let data = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
let demo = try JSONDecoder().decode(Demo.self, from: data)
let width = 900, height = 200, fps = 20
let typingDuration = Double(demo.frames.count) * 0.045
let total = typingDuration + 0.420 + 2.4 + 0.32
let count = Int(ceil(total * Double(fps)))
let dest = CGImageDestinationCreateWithURL(URL(fileURLWithPath: CommandLine.arguments[1]) as CFURL, UTType.gif.identifier as CFString, count, nil)!
CGImageDestinationSetProperties(dest, [kCGImagePropertyGIFDictionary: [kCGImagePropertyGIFLoopCount: 0]] as CFDictionary)
func color(_ r: Int, _ g: Int, _ b: Int, _ a: CGFloat = 1) -> NSColor { NSColor(calibratedRed: CGFloat(r)/255, green: CGFloat(g)/255, blue: CGFloat(b)/255, alpha: a) }
let font = NSFont.systemFont(ofSize: 28)
func draw(_ text: String, _ x: CGFloat, _ y: CGFloat, _ alpha: CGFloat = 1) -> CGFloat {
    let attr: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: color(233,228,216,alpha)]
    (text as NSString).draw(at: NSPoint(x:x,y:y), withAttributes:attr)
    return (text as NSString).size(withAttributes:attr).width
}
for frame in 0..<count {
    let t = Double(frame) / Double(fps)
    let bitmap = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:width,pixelsHigh:height,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
    NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep:bitmap)
    color(13,15,14).setFill(); NSRect(x:0,y:0,width:width,height:height).fill()
    color(61,68,65).setStroke(); let box = NSBezierPath(rect:NSRect(x:45.5,y:55.5,width:809,height:89)); box.lineWidth = 1; box.stroke()
    let fade = CGFloat(max(0, min(1, (total - t) / 0.32)))
    let promptAttr: [NSAttributedString.Key: Any] = [.font:font,.foregroundColor:color(157,191,178,fade)]
    ("›" as NSString).draw(at:NSPoint(x:65,y:82),withAttributes:promptAttr)
    var x: CGFloat = 96
    if t < typingDuration {
        let index = min(demo.frames.count - 1, Int(t / 0.045))
        let f = demo.frames[index]; x += draw(f[0],x,82,fade)
        let start = x; x += draw(f[1],x,82,fade)
        if !f[1].isEmpty { color(233,228,216,fade).setFill(); NSRect(x:start,y:80,width:x-start,height:1).fill() }
        if Int(t / 0.55) % 2 == 0 { color(157,191,178,fade).setFill(); NSRect(x:x+1,y:82,width:1,height:29).fill() }
    } else {
        let progress = CGFloat(max(0,min(1,(t - typingDuration - 0.420) / 0.35)))
        // Smooth width expansion approximates the website cubic-bezier transition.
        let easing = 1 - pow(1-progress, 3)
        for part in demo.text.components(separatedBy:" ") {
            if x > 96 { x += 8.4 * easing }
            x += draw(part,x,82,fade)
        }
    }
    NSGraphicsContext.restoreGraphicsState()
    CGImageDestinationAddImage(dest,bitmap.cgImage!,[kCGImagePropertyGIFDictionary:[kCGImagePropertyGIFDelayTime:1.0/Double(fps)]] as CFDictionary)
}
precondition(CGImageDestinationFinalize(dest))
