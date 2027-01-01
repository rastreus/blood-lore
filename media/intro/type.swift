// The faces, side by side, as the film sets them. Writes two sheets into the folder it is given:
//   type-compare.png      version 1's face and this version's on the same words
//   type-candidates.png   every serif of this Mac that was in the running
// swift media/intro/type.swift build/intro
import AppKit
import CoreText

let words = ["LORE?", "PROVENANCE.", "GIT", "BLOOD-LORE?", "VERSIONS"]
let out = CommandLine.arguments[1]
let ground = CGColor(srgbRed: 14 / 255, green: 14 / 255, blue: 14 / 255, alpha: 1)
let cream = CGColor(srgbRed: 243 / 255, green: 239 / 255, blue: 232 / 255, alpha: 1)
let red = CGColor(srgbRed: 220 / 255, green: 31 / 255, blue: 58 / 255, alpha: 1)

struct Cut { var face: String; var note: String; var squeeze = 0.66; var tracking = 0.012; var weight = 0.018 }

func line(_ s: String, _ font: CTFont, _ ink: CGColor, _ kern: Double = 0) -> CTLine {
    CTLineCreateWithAttributedString(NSAttributedString(string: s, attributes: [.font: font, .foregroundColor: ink, .kern: kern]))
}

/// One word with its capitals `cap` high and its left edge and baseline at (x, y). Returns its width.
func set(_ ctx: CGContext, _ s: String, _ c: Cut, cap: Double, x: Double, y: Double, ink: CGColor) -> Double {
    let unit = CTFontCreateWithName(c.face as CFString, 1000, nil)
    precondition(CTFontCopyPostScriptName(unit) as String == c.face, "\(c.face) is not installed")
    let em = cap * 1000 / CTFontGetCapHeight(unit)
    let l = line(s, CTFontCreateWithName(c.face as CFString, em, nil), ink, c.tracking * em)
    let box = CTLineGetBoundsWithOptions(l, .useGlyphPathBounds)
    for i in 0..<7 {
        ctx.saveGState()
        ctx.translateBy(x: x + c.weight * cap * Double(i) / 6, y: y)
        ctx.scaleBy(x: c.squeeze, y: 1)
        ctx.textPosition = CGPoint(x: -box.minX, y: 0)
        CTLineDraw(l, ctx)
        ctx.restoreGState()
        if c.weight == 0 { break }
    }
    return box.width * c.squeeze + c.weight * cap
}

func sheet(_ name: String, _ w: Int, _ h: Int, _ draw: (CGContext) -> Void) {
    let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    ctx.setFillColor(ground)
    ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
    draw(ctx)
    let to = CGImageDestinationCreateWithURL(URL(fileURLWithPath: "\(out)/\(name)") as CFURL, "public.png" as CFString, 1, nil)!
    CGImageDestinationAddImage(to, ctx.makeImage()!, nil)
    precondition(CGImageDestinationFinalize(to))
}

let label = CTFontCreateWithName("HelveticaNeue-CondensedBold" as CFString, 30, nil)
let before = Cut(face: "BodoniSvtyTwoITCTT-Bold", note: "v1: Bodoni 72 Bold", tracking: 0, weight: 0)
let after = Cut(face: "HiraMinProN-W6", note: "v2: Hiragino Mincho ProN W6")

sheet("type-compare.png", 3200, 2200) { ctx in
    for (k, c) in [before, after].enumerated() {
        let x = 60 + Double(k) * 1600
        ctx.textPosition = CGPoint(x: x, y: 2130)
        CTLineDraw(line(c.note, label, cream), ctx)
        for (i, w) in words.enumerated() {
            _ = set(ctx, w, c, cap: [420, 205, 380, 205, 250][i], x: x, y: [1660, 1390, 950, 690, 380][i], ink: i == 0 || i == 1 ? red : cream)
        }
        // The R alone, unsqueezed.
        ctx.textPosition = CGPoint(x: x, y: 290)
        let plain = Cut(face: c.face, note: "", squeeze: 1, tracking: 0, weight: 0)
        _ = set(ctx, "R", plain, cap: 260, x: x, y: 50, ink: cream)
        ctx.textPosition = CGPoint(x: x + 330, y: 50)
        CTLineDraw(line("The R as drawn, before the squeeze", label, cream), ctx)
    }
}

let running = ["BodoniSvtyTwoITCTT-Bold", "HiraMinProN-W6", "HiraMinProN-W3", "STSongti-SC-Black", "STSongti-SC-Bold", "TimesNewRomanPS-BoldMT"]
sheet("type-candidates.png", 3900, 300 * running.count) { ctx in
    for (i, f) in running.enumerated() {
        let y = Double(300 * (running.count - 1 - i))
        ctx.textPosition = CGPoint(x: 40, y: y + 18)
        CTLineDraw(line(f, label, cream), ctx)
        var x = 40.0
        for w in words { x += set(ctx, w, Cut(face: f, note: "", tracking: 0, weight: 0), cap: 190, x: x, y: y + 75, ink: cream) + 60 }
    }
}
