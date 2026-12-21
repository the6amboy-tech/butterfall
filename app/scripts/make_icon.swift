#!/usr/bin/env swift
// Convert Butterfall's canonical artwork to the macOS icon format.
// Run from the repository root: swift app/scripts/make_icon.swift [output.icns]
import AppKit
import Foundation

let outPath = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "app/Resources/AppIcon.icns"
guard let source = NSImage(contentsOfFile: "assets/butterfall-icon.png") else {
    fputs("missing assets/butterfall-icon.png; run from the repository root\n", stderr)
    exit(1)
}
let fm = FileManager.default
let temp = URL(fileURLWithPath: NSTemporaryDirectory())
    .appendingPathComponent("Butterfall-\(ProcessInfo.processInfo.processIdentifier).iconset")
try fm.createDirectory(at: temp, withIntermediateDirectories: true)
defer { try? fm.removeItem(at: temp) }
for points in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let px = points * scale
        let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px,
                                      bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true,
                                      isPlanar: false, colorSpaceName: .deviceRGB,
                                      bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
        NSGraphicsContext.current?.imageInterpolation = .high
        source.draw(in: NSRect(x: 0, y: 0, width: px, height: px))
        NSGraphicsContext.restoreGraphicsState()
        let name = "icon_\(points)x\(points)\(scale == 2 ? "@2x" : "").png"
        try bitmap.representation(using: .png, properties: [:])!.write(to: temp.appendingPathComponent(name))
    }
}
let output = URL(fileURLWithPath: outPath)
try fm.createDirectory(at: output.deletingLastPathComponent(), withIntermediateDirectories: true)
let process = Process()
process.executableURL = URL(fileURLWithPath: "/usr/bin/iconutil")
process.arguments = ["-c", "icns", temp.path, "-o", output.path]
try process.run()
process.waitUntilExit()
guard process.terminationStatus == 0 else { exit(process.terminationStatus) }
if let preview = ProcessInfo.processInfo.environment["BUTTERFALL_ICON_PREVIEW"], !preview.isEmpty {
    try? fm.removeItem(atPath: preview)
    try fm.copyItem(at: temp.appendingPathComponent("icon_512x512.png"), to: URL(fileURLWithPath: preview))
}
print("wrote \(output.path)")
