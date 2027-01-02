"""The parts of the rootless package that this branch changes, built as tweak/build.py does it."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tweak'))
import build

version, (number, root) = sys.argv[1], build.JAILBREAKS['iphoneos-arm64'][:2]
build.device(build.PATCHER, 'encore-patch', '-std=c++17', '-DENCORE_JAILBREAK=%d' % number, '-lsqlite3',
             entitlements=build.HERE / 'patcher/entitlements.plist', minimum=0x0f0000)
for folder, name, more in (('installer', 'EncoreInstaller', ('-lsqlite3',)),
                           ('store', 'EncoreStore', ('-framework', 'UIKit', '-framework', 'QuartzCore', '-DENCORE_VERSION="%s"' % version))):
    build.device([build.HERE / folder / (name + '.m')], name + '.dylib', '-dynamiclib', '-install_name', '%s/%s%s.dylib' % (root, build.TWEAKS, name), *more,
                 architectures=('arm64', 'arm64e'), minimum=0x0f0000)
