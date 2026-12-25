import AppKit
import Foundation
let folder=URL(fileURLWithPath:CommandLine.arguments[1])
for size in [16,32,128,256,512] {
 for factor in [1,2] {
    let px=size*factor
    let bitmap=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:px,pixelsHigh:px,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
    let context=NSGraphicsContext(bitmapImageRep:bitmap)!
    NSGraphicsContext.current=context
    context.cgContext.scaleBy(x:CGFloat(px)/1024,y:CGFloat(px)/1024)
    NSColor(srgbRed:0.085,green:0.12,blue:0.19,alpha:1).setFill()
    NSBezierPath(roundedRect:NSRect(x:64,y:64,width:896,height:896),xRadius:205,yRadius:205).fill()
    for (i,h) in [160,350,552,260,448,308,154].enumerated(){
      (i<3 ? NSColor(srgbRed:0.32,green:0.64,blue:1,alpha:1) : NSColor(srgbRed:0.40,green:0.94,blue:0.78,alpha:1)).setFill()
      let x=Int(512-31)+(i-3)*94
      NSBezierPath(roundedRect:NSRect(x:x,y:512-h/2,width:62,height:h),xRadius:31,yRadius:31).fill()
    }
    context.flushGraphics()
    let name="icon_\(size)x\(size)"+(factor==2 ? "@2x" : "")+".png"
    try bitmap.representation(using:.png,properties:[:])!.write(to:folder.appendingPathComponent(name))
 }
}
