// clang -isysroot /Library/Developer/CommandLineTools/SDKs/MacOSX15.sdk -fobjc-arc -framework Foundation -framework CoreGraphics -framework Vision scripts/snowrecon_minutes97.m -o /tmp/sgocr97
// Count terms in scanned public minutes. No document text leaves the process.
#import <Foundation/Foundation.h>
#import <Vision/Vision.h>
#import <CoreGraphics/CoreGraphics.h>
int main(void) {
  @autoreleasepool {
    NSData *data = NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile;
    CGDataProviderRef source = CGDataProviderCreateWithCFData((__bridge CFDataRef)data);
    CGPDFDocumentRef doc = CGPDFDocumentCreateWithProvider(source);
    if (!doc) return 1;
    NSArray *patterns = @[@"swamp\\s*(cr|ck)",@"(hwy|highway|us)\\s*191",@"plow|snow removal",@"petition|abandon|maintenance"];
    int hits[5] = {};
    for (int i=1; i<=CGPDFDocumentGetNumberOfPages(doc); i++) @autoreleasepool {
      CGPDFPageRef page = CGPDFDocumentGetPage(doc,i);
      CGRect bounds = CGPDFPageGetBoxRect(page,kCGPDFMediaBox);
      CGColorSpaceRef color = CGColorSpaceCreateDeviceGray();
      CGContextRef c = CGBitmapContextCreate(NULL,bounds.size.width*2,bounds.size.height*2,8,0,color,(CGBitmapInfo)kCGImageAlphaNone);
      CGContextScaleCTM(c,2,2);
      CGContextSetGrayFillColor(c,1,1);
      CGContextFillRect(c,bounds);
      CGContextDrawPDFPage(c,page);
      CGImageRef img = CGBitmapContextCreateImage(c);
      VNRecognizeTextRequest *req = [VNRecognizeTextRequest new];
      req.recognitionLevel = VNRequestTextRecognitionLevelFast;
      VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithCGImage:img options:@{}];
      if (![handler performRequests:@[req] error:nil]) return 2;
      NSMutableString *text = [NSMutableString string];
      for (VNRecognizedTextObservation *x in req.results) [text appendFormat:@" %@",[x topCandidates:1].firstObject.string.lowercaseString];
      for (int j=0; j<4; j++) hits[j] += [[NSRegularExpression regularExpressionWithPattern:patterns[j] options:0 error:nil] numberOfMatchesInString:text options:0 range:NSMakeRange(0,text.length)];
      NSRange ref = [text rangeOfString:@"swamp"];
      if (ref.location != NSNotFound) {
        NSUInteger start = ref.location > 200 ? ref.location-200 : 0;
        NSString *context = [text substringWithRange:NSMakeRange(start, MIN(text.length-start,400))];
        NSRegularExpression *terms=[NSRegularExpression regularExpressionWithPattern:@"\\b(swamp|creek|road|rd|bridge|public|private|access|gate|snow|plow|easement|maintain|winter|fence|county|crossing|closure|work|repair|gravel|discussed|culvert|abandon|petition|driveway|subdivision|flood|update|ditch|funding|cattle|guard|water|sign|rights|forest|service|permit|project|improvements|construction|trail|cleaning|damage|right|way|survey|route|traffic|speed|intersection|drainage|logging|school|bus|turnaround)\\b" options:0 error:nil];
        fprintf(stderr,"Page %d ",i);
        for (NSTextCheckingResult *match in [terms matchesInString:context options:0 range:NSMakeRange(0,context.length)]) fprintf(stderr,"%s ",[context substringWithRange:match.range].UTF8String);
        fprintf(stderr,"\n");
      }
      hits[4] += text.length;
      CGImageRelease(img); CGContextRelease(c); CGColorSpaceRelease(color);
    }
    CGPDFDocumentRelease(doc); CGDataProviderRelease(source);
    printf("[%d,%d,%d,%d,%d]\n",hits[0],hits[1],hits[2],hits[3],hits[4]);
  }
}
