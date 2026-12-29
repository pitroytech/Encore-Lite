"""repack.py base.deb out.deb version path=file ...: the base package with some files replaced. Needs neither dpkg nor Homebrew.

Modes, owners and links stay those of the base. A path is absolute on the device; a folder replaces what has the same name below it."""
import hashlib, io, sys, tarfile
from pathlib import Path


def members(deb):
    data, at = Path(deb).read_bytes(), 8
    assert data[:8] == b'!<arch>\n'
    while at < len(data):
        name, size = data[at:at + 16].decode().strip().rstrip('/'), int(data[at + 48:at + 58])
        yield name, data[at + 60:at + 60 + size]
        at += 60 + size + (size & 1)


def entries(blob):
    with tarfile.open(fileobj=io.BytesIO(blob), mode='r:*') as tar:
        return [(info, tar.extractfile(info).read() if info.isreg() else None) for info in tar]


def pack(items):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode='w:xz', format=tarfile.GNU_FORMAT) as tar:
        for info, data in items:
            info.pax_headers = {}
            if data is not None: info.size = len(data)
            tar.addfile(info, io.BytesIO(data) if data is not None else None)
    return out.getvalue()


def main(base, out, version, *pairs):
    new = {}
    for pair in pairs:
        target, source = pair.split('=', 1)
        source = Path(source)
        for file in ([source] if source.is_file() else [p for p in source.rglob('*') if p.is_file()]):
            new[target if source.is_file() else target + '/' + file.relative_to(source).as_posix()] = file.read_bytes()
    parts = dict(members(base))
    control, data = (entries(next(v for k, v in parts.items() if k.startswith(kind + '.tar'))) for kind in ('control', 'data'))
    path = lambda info: '/' + info.name.removeprefix('./').strip('/')
    left = dict(new)
    data = [(info, left.pop(path(info), body) if body is not None else None) for info, body in data]
    assert not left, 'not in the base package: %s' % sorted(left)
    sums = ''.join('%s  %s\n' % (hashlib.md5(body).hexdigest(), path(info)[1:]) for info, body in data if body is not None)
    for i, (info, body) in enumerate(control):
        name = path(info)
        if name == '/md5sums': control[i] = info, sums.encode()
        if name == '/control':
            lines = [('Version: ' + version) if l.startswith('Version:') else l for l in body.decode().rstrip('\n').split('\n')]
            ours = 'com.pitroytech.encoreindicator'
            if any(l.startswith('Conflicts:') for l in lines):
                lines = [l.replace('Conflicts:', 'Conflicts: ' + ours + ',', 1) if l.startswith('Conflicts:') else l for l in lines]
            else: lines.append('Conflicts: ' + ours)
            control[i] = info, ('\n'.join(lines) + '\n').encode()
    result = b'!<arch>\n'
    for name, blob in (('debian-binary', b'2.0\n'), ('control.tar.xz', pack(control)), ('data.tar.xz', pack(data))):
        result += b'%-16s%-12d%-6d%-6d%-8s%-10d`\n' % (name.encode(), 0, 0, 0, b'100644', len(blob)) + blob + b'\n' * (len(blob) & 1)
    Path(out).write_bytes(result)
    print(out, len(result), 'replaced', len(new))


if __name__ == '__main__':
    main(*sys.argv[1:])
