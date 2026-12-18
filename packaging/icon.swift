import AppKit
let folder = URL(fileURLWithPath: ".build/LocalDictate.iconset")
try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
for base in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let n = base * scale
        let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: n, pixelsHigh: n,
            bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
            colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
        let transform = NSAffineTransform()
        transform.scale(by: CGFloat(n) / 1024)
        transform.concat()
        let shape = NSBezierPath(roundedRect: NSMakeRect(92, 92, 840, 840), xRadius: 194, yRadius: 194)
        NSGradient(starting: NSColor(srgbRed: 0.05, green: 0.08, blue: 0.15, alpha: 1),
                   ending: NSColor(srgbRed: 0.14, green: 0.24, blue: 0.32, alpha: 1))!.draw(in: shape, angle: 75)
        for (i, v) in [118, 290, 510, 230, 398, 176, 96].enumerated() {
            let rect = NSMakeRect(CGFloat(204 + i*92), CGFloat(512 - v/2), 64, CGFloat(v))
            NSColor(srgbRed: 0.20 + Double(i)*0.05, green: 0.95, blue: 0.85, alpha: 1).setFill()
            NSBezierPath(roundedRect: rect, xRadius: 32, yRadius: 32).fill()
        }
        NSGraphicsContext.restoreGraphicsState()
        let file = "icon_\(base)x\(base)" + (scale == 2 ? "@2x" : "") + ".png"
        try bitmap.representation(using: .png, properties: [:])!.write(to: folder.appendingPathComponent(file))
    }
}
