#pragma once
#import <Foundation/Foundation.h>
#include <notify.h>

// The App Store may not be allowed to read the preferences file. SpringBoard
// mirrors only the visibility bit per bundle, never the app's version or title.
static NSString *const ELPolicyPath = @"/private/var/tmp/dev.px86.encorelite.updates.plist";
#define EL_POLICY_CHANGED "dev.px86.encorelite.updateSelection"
static inline NSDictionary *ELSnapshot(void) {
    NSDictionary *states = [NSDictionary dictionaryWithContentsOfFile:ELPolicyPath];
    return states.count <= 2048 ? states : nil;
}
static inline BOOL ELValidID(id bid) {
    return [bid isKindOfClass:NSString.class] && [bid length] && [bid length] <= 255;
}
static inline NSString *ELChannel(NSString *bid) {
    return [@"dev.px86.encorelite.hidden." stringByAppendingString:bid];
}
