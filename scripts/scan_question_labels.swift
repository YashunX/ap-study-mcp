// macOS-only catalog authoring helper. Runtime MCP does not require Swift/OCR.
import Foundation
import CoreGraphics
import Vision
import CryptoKit

struct Line: Codable {
    let text: String
    let x: Double
    let y: Double
    let width: Double
    let height: Double
    let confidence: Float
}
struct PageResult: Codable { let page: Int; let lines: [Line] }
struct ScanResult: Codable { let source_sha256: String; let pages: [PageResult] }

func scan(_ url: URL) throws -> [PageResult] {
    guard let doc = CGPDFDocument(url as CFURL) else {
        throw NSError(domain: "PDF", code: 1)
    }
    var result: [PageResult] = []
    let selected = ProcessInfo.processInfo.environment["AP_OCR_PAGES"].map {
        Set($0.split(separator: ",").compactMap { Int($0) })
    }
    for n in 1...doc.numberOfPages {
        if let selected = selected, !selected.contains(n) { continue }
        let page = doc.page(at: n)!
        let rect = page.getBoxRect(.mediaBox)
        let scale: CGFloat = 2
        let sideways = abs(page.rotationAngle) % 180 == 90
        let drawWidth = sideways ? rect.height : rect.width
        let drawHeight = sideways ? rect.width : rect.height
        let w = Int(drawWidth * scale), h = Int(drawHeight * scale)
        let context = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8,
                                bytesPerRow: w * 4, space: CGColorSpaceCreateDeviceRGB(),
                                bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        context.setFillColor(CGColor(gray: 1, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: w, height: h))
        context.scaleBy(x: scale, y: scale)
        context.concatenate(page.getDrawingTransform(.mediaBox,
            rect: CGRect(x: 0, y: 0, width: drawWidth, height: drawHeight),
            rotate: 0, preserveAspectRatio: true))
        context.drawPDFPage(page)
        let image = context.makeImage()!
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["ja-JP", "en-US"]
        request.usesLanguageCorrection = false
        // Question headings sit in the left margin; OCR just this strip.
        let width = ProcessInfo.processInfo.environment["AP_OCR_FULL"] == "1" ? 1.0 : 0.30
        request.regionOfInterest = CGRect(x: 0, y: 0, width: width, height: 1)
        try VNImageRequestHandler(cgImage: image).perform([request])
        let lines = (request.results ?? []).compactMap { obs -> Line? in
            guard let candidate = obs.topCandidates(1).first else { return nil }
            let box = obs.boundingBox
            return Line(text: candidate.string.precomposedStringWithCompatibilityMapping,
                        x: box.origin.x, y: box.origin.y, width: box.width,
                        height: box.height, confidence: candidate.confidence)
        }
        result.append(PageResult(page: n, lines: lines))
    }
    return result
}

// Usage: scan-question-labels OUTPUT_DIRECTORY PDF...
let args = CommandLine.arguments
if args.count < 3 { fputs("Usage: scan-question-labels OUTPUT_DIRECTORY PDF...\n", stderr); exit(2) }
let output = URL(fileURLWithPath: args[1], isDirectory: true)
try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)
let encoder = JSONEncoder()
encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
for name in args.dropFirst(2) {
    let input = URL(fileURLWithPath: name)
    let target = output.appendingPathComponent(input.deletingPathExtension().lastPathComponent + ".json")
    if FileManager.default.fileExists(atPath: target.path) { continue }
    let sourceHash = SHA256.hash(data: try Data(contentsOf: input)).map { String(format: "%02x", $0) }.joined()
    let pages = try scan(input)
    let result = ScanResult(source_sha256: sourceHash, pages: pages)
    try encoder.encode(result).write(to: target, options: .atomic)
    print("Scanned \(input.lastPathComponent): \(pages.count) pages")
    fflush(stdout)
}
