#import "../Activity.h"
#import <QuartzCore/QuartzCore.h>

// Never become key or intercept a tap, even at the centre of the display.
@interface ELActivityWindow : UIWindow
@end
@implementation ELActivityWindow
- (UIView *)hitTest:(CGPoint)p withEvent:(UIEvent *)event { return nil; }
@end

static ELActivityWindow *ELWindow;
static NSHashTable<UIView *> *ELIcons;
static char ELBadgeKey;

static BOOL ELDisplayOff(void) {
    id controller = get(objc_getClass("SBBacklightController"), "sharedInstanceIfExists");
    SEL screen = sel_registerName("screenIsOn");
    if ([controller respondsToSelector:screen])
        return !((BOOL (*)(id, SEL))objc_msgSend)(controller, screen);
    return NO; // An unavailable screen signal must not hide a live task.
}

static UIView *ELMark(CGFloat size) {
    UIView *mark = [[UIView alloc] initWithFrame:CGRectMake(0, 0, size, size)];
    mark.userInteractionEnabled = NO;
    mark.layer.cornerRadius = size / 2;
    mark.backgroundColor = [UIColor colorWithWhite:0.06 alpha:0.84];
    UIImageView *symbol = [[UIImageView alloc] initWithImage:
        [UIImage systemImageNamed:@"arrow.triangle.2.circlepath"]];
    symbol.frame = CGRectInset(mark.bounds, size * 0.17, size * 0.17);
    symbol.contentMode = UIViewContentModeScaleAspectFit;
    symbol.tintColor = UIColor.systemTealColor;
    [mark addSubview:symbol];
    return mark;
}

static void ELCenter(void) {
    BOOL visible = ELActiveKey && !ELDisplayOff();
    if (!visible || ELWindow.windowScene.activationState == UISceneActivationStateUnattached) {
        ELWindow.hidden = YES;
        ELWindow.rootViewController = nil;
        ELWindow = nil;
    }
    if (!visible || ELWindow) return;
    for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
        if (![scene isKindOfClass:UIWindowScene.class]) continue;
        UIWindowScene *ws = (UIWindowScene *)scene;
        if (ws.screen != UIScreen.mainScreen || ws.activationState == UISceneActivationStateUnattached) continue;
        ELWindow = [[ELActivityWindow alloc] initWithWindowScene:ws];
        ELWindow.windowLevel = UIWindowLevelStatusBar + 1;
        ELWindow.userInteractionEnabled = NO;
        ELWindow.backgroundColor = UIColor.clearColor;
        ELWindow.rootViewController = [UIViewController new];
        UIView *root = ELWindow.rootViewController.view;
        root.backgroundColor = UIColor.clearColor;
        // Keep the travel path on actual pixels, below the camera cutout.
        SEL icon = sel_registerName("_applicationIconImageForBundleIdentifier:format:scale:");
        UIImage *art = nil;
        if ([UIImage respondsToSelector:icon])
            art = ((id(*)(id,SEL,id,NSInteger,CGFloat))objc_msgSend)(UIImage.class,icon,
                @"dev.px86.encorelite",2,ws.screen.scale);
        UIView *mark = art ? [[UIImageView alloc] initWithImage:art] : ELMark(12);
        mark.layer.cornerRadius = 6;
        mark.clipsToBounds = YES;
        mark.layer.borderColor = [UIColor colorWithWhite:1 alpha:0.65].CGColor;
        mark.layer.borderWidth = 0.5;
        mark.translatesAutoresizingMaskIntoConstraints = NO;
        [root addSubview:mark];
        [NSLayoutConstraint activateConstraints:@[
            [mark.widthAnchor constraintEqualToConstant:12], [mark.heightAnchor constraintEqualToConstant:12],
            [mark.centerXAnchor constraintEqualToAnchor:root.centerXAnchor],
            [mark.topAnchor constraintEqualToAnchor:root.safeAreaLayoutGuide.topAnchor constant:1]
        ]];
        ELWindow.hidden = NO;
        if (!UIAccessibilityIsReduceMotionEnabled()) {
            // Start in the middle, roll two turns across, then reverse.
            for (NSString *axis in @[@"transform.translation.x", @"transform.rotation.z"]) {
                CGFloat half = [axis hasSuffix:@".x"] ? 12*M_PI : 2*M_PI;
                CAKeyframeAnimation *roll = [CAKeyframeAnimation animationWithKeyPath:axis];
                roll.values = @[@0, @(half), @0, @(-half), @0];
                roll.calculationMode = kCAAnimationCubic;
                roll.duration = 3.2;
                roll.repeatCount = HUGE_VALF;
                [mark.layer addAnimation:roll forKey:axis];
            }
        }
        break;
    }
}

