import Foundation
import CoreGraphics
import Vision

// Scanned county exhibit. Export only page counts and public candidate ID hits.
let data = FileHandle.standardInput.readDataToEndOfFile()
let pdf = CGPDFDocument(CGDataProvider(data: data as CFData)!)!
let ids = Array(CommandLine.arguments.dropFirst())
var checked = 0
var hits = [Int]()
var readable = 0
for i in 1...pdf.numberOfPages {
    autoreleasepool {
        guard let p = pdf.page(at: i) else {return}
        let b = p.getBoxRect(.mediaBox)
        let scale = 2000 / max(b.width,b.height)
        let size = CGRect(x:0,y:0,width:b.width * scale,height:b.height * scale)
        guard let ctx = CGContext(data:nil,width:Int(size.width),height:Int(size.height),bitsPerComponent:8,bytesPerRow:0,space:CGColorSpaceCreateDeviceGray(),bitmapInfo:CGImageAlphaInfo.none.rawValue) else {return}
        ctx.setFillColor(gray:1,alpha:1)
        ctx.fill(size)
        ctx.concatenate(p.getDrawingTransform(.mediaBox, rect:size,rotate:0,preserveAspectRatio:true))
        ctx.drawPDFPage(p)
        let req = VNRecognizeTextRequest()
        req.recognitionLevel = .fast
        req.usesLanguageCorrection = false
        guard let image = ctx.makeImage() else {return}
        do {
            try VNImageRequestHandler(cgImage:image).perform([req])
            let s = (req.results ?? []).compactMap{$0.topCandidates(1).first?.string}.joined().uppercased().filter{$0.isLetter || $0.isNumber}
            checked += 1
            if s.count > 50 {readable += 1}
            if ids.contains(where:{s.contains($0.replacingOccurrences(of:"-",with:""))}) {hits.append(i)}
        } catch {return}
    }
}
print("{\"checked\":\(checked),\"pages_with_text\":\(readable),\"possible_hit_pages\":\(hits)}")
