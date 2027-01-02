#!/usr/bin/env python3
"""The control app's list of apps that can be updated: NewerVersions itself (tweak/app/EncoreLite.m), with a made-up daemon and App Store.

Each app here was missing from the list in 0.6.12, or must not be in it (American and SIXT, reported on 1 January 2027).
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / 'app/EncoreLite.m'
START = r'''
#import <Foundation/Foundation.h>
#include <assert.h>
#include <dlfcn.h>
#include <objc/message.h>
#define EL(key) key
static NSString *folder; static NSArray *patched, *held; static BOOL off;
static NSString *text(id value) { return [value isKindOfClass:NSString.class] ? value : @""; }
static NSString *stateFile(NSString *name) { return [folder stringByAppendingPathComponent:name]; }
static BOOL reportsNewer(void) { return !off; }
static NSArray<NSString *> *ELPatchedApps(void) { return patched; }
static NSArray<NSString *> *ELOfferedApps(void) { return [patched filteredArrayUsingPredicate:[NSPredicate predicateWithFormat:@"NOT SELF IN %@", held ?: @[]]]; }
@interface UIDevice : NSObject
@property (class, readonly) UIDevice *currentDevice;
@property (readonly) NSString *systemVersion;
@end
@implementation UIDevice
+ (UIDevice *)currentDevice { static UIDevice *one; if (!one) one = [self new]; return one; }
- (NSString *)systemVersion { return @"17.2.1"; }
@end
@interface Update : NSObject
@property NSDictionary *rawUpdateDictionary;
@end
@implementation Update
@end
static NSArray *known;              // updates of the daemon
@interface ASDSoftwareUpdatesStore : NSObject
@end
@implementation ASDSoftwareUpdatesStore
- (void)reloadFromServerWithCompletionBlock:(void (^)(const void *, const void *))block { block(NULL, NULL); }
- (void)getUpdatesWithCompletionBlock:(void (^)(NSArray *, const void *))block { block(known, NULL); }
@end
static NSDictionary *store; static NSMutableSet *asked; static BOOL broken;        // number: version and iOS; what was asked for, with the country
@interface Store : NSURLProtocol
@end
@implementation Store
+ (BOOL)canInitWithRequest:(NSURLRequest *)request { return [request.URL.host isEqual:@"itunes.apple.com"]; }
+ (NSURLRequest *)canonicalRequestForRequest:(NSURLRequest *)request { return request; }
- (void)stopLoading {}
- (void)startLoading {
    NSURLComponents *url = [NSURLComponents componentsWithURL:self.request.URL resolvingAgainstBaseURL:NO]; NSMutableDictionary *query = [NSMutableDictionary dictionary];
    for (NSURLQueryItem *item in url.queryItems) query[item.name] = item.value;
    NSMutableArray *results = [NSMutableArray array];
    for (NSString *track in [query[@"id"] componentsSeparatedByString:@","]) {
        @synchronized (asked) { [asked addObject:[NSString stringWithFormat:@"%@ %@", track, [self.request valueForHTTPHeaderField:@"X-Apple-Store-Front"] ?: query[@"country"]]]; }
        if (store[track]) [results addObject:@{@"trackId": @(track.longLongValue), @"trackName": [@"App " stringByAppendingString:track], @"version": store[track][0], @"minimumOsVersion": store[track][1]}];
    }
    NSData *data = broken ? [NSData data] : [NSJSONSerialization dataWithJSONObject:@{@"results": results} options:0 error:nil];
    [self.client URLProtocol:self didReceiveResponse:[[NSHTTPURLResponse alloc] initWithURL:self.request.URL statusCode:200 HTTPVersion:nil headerFields:nil] cacheStoragePolicy:NSURLCacheStorageNotAllowed];
    [self.client URLProtocol:self didLoadData:data]; [self.client URLProtocolDidFinishLoading:self];
}
@end
'''
END = r'''
static NSArray *ids(NSArray *apps) { return [[apps valueForKey:@"id"] sortedArrayUsingSelector:@selector(compare:)]; }
static void load(void) {
    asked = [NSMutableSet set]; [NewerVersions.shared load:YES];
    for (int i = 0; i < 400 && NewerVersions.shared.loading; i++) [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.02]];
    assert(!NewerVersions.shared.loading);
}
int main(int argc, char **argv) { @autoreleasepool {
    folder = @(argv[1]); [NSURLProtocol registerClass:Store.class]; NewerVersions *list = NewerVersions.shared;
    NSMutableDictionary *notes = [NSMutableDictionary dictionary], *names = [NSMutableDictionary dictionary], *offers = [NSMutableDictionary dictionary];
    __block int number = 100;
    // installed version, the iOS it asks for, whether it runs without a patch (nil: noted by 0.6.12), the App Store's version and the iOS that needs
    NSString *(^app)(NSString *, NSString *, NSString *, NSNumber *, NSString *, NSString *) = ^(NSString *name, NSString *version, NSString *minimum, NSNumber *runs, NSString *offered, NSString *needs) {
        NSMutableDictionary *now = [@{@"version": version, @"build": version, @"minimum": minimum, @"store": @"1"} mutableCopy]; if (runs) now[@"runs"] = runs;
        NSString *track = [NSString stringWithFormat:@"%d", number++];
        notes[name] = [@{@"now": now, @"name": name, @"track": track, @"front": @"143441"} mutableCopy]; names[name] = name; offers[track] = @[offered, needs];
        return track;
    };
    app(@"american", @"2026.2.1", @"17.0", @YES, @"2026.37", @"18.0");
    app(@"asks-for-more", @"5.0", @"18.0", @YES, @"5.1", @"18.0");                      // but runs (Surest)
    app(@"left-alone", @"1.0", @"18.0", @NO, @"2.0", @"18.0");                          // was in neither part
    app(@"noted-before", @"1.0", @"16.0", nil, @"2.0", @"18.0");
    app(@"for-26", @"1.0", @"17.0", @YES, @"2.0", @"26.0");                             // SIXT
    app(@"for-27.2", @"1.0", @"17.0", @YES, @"2.0", @"27.2");
    NSString *abroad = app(@"no-country", @"1.0", @"17.0", @YES, @"2.0", @"18.0"); [notes[@"no-country"] removeObjectForKey:@"front"];
    NSArray *expected = [names.allKeys sortedArrayUsingSelector:@selector(compare:)];
    // And these are not in it.
    app(@"too-new", @"1.0", @"17.0", @YES, @"2.0", @"27.3");
    app(@"runs-here", @"1.0", @"15.0", @YES, @"2.0", @"17.2");                          // the App Store updates it by itself
    app(@"same", @"21.0.0", @"17.0", @YES, @"21.0", @"18.0");
    app(@"ahead", @"3.0", @"17.0", @YES, @"2.0", @"18.0");
    app(@"deleted", @"1.0", @"17.0", @YES, @"2.0", @"18.0"); [names removeObjectForKey:@"deleted"];
    NSString *quiet = app(@"patched-quiet", @"1.0", @"18.0", @NO, @"2.0", @"18.0");     // the daemon says nothing about it
    NSString *track = app(@"patched", @"1.0", @"18.0", @NO, @"2.0", @"26.0");
    app(@"picked", @"1.0", @"17.0", @YES, @"2.0", @"18.0");
    patched = @[@"patched", @"patched-quiet", @"picked"]; store = offers;
    Update *update = [Update new]; update.rawUpdateDictionary = @{@"id": @(track.longLongValue), @"bundleId": @"patched", @"url": @"https://apps.apple.com/us/app/id1"}; known = @[update];
    assert([notes writeToFile:stateFile(@"versions.plist") atomically:YES] && [names writeToFile:stateFile(@"names.plist") atomically:YES] && [@{@"picked": @2} writeToFile:stateFile(@"here.plist") atomically:YES]);
    load();
    expected = [[expected arrayByAddingObject:@"picked"] sortedArrayUsingSelector:@selector(compare:)];
    if (![ids(list.others) isEqual:expected]) { NSLog(@"%@ instead of %@", ids(list.others), expected); return 1; }
    assert([ids(list.apps) isEqual:@[@"patched"]]);
    assert([asked containsObject:[abroad stringByAppendingString:@" 143441"]] && [asked containsObject:[track stringByAppendingString:@" us"]] && ![asked containsObject:[quiet stringByAppendingString:@" 143441"]]);

    // Switched off, one is not in the daemon's list any more. It has to stay in this one, or it could not be switched on again.
    held = @[@"patched"]; known = @[]; load();
    assert([ids(list.apps) isEqual:@[@"patched"]] && [ids(list.others) isEqual:expected] && [asked containsObject:[track stringByAppendingString:@" 143441"]]);
    held = nil; known = @[update]; load(); assert([ids(list.apps) isEqual:@[@"patched"]]);

    // American is updated and patched: gone from the list, without asking again.
    notes[@"american"][@"now"] = @{@"version": @"2026.37", @"build": @"1", @"minimum": @"18.0", @"runs": @NO}; patched = [patched arrayByAddingObject:@"american"];
    assert([notes writeToFile:stateFile(@"versions.plist") atomically:YES] && ![ids(list.others) containsObject:@"american"] && ![ids(list.apps) containsObject:@"american"]);

    // Compatibility off: no list, and on again none from before.
    off = YES; assert(!list.apps && !list.others); [list forget]; load(); assert(!list.apps && !list.others);
    off = NO; [list forget]; assert(!list.apps && !list.others); load(); assert(list.others.count == expected.count - 1);
    broken = YES; load(); assert(list.error.length && list.others.count == expected.count - 1);
    puts("The list of updates passed");
} return 0; }
'''


def main():
    source = APP.read_text()
    code = re.search(r'^static NSString \*const kNewerChanged = .*?(?=^// What encore-patch wrote down about the versions)', source, re.M | re.S)[0]
    newest = re.search(r'kNewestStore = @"([\d.]+)"', code)[1]
    told = re.search(r'kVersion = @"([\d.]+)"', (APP.parents[1] / 'installer/EncoreInstaller.m').read_text())[1]
    assert newest == told, 'the App Store is told iOS %s, and the list goes up to %s' % (told, newest)
    with tempfile.TemporaryDirectory() as folder:
        main_file, program = Path(folder, 'list.m'), Path(folder, 'encore-newer-list')
        main_file.write_text(START + code + END)
        subprocess.run(['clang', '-fobjc-arc', '-Wall', '-Werror', '-Wno-unused-function', '-framework', 'Foundation', main_file, '-o', program], check=True)
        return subprocess.run([program, folder]).returncode


if __name__ == '__main__':
    sys.exit(main())
