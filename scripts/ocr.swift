import Cocoa
import Foundation
import Vision

// laya-ocr <image>                 -> recognised text, one line per row
// laya-ocr <image> --find <phrase> -> JSON: every whole-word hit, centre as 0...1 from top-left
var args = Array(CommandLine.arguments.dropFirst())
var phrase: String?
if let i = args.firstIndex(of: "--find"), i + 1 < args.count {
    phrase = args[i + 1]
    args.removeSubrange(i...(i + 1))
}
guard let imagePath = args.first else {
    fputs("Usage: laya-ocr <image_path> [--find <phrase>]\n", stderr)
    exit(1)
}

guard let image = NSImage(contentsOfFile: imagePath),
      let tiffData = image.tiffRepresentation,
      let bitmap = NSBitmapImageRep(data: tiffData),
      let cgImage = bitmap.cgImage else {
    fputs("Error: Could not load image at \(imagePath)\n", stderr)
    exit(2)
}

let request = VNRecognizeTextRequest()
// Clicking has to feel instant: on Intel Macs `.accurate` takes about a minute per screen,
// `.fast` on the CPU under a second.
request.recognitionLevel = phrase == nil ? .accurate : .fast
request.usesLanguageCorrection = phrase == nil
request.usesCPUOnly = phrase != nil

// `.fast` misreads menu-sized text at 1x; doubling the pixels fixes most of it.
var target = cgImage
if phrase != nil, cgImage.width <= 2560,
   let ctx = CGContext(data: nil, width: cgImage.width * 2, height: cgImage.height * 2, bitsPerComponent: 8,
                       bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                       bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) {
    ctx.interpolationQuality = .high
    ctx.draw(cgImage, in: CGRect(x: 0, y: 0, width: ctx.width, height: ctx.height))
    target = ctx.makeImage() ?? cgImage
}
let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
do {
    try handler.perform([request])
} catch {
    fputs("Failed to perform OCR: \(error)\n", stderr)
    exit(3)
}

let lines = (request.results ?? []).compactMap { $0.topCandidates(1).first }

guard let phrase else {
    print(lines.map(\.string).joined(separator: "\n"))
    exit(0)
}

let pattern = "(?<![\\p{L}\\p{N}])" + NSRegularExpression.escapedPattern(for: phrase) + "(?![\\p{L}\\p{N}])"
var hits: [[String: Any]] = []
for candidate in lines {
    let text = candidate.string
    var from = text.startIndex
    while let range = text.range(of: pattern, options: [.regularExpression, .caseInsensitive], range: from..<text.endIndex) {
        if let box = try? candidate.boundingBox(for: range) {
            // Vision's origin is bottom-left.
            let r = box.boundingBox
            hits.append(["line": text, "x": r.midX, "y": 1 - r.midY])
        }
        from = range.upperBound
    }
}
let data = try JSONSerialization.data(withJSONObject: hits)
print(String(data: data, encoding: .utf8)!)
