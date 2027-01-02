#!/usr/bin/env python3
"""When EncoreStore asks the App Store's daemon for a new list of updates: reloadUpdates() itself, with a made-up daemon.
And what EncoreInstaller takes out of the daemon's database before that: forgetOldUpdates() itself, with a database like the real one.
And that the list is asked for in two parts: hookList() itself, with classes like the daemon's."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
START = r'''
#import <Foundation/Foundation.h>
#include <assert.h>
#include <objc/message.h>
#include <objc/runtime.h>
#include <os/log.h>
#include <unistd.h>
static BOOL off, fails, silent; static int asked; static void (^held)(id, NSError *);
static BOOL ELStoreIsOff(void) { return off; }
static int ELDecryptDayOn(void) { return 0; }
static NSArray *offered;
static NSArray<NSString *> *ELOfferedApps(void) { return offered; }
@interface ASDUpdatesService : NSObject
@end
@implementation ASDUpdatesService
+ (instancetype)defaultService { static id one; if (!one) one = [self new]; return one; }
#ifdef OLDER
- (void)reloadFromServer { asked++; }
#else
- (void)reloadFromServerWithCompletionBlock:(void (^)(id, NSError *))block {
    asked++;
    if (silent) held = block; else block(fails ? nil : @[], fails ? [NSError errorWithDomain:NSURLErrorDomain code:-1009 userInfo:nil] : nil);
}
#endif
@end
'''
END = r'''
static int opened(void) {       // how often the App Store's coming to the front asks
    asked = 0; reloadUpdates();
    [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];
    return asked;
}
int main(void) { @autoreleasepool {
    NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults; NSString *key = @"EncoreLiteCompatibility";
    [defaults setObject:@"off" forKey:key]; off = YES;          // as 0.4.13 to 0.5.6 left it
    assert(opened() == 1 && [[defaults stringForKey:key] isEqual:@"off 9.9"] && opened() == 0);
    [defaults setObject:@"off 9.8" forKey:key]; assert(opened() == 1 && opened() == 0);         // after an update
    off = NO; assert(opened() == 1 && opened() == 0);
    offered = @[@"com.example.a", @"com.example.b"]; assert(opened() == 1 && opened() == 0);         // other apps are patched
    offered = @[@"com.example.a"]; assert(opened() == 1 && opened() == 0);                           // the updates of one are switched off
    off = YES; assert(opened() == 1); offered = nil; assert(opened() == 0);                          // which does not matter then
    off = NO; assert(opened() == 1 && [[defaults stringForKey:key] isEqual:@"on 9.9"]);
#ifndef OLDER
    off = YES; fails = YES; assert(opened() == 1 && opened() == 1 && [[defaults stringForKey:key] isEqual:@"on 9.9"]);
    fails = NO; assert(opened() == 1 && opened() == 0);
    off = NO; silent = YES; assert(opened() == 1 && opened() == 0);         // not twice while the first is under way
    void (^late)(id, NSError *) = held; silent = NO; off = YES;
    [defaults removeObjectForKey:key]; assert(opened() == 1); late(@[], nil);
    assert(opened() == 0 && [[defaults stringForKey:key] isEqual:@"off 9.9"]);      // an answer for the switch as it was
#endif
    [defaults removeObjectForKey:key];
} }
'''

DAEMON = r'''
#import "PatchedApps.h"
#include <objc/runtime.h>
// The Mac has real ones of these.
#define objc_getClass(name) (objc_getClass)(!strcmp(name, "LSApplicationRecord") ? "MadeUpRecord" : !strcmp(name, "AMSDevice") ? "MadeUpDevice" : !strcmp(name, "AMSURLSession") ? "MadeUpSession" : name)
static NSArray *sPatched, *sHeld;
#define ELPatchedApps() sPatched
#define ELOfferedApps() (sHeld ? ELWithout(sPatched, sHeld) : sPatched)
#include "%s"
#include <assert.h>
// The daemon's own classes, as far as hookList() needs them. The numbers of the apps are their positions in `names`.
static NSArray *names; static NSMutableArray *sent; static int fails;
@interface MadeUpRecord : NSObject
@property NSString *bundleIdentifier;
@end
@implementation MadeUpRecord
- (instancetype)initWithStoreItemIdentifier:(uint64_t)item error:(NSError **)error {
    self = [super init]; if (item > names.count) return nil;
    self.bundleIdentifier = names[item - 1]; return self;
}
@end
@interface UpdatableApp : NSObject
@property NSNumber *storeItemID;
@end
@implementation UpdatableApp
@end
@interface UpdatesResponse : NSObject { @public NSDictionary *_dictionary; NSArray *_rolloutDeferred; }
@end
@implementation UpdatesResponse
@end
@interface UpdatesTask : NSObject { @public NSArray *_apps; UpdatesResponse *_response; }
- (void)main;
@end
@implementation UpdatesTask
- (void)main {
    NSArray *items = [_apps valueForKey:@"storeItemID"];
    [sent addObject:@[@(sTruth), items]];
    if (fails && sent.count == fails) return;
    NSMutableDictionary *results = [NSMutableDictionary dictionary]; for (NSNumber *item in items) results[item.stringValue] = @{@"id": item};
    _response = [UpdatesResponse new]; _response->_rolloutDeferred = items;
    _response->_dictionary = @{@"storePlatformData": @{@"software-update-slimmed-lockup": @{@"results": results, @"version": @2}}, @"rolloutDeferred": items};
}
@end
@interface UpdatesManager : NSObject
@end
@implementation UpdatesManager
#ifdef SEVENTEEN        // read from appstored of 17.2.1: an object is asked, and the App Store has a way of its own to the list
- (BOOL)_shouldUseModernUpdates { return YES; }
@end
static int reloads;
@interface LibraryService : NSObject
@end
@implementation LibraryService
- (void)executeQueryForUpdatesReloadingFromServer:(BOOL)reload withReplyHandler:(void (^)(NSArray *))reply { reloads += reload; reply(@[@"a"]); }
@end
static BOOL modern(void) { return [[UpdatesManager new] _shouldUseModernUpdates]; }
#else
+ (BOOL)_shouldUseModernUpdates { return YES; }
@end
static BOOL modern(void) { return [(id)UpdatesManager.class _shouldUseModernUpdates]; }
#endif
// The phone, and what sends a request. `lateAgent`: the User-Agent is only put in when the request is prepared for sending.
@interface MadeUpDevice : NSObject
@end
@implementation MadeUpDevice
+ (NSString *)productVersion { return @"17.2.1"; }
+ (NSString *)buildVersion { return @"21C66"; }
@end
static NSURLRequest *went; static BOOL lateAgent; static dispatch_queue_t elsewhere;
@interface MadeUpSession : NSObject
@end
@implementation MadeUpSession
#ifdef SEVENTEEN        // who calls whom is read from AppleMediaServices of 17.2.1
+ (id)_taskFromSession:(id)from request:(NSURLRequest *)request activity:(id)activity { went = request; return @"task"; }
- (id)dataTaskWithRequest:(NSURLRequest *)request signpostID:(unsigned long long)signpost activity:(id)activity completionHandler:(id)handler {
    NSMutableURLRequest *prepared = [request mutableCopy];
    if (lateAgent) [prepared setValue:[NSString stringWithFormat:@"appstored/1.0 iOS/%@ model/iPhone15,2 build/%@", [MadeUpDevice productVersion], [MadeUpDevice buildVersion]] forHTTPHeaderField:@"User-Agent"];
    return [self.class _taskFromSession:nil request:prepared activity:activity];
}
- (id)dataTaskWithRequest:(NSURLRequest *)request activity:(id)activity completionHandler:(id)handler { return [self dataTaskWithRequest:request signpostID:0 activity:activity completionHandler:handler]; }
- (id)dataTaskWithRequest:(NSURLRequest *)request signpostID:(unsigned long long)signpost completionHandler:(id)handler { return [self dataTaskWithRequest:request signpostID:signpost activity:nil completionHandler:handler]; }
- (id)dataTaskWithRequest:(NSURLRequest *)request completionHandler:(id)handler { return [self dataTaskWithRequest:request activity:nil completionHandler:handler]; }
- (id)dataTaskPromiseWithRequest:(NSURLRequest *)request activity:(id)activity { dispatch_sync(elsewhere, ^{ [self dataTaskWithRequest:request activity:activity completionHandler:nil]; }); return @"promise"; }
- (id)dataTaskPromiseWithRequest:(NSURLRequest *)request { return [self dataTaskPromiseWithRequest:request activity:nil]; }
#else
- (id)dataTaskWithRequest:(NSURLRequest *)request signpostID:(unsigned long long)signpost completionHandler:(id)handler { went = request; return @"task"; }
- (id)dataTaskWithRequest:(NSURLRequest *)request completionHandler:(id)handler { return [self dataTaskWithRequest:request signpostID:0 completionHandler:handler]; }
- (id)dataTaskPromiseWithRequest:(NSURLRequest *)request { dispatch_sync(elsewhere, ^{ [self dataTaskWithRequest:request completionHandler:nil]; }); return @"promise"; }
#endif
- (id)dataTaskWithRequest:(NSURLRequest *)request { return [self dataTaskWithRequest:request completionHandler:nil]; }
@end
static NSString *sentAs(NSMutableURLRequest *request, BOOL promise) {      // "iOS in the header iOS in the body"
    MadeUpSession *session = [MadeUpSession new]; went = nil;
    assert(promise ? [[session dataTaskPromiseWithRequest:request] isEqual:@"promise"] : [[session dataTaskWithRequest:request signpostID:3 completionHandler:nil] isEqual:@"task"]);
    NSString *agent = [went valueForHTTPHeaderField:@"User-Agent"]; NSRange at = [agent rangeOfString:@"(?<=iOS/)[0-9.]+" options:NSRegularExpressionSearch];
    assert(at.length && [agent containsString:[[agent substringWithRange:at] isEqual:@"27.2"] ? @"build/24B156" : @"build/21C66"]);
    NSDictionary *body = went.HTTPBody ? [NSPropertyListSerialization propertyListWithData:went.HTTPBody options:0 format:NULL error:nil] : nil;
    return [NSString stringWithFormat:@"%@ %@", [agent substringWithRange:at], body[@"osVersion"] ?: @"-"];
}
// The whole way of a request, from the method that is asked to the one that sends it.
static void sending(void) {
    elsewhere = dispatch_queue_create("elsewhere", NULL); sRealVersion = sRealBuild = nil; hookStore();
    assert([sRealVersion isEqual:@"17.2.1"] && [sRealBuild isEqual:@"21C66"] && [[MadeUpDevice productVersion] isEqual:@"27.2"]);
    names = @[@"com.example.a", @"com.example.b"]; sPatched = @[@"com.example.b"];
#ifdef SEVENTEEN
    for (lateAgent = NO; ; lateAgent = YES)
#endif
    {
        NSMutableURLRequest *(^list)(void) = ^{
            NSMutableURLRequest *r = [NSMutableURLRequest requestWithURL:[NSURL URLWithString:@"https://su.itunes.apple.com/viewSoftwareUpdates"]];
            if (!lateAgent) [r setValue:@"appstored/1.0 iOS/27.2 model/iPhone15,2 build/24B156" forHTTPHeaderField:@"User-Agent"];
            return r;
        };
        assert([sentAs(list(), YES) isEqual:@"27.2 -"]);
        sTruth = YES; NSString *others = sentAs(list(), YES); sTruth = NO;
        assert([others isEqual:@"17.2.1 -"]);           // the list for the apps that are not patched
        for (int promise = 0; promise < 2; promise++) for (int item = 1; item <= 3; item++) {
            NSMutableURLRequest *buy = list(); buy.URL = [NSURL URLWithString:@"https://p1-buy.itunes.apple.com/buyProduct"]; buy.HTTPMethod = @"POST";
            buy.HTTPBody = [NSPropertyListSerialization dataWithPropertyList:@{@"salableAdamId": @(item), @"osVersion": @"?"} format:NSPropertyListXMLFormat_v1_0 options:0 error:nil];
            assert([sentAs(buy, promise) isEqual:item == 1 ? @"17.2.1 17.2.1" : @"27.2 27.2"]);          // the first is here and not patched
        }
#ifdef SEVENTEEN
        if (lateAgent) break;
#endif
    }
    sPatched = nil;
}
static UpdatesTask *asked(int count) {
    UpdatesTask *task = [UpdatesTask new]; NSMutableArray *apps = [NSMutableArray array];
    for (int i = 1; i <= count; i++) { UpdatableApp *app = [UpdatableApp new]; app.storeItemID = @(i); [apps addObject:app]; }
    sent = [NSMutableArray array]; task->_apps = apps; [task main];
    assert(!sTruth && task->_apps == apps);
    return task;
}
static void twoParts(void) {
    names = @[@"com.example.a", @"com.example.b", @"com.example.c"]; sRealVersion = @"16.7"; sRealBuild = @"20H19";
    assert(modern()); hookList(); assert(!modern());
    sPatched = @[@"com.example.b"];
    UpdatesTask *task = asked(4);           // the fourth is not on the phone
    assert([sent isEqual:(@[@[@NO, @[@2]], @[@YES, @[@1, @3, @4]]])]);
    NSDictionary *part = task->_response->_dictionary[@"storePlatformData"][@"software-update-slimmed-lockup"];
    assert([part[@"results"] count] == 4 && [part[@"version"] isEqual:@2] && task->_response->_rolloutDeferred.count == 4 && [task->_response->_dictionary[@"rolloutDeferred"] count] == 4);
    fails = 1; assert(!asked(4)->_response && sent.count == 1); fails = 0;
    sPatched = @[]; asked(3); assert([sent isEqual:(@[@[@YES, @[@1, @2, @3]]])]);
    sPatched = names; asked(3); assert([sent isEqual:(@[@[@NO, @[@1, @2, @3]]])]);
    // Switched off: in neither part, and there is no empty one.
    sHeld = @[@"com.example.a"]; task = asked(3); assert([sent isEqual:(@[@[@NO, @[@2, @3]]])] && task->_response->_rolloutDeferred.count == 2);
    sPatched = @[@"com.example.a", @"com.example.b"]; task = asked(4); assert([sent isEqual:(@[@[@NO, @[@2]], @[@YES, @[@3, @4]]])] && task->_response->_rolloutDeferred.count == 3);
    sPatched = @[@"com.example.a"]; asked(3); assert([sent isEqual:(@[@[@YES, @[@2, @3]]])]);
    sHeld = @[@"com.example.c"]; asked(3); assert([sent isEqual:(@[@[@NO, @[@1]], @[@YES, @[@2, @3]]])]);          // not patched: as the others
    sHeld = nil;

    // What names the iOS: the list by its mark, buying by the app.
    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:[NSURL URLWithString:@"https://example.invalid/updates"]];
    [request setValue:@"appstored/1.0 iOS/18.7 model/iPhone10,3 build/22H20" forHTTPHeaderField:@"User-Agent"];
    assert([[withStoreVersion(request) valueForHTTPHeaderField:@"User-Agent"] containsString:@"iOS/27.2"]);
    [NSURLProtocol setProperty:@YES forKey:kTruth inRequest:request];
    assert([[withStoreVersion([request copy]) valueForHTTPHeaderField:@"User-Agent"] isEqual:@"appstored/1.0 iOS/16.7 model/iPhone10,3 build/20H19"]);
    sPatched = @[@"com.example.b"]; sHeld = sPatched;       // bought all the same, it is the version that gets patched
    for (int item = 1; item <= 4; item++) {
        NSMutableURLRequest *buy = [NSMutableURLRequest requestWithURL:[NSURL URLWithString:@"https://p1-buy.itunes.apple.com/buyProduct"]];
        buy.HTTPMethod = @"POST"; buy.HTTPBody = [NSPropertyListSerialization dataWithPropertyList:@{@"salableAdamId": @(item), @"osVersion": @"?"} format:NSPropertyListXMLFormat_v1_0 options:0 error:nil];
        NSDictionary *body = [NSPropertyListSerialization propertyListWithData:withStoreVersion(buy).HTTPBody options:0 format:NULL error:nil];
        assert([body[@"osVersion"] isEqual:item == 1 || item == 3 ? @"16.7" : @"27.2"]);        // patched, and new: as the newer
    }
    sPatched = sHeld = nil;

    // Where the list is, for each kind of jailbreak, and what is in it.
    assert([ELRootOf(@"/usr/lib/TweakInject/EncoreInstaller.dylib") isEqual:@""] && [ELRootOf(@"/Library/MobileSubstrate/DynamicLibraries/EncoreStore.dylib") isEqual:@""]);
    assert([ELRootOf(@"/var/jb/usr/lib/TweakInject/EncoreInstaller.dylib") isEqual:@"/var/jb"] && [ELRootOf(@"/var/jb/Applications/EncoreLite.app/EncoreLite") isEqual:@"/var/jb"]);
    assert([ELRootOf(@"/var/containers/Bundle/Application/.jbroot-0123/Library/MobileSubstrate/DynamicLibraries/EncoreInstaller.dylib") isEqual:@"/var/containers/Bundle/Application/.jbroot-0123"]);
    NSString *file = [NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
    assert(ELPatchedIn(file).count == 0 && [(@[@"b.b", @"no good", @"a.a"]) writeToFile:file atomically:YES]);
    assert([ELPatchedIn(file) isEqual:(@[@"a.a", @"b.b"])]); unlink(file.fileSystemRepresentation);
}
static int count(sqlite3 *db, const char *sql) { sqlite3_stmt *s; assert(!sqlite3_prepare_v2(db, sql, -1, &s, NULL)); assert(sqlite3_step(s) == SQLITE_ROW); int n = sqlite3_column_int(s, 0); sqlite3_finalize(s); return n; }
static sqlite3 *make(NSString *path, const char *sql) { sqlite3 *db; assert(!sqlite3_open(path.UTF8String, &db) && !sqlite3_exec(db, sql, NULL, NULL, NULL)); return db; }
int main(int argc, char **argv) { @autoreleasepool {
    NSString *folder = [@(argv[1]) stringByAppendingPathComponent:@"Persistence"], *key = @"EncoreLiteListVersion3";
    [NSFileManager.defaultManager createDirectoryAtPath:folder withIntermediateDirectories:YES attributes:nil error:nil];
    sqlite3 *other = make([folder stringByAppendingPathComponent:@"other.db"], "PRAGMA journal_mode=WAL; CREATE TABLE a (b)");
    const char *fill = "INSERT INTO app_updates VALUES ('waits', 0), ('waits too', 0), ('installed', 1), ('installing', 2)";
    sqlite3 *db = make([folder stringByAppendingPathComponent:@"storeSystem.db"], "PRAGMA journal_mode=WAL; CREATE TABLE app_updates (bundle_id TEXT, update_state INTEGER);"
        "CREATE TABLE mapi_app_update (bundle_id TEXT, update_state INTEGER); INSERT INTO mapi_app_update VALUES ('newer kind', 0), ('installed', 1)");
    assert(!sqlite3_exec(db, fill, NULL, NULL, NULL));
    NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults; [defaults removeObjectForKey:key]; [defaults removeObjectForKey:@"EncoreLiteListApps"];
    sPatched = @[@"com.example.a"];
    forgetOldUpdates();                         // while the daemon has it open
    assert(count(db, "SELECT count(*) FROM app_updates WHERE update_state = 0") == 0 && count(db, "SELECT count(*) FROM app_updates") == 2);
    assert(count(db, "SELECT count(*) FROM mapi_app_update") == 1 && [[defaults stringForKey:key] isEqual:@"27.2"]);
    assert(!sqlite3_exec(db, fill, NULL, NULL, NULL)); forgetOldUpdates();     // the version is the same: a new list is only added to
    assert(count(db, "SELECT count(*) FROM app_updates WHERE update_state = 0") == 2);
    sPatched = @[@"com.example.a", @"com.example.b"]; forgetOldUpdates();        // one more
    assert(count(db, "SELECT count(*) FROM app_updates WHERE update_state = 0") == 2);
    sPatched = @[@"com.example.a"]; forgetOldUpdates();                          // one less: its update for a newer iOS must go
    assert(count(db, "SELECT count(*) FROM app_updates WHERE update_state = 0") == 0 && !sqlite3_exec(db, fill, NULL, NULL, NULL));
    sHeld = sPatched; forgetOldUpdates();                                        // and one that is switched off
    assert(count(db, "SELECT count(*) FROM app_updates WHERE update_state = 0") == 0 && !sqlite3_exec(db, fill, NULL, NULL, NULL));
    sHeld = nil; forgetOldUpdates();                                             // on again: the next list brings it
    assert(count(db, "SELECT count(*) FROM app_updates WHERE update_state = 0") == 2);
    [defaults setObject:@"17.2.1" forKey:key]; forgetOldUpdates();
    assert(count(db, "SELECT count(*) FROM app_updates WHERE update_state = 0") == 0);
#ifdef SEVENTEEN
    __block int replies = 0; void (^reply)(NSArray *) = ^(NSArray *apps) { replies += apps.count; }; hookUpdates();
    [defaults setObject:@"17.2.1" forKey:key]; assert(!sqlite3_exec(db, fill, NULL, NULL, NULL));
    [[LibraryService new] executeQueryForUpdatesReloadingFromServer:NO withReplyHandler:reply];
    assert(replies == 1 && !reloads && count(db, "SELECT count(*) FROM app_updates WHERE update_state = 0") == 2);      // it only looks
    [[LibraryService new] executeQueryForUpdatesReloadingFromServer:YES withReplyHandler:reply];
    assert(replies == 2 && reloads == 1 && count(db, "SELECT count(*) FROM app_updates WHERE update_state = 0") == 0);
#endif
    sqlite3_close(db); [defaults setObject:@"17.2.1" forKey:key]; forgetOldUpdates();       // not found: tried again the next time
    assert([[defaults stringForKey:key] isEqual:@"17.2.1"]);
    [defaults removeObjectForKey:key]; [defaults removeObjectForKey:@"EncoreLiteListApps"]; sqlite3_close(other);
    twoParts(); sending();
} }
'''


def main():
    source = (HERE.parent / 'store/EncoreStore.m').read_text()
    function = re.search(r'^static void reloadUpdates\(void\) \{.*?^\}\n', source, re.M | re.S)[0]
    with tempfile.TemporaryDirectory() as folder:
        for name, flags in (('now', []), ('older', ['-DOLDER'])):
            code, program = Path(folder, name + '.m'), Path(folder, 'encore-update-list-' + name)
            code.write_text(START + function + END)
            subprocess.run(['clang', '-fobjc-arc', '-Wall', '-Werror', '-Wno-unused-variable', '-DENCORE_VERSION="9.9"', *flags, '-framework', 'Foundation', code, '-o', program], check=True)
            subprocess.run([program], check=True)
        code = Path(folder, 'daemon.m')
        code.write_text(DAEMON.replace('%s', str(HERE.parent / 'installer/EncoreInstaller.m'), 1))
        for name, flags in (('16', []), ('17', ['-DSEVENTEEN'])):
            program, place = Path(folder, 'encore-update-list-daemon' + name), Path(folder, name)
            place.mkdir()
            subprocess.run(['clang', '-fobjc-arc', '-Wall', '-Werror', '-I', HERE.parent, '-framework', 'Foundation', '-lsqlite3', *flags, code, '-o', program], check=True)
            subprocess.run([program, place], check=True)
    print('Update list passed')


if __name__ == '__main__':
    sys.exit(main())
