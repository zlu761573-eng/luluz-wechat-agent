#!/usr/bin/env swift
// 本地图片文字识别（macOS Vision）。用法：swift tools/image_ocr.swift <图片路径>
import Foundation
import Vision
import AppKit

if CommandLine.arguments.count < 2 {
    fputs("usage: image_ocr.swift <image-file>\n", stderr)
    exit(2)
}
let path = CommandLine.arguments[1]
let url = URL(fileURLWithPath: path)
guard let image = NSImage(contentsOf: url), let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
    fputs("cannot load image: \(path)\n", stderr)
    exit(3)
}
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.recognitionLanguages = ["zh-Hans", "en-US"]
request.usesLanguageCorrection = true
let handler = VNImageRequestHandler(cgImage: cg, options: [:])
do {
    try handler.perform([request])
} catch {
    fputs("vision failed: \(error)\n", stderr)
    exit(4)
}
for obs in (request.results ?? []) {
    if let top = obs.topCandidates(1).first {
        print(top.string)
    }
}
