"""Font and signed-update services. Network requests never include input text."""
import base64
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

MAX_MANIFEST = 65536
MAX_PACKAGE = 1 << 30
MAX_FONT = 100 * 1024 * 1024
DOMAIN = b'maimusi-update/1\n'
HERE = Path(__file__).resolve().parent
KEYS_FILE = HERE / 'update-keys.json'
FONT_MANIFEST = HERE / 'fonts.json'
UPDATE_BASE = 'https://dl.sebansios.com/maimusi/update/linux'


def _safe_url(url):
    p = urllib.parse.urlsplit(url)
    return p.scheme == 'https' and bool(p.hostname) and not p.username and not p.password


class _HTTPSRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _safe_url(newurl): raise ValueError('Unsafe redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _request(url):
    if not _safe_url(url): raise ValueError('HTTPS required')
    opener = urllib.request.build_opener(_HTTPSRedirect())
    return opener.open(urllib.request.Request(url, headers={'User-Agent': 'Maimusi', 'Accept-Language': 'ko'}), timeout=30)


def _fetch(url, limit):
    with _request(url) as response:
        data = response.read(limit + 1)
    if len(data) > limit: raise ValueError('Download too large')
    return data


def _download(url, target, size, digest, limit):
    if type(size) is not int or not 0 < size <= limit or not re.fullmatch(r'[0-9a-f]{64}', digest): raise ValueError('Invalid download metadata')
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink(): raise ValueError('Symlink destination')
    fd, tmp = tempfile.mkstemp(prefix='.maimusi-', dir=target.parent)
    try:
        h = hashlib.sha256(); total = 0
        with os.fdopen(fd, 'wb') as out, _request(url) as response:
            while chunk := response.read(min(1024 * 1024, size + 1 - total)):
                total += len(chunk)
                if total > size: raise ValueError('Download too large')
                h.update(chunk); out.write(chunk)
            if total != size or h.hexdigest() != digest: raise ValueError('Download verification failed')
            out.flush(); os.fsync(out.fileno())
        os.replace(tmp, target)
        return target
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def verify_update(data, keys, distro, version, arch, python_abi, package_format):
    try:
        return _verify_update(data, keys, distro, version, arch, python_abi, package_format)
    except (AttributeError, TypeError, KeyError, OverflowError) as exc:
        raise ValueError('Invalid update manifest') from exc


def _verify_update(data, keys, distro, version, arch, python_abi, package_format):
    if len(data) > MAX_MANIFEST: raise ValueError('Manifest too large')
    envelope = json.loads(data)
    if envelope.get('format') != 'maimusi-update': raise ValueError('Invalid manifest')
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        key = base64.b64decode(keys[envelope['key']], validate=True)
        payload = base64.b64decode(envelope['payload'], validate=True)
        signature = base64.b64decode(envelope['signature'], validate=True)
        Ed25519PublicKey.from_public_bytes(key).verify(signature, DOMAIN + payload)
    except Exception as exc: raise ValueError('Invalid update signature or key') from exc
    r = json.loads(payload)
    if r.get('format') != 'maimusi-update' or r.get('version') != 1 or r.get('channel') != 'stable': raise ValueError('Unsupported manifest')
    if r.get('platform') != 'linux-' + package_format or r.get('distribution') != {'id': distro, 'version': version} or r.get('architectures') != [arch] or r.get('python_abi') != python_abi: raise ValueError('Update does not match this system')
    f = r.get('file', {}); name = f.get('name', '')
    expected_url = f'https://dl.sebansios.com/maimusi/linux/{distro}/{version}/{arch}/{name}'
    if type(r.get('build')) is not int or r['build'] <= 0 or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', name) or not name.endswith('.' + package_format) or f.get('url') != expected_url or type(f.get('bytes')) is not int or not 0 < f['bytes'] <= MAX_PACKAGE or not re.fullmatch(r'[0-9a-f]{64}', f.get('sha256', '')): raise ValueError('Invalid package metadata')
    return r


def system_target():
    info = platform.freedesktop_os_release()
    distro, version = info.get('ID', ''), info.get('VERSION_ID', '')
    arch = {'amd64': 'x86_64', 'arm64': 'aarch64'}.get(platform.machine(), platform.machine())
    fmt = {'debian': 'deb', 'ubuntu': 'deb', 'fedora': 'rpm'}.get(distro)
    if not fmt or not all(re.fullmatch(r'[A-Za-z0-9._-]+', x) for x in (distro, version, arch)): raise ValueError('Unsupported distribution')
    return distro, version, arch, f'{sys.version_info.major}.{sys.version_info.minor}', fmt


@dataclass(frozen=True)
class VerifiedRelease:
    envelope: bytes


def check_update(current_build, keys_file=KEYS_FILE):
    distro, version, arch, abi, fmt = system_target()
    url = f'{UPDATE_BASE}/{distro}/{version}/{arch}.json'
    try: data = _fetch(url, MAX_MANIFEST)
    except urllib.error.HTTPError as exc:
        if exc.code == 404: return {'status': 'unavailable'}
        raise
    keys = json.loads(Path(keys_file).read_text())['keys']
    release = verify_update(data, keys, distro, version, arch, abi, fmt)
    return {'status': 'available' if release['build'] > current_build else 'up_to_date', 'release': VerifiedRelease(data),
            'build': release['build'], **describe(release)}


def describe(release):
    """The optional texts of a verified release, cut to what a window can show."""
    product, label, notes = release.get('product'), release.get('label'), release.get('notes')
    if type(product) is str and re.fullmatch(r'[0-9]{1,4}(\.[0-9]{1,4}){1,3}', product):
        version = product + (' ' + label if type(label) is str and re.fullmatch(r'[\w .-]{1,20}', label) else '')
    else:
        version = f"빌드 {release['build']}"
    notes = [note.strip()[:200] for note in notes if type(note) is str and note.strip()] if type(notes) is list else []
    return {'version': version, 'notes': notes[:4]}


def download_update(release, directory):
    if not isinstance(release, VerifiedRelease): raise ValueError('Signed release required')
    keys = json.loads(KEYS_FILE.read_text())['keys']
    verified = verify_update(release.envelope, keys, *system_target())
    version_file = HERE / 'versions.json'
    if not version_file.exists(): version_file = HERE.parent / 'versions.json'
    current_build = json.loads(version_file.read_text())['build']
    if verified['build'] <= current_build: raise ValueError('Update is not newer than the installed build')
    f = verified['file']
    return _download(f['url'], Path(directory) / f['name'], f['bytes'], f['sha256'], MAX_PACKAGE)


def _font_entries(manifest=FONT_MANIFEST):
    data = Path(manifest).read_bytes()
    if len(data) > MAX_MANIFEST: raise ValueError('Font manifest too large')
    entries = json.loads(data)
    if not isinstance(entries, list): raise ValueError('Invalid font manifest')
    return entries


def _font_dir():
    return Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'maimusi' / 'fonts'


def _font_entry(family, manifest=FONT_MANIFEST):
    for entry in _font_entries(manifest):
        if entry.get('family') == family:
            f = entry['full']; name = f['file']
            if family not in ('Noto Sans CJK KR', 'Noto Serif CJK KR') or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*\.otf', name) or f.get('url') != 'https://dl.sebansios.com/maimusi/fonts/' + name or entry.get('license') != 'SIL Open Font License 1.1': raise ValueError('Invalid font metadata')
            return f
    raise ValueError('Unknown font family')


def font_status(family, manifest=FONT_MANIFEST):
    f = _font_entry(family, manifest); path = _font_dir() / f['file']
    if path.is_file() and not path.is_symlink() and path.stat().st_size == f['bytes']:
        with path.open('rb') as stream: digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if digest == f['sha256']: return {'status': 'downloaded', 'bytes': f['bytes']}
    return {'status': 'available', 'bytes': f['bytes']}


def download_font(family, manifest=FONT_MANIFEST):
    f = _font_entry(family, manifest)
    path = _download(f['url'], _font_dir() / f['file'], f['bytes'], f['sha256'], MAX_FONT)
    # Fontconfig follows this user-scoped configuration; no font is installed system-wide.
    config = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'fontconfig/conf.d/90-maimusi.conf'
    config.parent.mkdir(parents=True, exist_ok=True)
    from xml.sax.saxutils import escape
    content = ('<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd"><fontconfig><dir>' + escape(str(_font_dir())) + '</dir></fontconfig>\n').encode()
    fd, tmp = tempfile.mkstemp(prefix='.maimusi-', dir=config.parent)
    try:
        with os.fdopen(fd, 'wb') as out: out.write(content)
        os.replace(tmp, config)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    subprocess.run(['fc-cache', '-f', str(_font_dir())], check=True)
    return path


def remove_fonts(manifest=FONT_MANIFEST):
    for entry in _font_entries(manifest):
        f = _font_entry(entry['family'], manifest); p = _font_dir() / f['file']
        if p.is_file() and not p.is_symlink(): p.unlink()
    config = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'fontconfig/conf.d/90-maimusi.conf'
    if config.is_file() and not config.is_symlink(): config.unlink()
    subprocess.run(['fc-cache', '-f'], check=True)