static void ELUpdateIcon(UIView *view) {
    UIView *badge = objc_getAssociatedObject(view, &ELBadgeKey);
    id icon = ELActiveKey ? get(view, "icon") : nil;
    id identifier = get(icon, "applicationBundleID");
    if (!identifier) identifier = get(get(icon, "application"), "bundleIdentifier");
    if (!view.window || ![identifier isKindOfClass:NSString.class] || ELAppKey(identifier) != ELActiveKey) {
        if (badge) {
            [badge removeFromSuperview];
            objc_setAssociatedObject(view, &ELBadgeKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        }
        return;
    }
    if (!badge) {
        badge = ELMark(20);
        objc_setAssociatedObject(view, &ELBadgeKey, badge, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        [view addSubview:badge];
    }
    id image = get(view, "iconImageView");
    CGRect box = [image isKindOfClass:UIView.class] && [image isDescendantOfView:view]
        ? [image convertRect:[image bounds] toView:view] : view.bounds;
    badge.center = CGPointMake(CGRectGetMinX(box) + 9, CGRectGetMinY(box) + 9);
}

static void ELStartUI(void) {
    ELIcons = [NSHashTable weakObjectsHashTable];
    Class cls = objc_getClass("SBIconView");
    SEL sel = @selector(layoutSubviews);
    Method m = cls ? class_getInstanceMethod(cls, sel) : NULL;
    if (m && method_getNumberOfArguments(m) == 2 && method_getTypeEncoding(m)[0] == 'v') {
        IMP original = method_getImplementation(m);
        IMP replacement = imp_implementationWithBlock(^(UIView *view) {
            ((void (*)(id, SEL))original)(view, sel);
            if (![ELIcons containsObject:view]) [ELIcons addObject:view];
            if (ELActiveKey || objc_getAssociatedObject(view, &ELBadgeKey)) ELUpdateIcon(view);
        });
        // Do not replace UIView's implementation when layout is inherited.
        if (!class_addMethod(cls, sel, replacement, method_getTypeEncoding(m)))
            class_replaceMethod(cls, sel, replacement, method_getTypeEncoding(m));
    }
    static int displayToken;
    notify_register_dispatch("com.apple.iokit.hid.displayStatus", &displayToken,
        dispatch_get_main_queue(), ^(int t) { if (ELActiveKey) ELCenter(); });
    [NSNotificationCenter.defaultCenter addObserverForName:UISceneDidActivateNotification object:nil
        queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *note) { if (ELActiveKey) ELCenter(); }];
    ELObserveActivity(^{
        ELCenter();
        for (UIView *view in ELIcons.allObjects) ELUpdateIcon(view);
    });
}

#include <fcntl.h>
#include <signal.h>
#include <unistd.h>
#include <errno.h>

static NSString *folder;
static dispatch_queue_t queue;
static dispatch_source_t watch;
static unsigned revision;

static void readWorking(void) {
    unsigned current = ++revision;
    NSDictionary *w = [NSDictionary dictionaryWithContentsOfFile:[folder stringByAppendingPathComponent:@"working.plist"]];
    id identifier = w[@"id"], step = w[@"step"], number = w[@"pid"];
    int pid = [number isKindOfClass:NSNumber.class] ? [number intValue] : 0;
    BOOL visible = pid > 0 && [identifier isKindOfClass:NSString.class] && [identifier length] &&
        [@[@"Updating", @"Preparing", @"Checking", @"Patching", @"Signing", @"Installing", @"Decrypting"] containsObject:step]
        && (kill(pid, 0) == 0 || errno == EPERM);
    ELReportActivity(visible ? identifier : nil);
    if (!visible) return;
    // A killed task might not have removed its snapshot. No wakeups while idle.
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 15 * NSEC_PER_SEC), queue, ^{
        if (current == revision) readWorking();
    });
}

static void observeDirectory(void) {
    int fd = open(folder.fileSystemRepresentation, O_EVTONLY);
    BOOL parent = fd < 0;
    if (parent && errno != ENOENT) return;
    if (parent) fd = open(folder.stringByDeletingLastPathComponent.fileSystemRepresentation, O_EVTONLY);
    if (fd < 0) return;
    watch = dispatch_source_create(DISPATCH_SOURCE_TYPE_VNODE, fd,
        DISPATCH_VNODE_WRITE | DISPATCH_VNODE_RENAME | DISPATCH_VNODE_DELETE, queue);
    if (!watch) { close(fd); return; }
    dispatch_source_set_cancel_handler(watch, ^{ close(fd); });
    dispatch_source_set_event_handler(watch, ^{
        unsigned long flags = dispatch_source_get_data(watch);
        if ((flags & (DISPATCH_VNODE_DELETE | DISPATCH_VNODE_RENAME)) ||
            (parent && !access(folder.fileSystemRepresentation, F_OK))) {
            dispatch_source_cancel(watch);
            watch = nil;
            ELReportActivity(nil);
            ++revision;
            observeDirectory();
        } else if (!parent) readWorking();
    });
    dispatch_resume(watch);
    if (!parent) readWorking();
    else if (!access(folder.fileSystemRepresentation, F_OK)) {
        dispatch_source_cancel(watch);
        watch = nil;
        dispatch_async(queue, ^{ observeDirectory(); });
    }
}

static void ELWatchSummary(void) {
    folder = !access("/var/jb/var/lib", F_OK) ? @"/var/jb/var/lib/encore-lite" : @"/var/lib/encore-lite";
    queue = dispatch_queue_create("dev.px86.encorelite.summary", DISPATCH_QUEUE_SERIAL);
    dispatch_async(queue, ^{ observeDirectory(); });
}
