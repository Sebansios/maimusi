import base64
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('update_manifest', Path(__file__).resolve().parents[1] / 'update_manifest.py')
um = importlib.util.module_from_spec(spec)
spec.loader.exec_module(um)


class UpdateManifestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            um.main(['keygen', '--id', 'test-1', '--out', str(self.dir / 'keys')])
        key_id, public = out.getvalue().split()
        self.ring = self.dir / 'ring.json'
        self.ring.write_text(json.dumps({'keys': {key_id: public}}))
        self.pkg = self.dir / 'Maimusi-9.9.9.pkg'
        self.pkg.write_bytes(b'not really a package')
        self.notes = self.dir / 'notes.txt'
        self.notes.write_text('- 첫 번째\n\n* 두 번째\n', encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def sign(self, *extra):
        out = self.dir / 'macos.json'
        um.main(['sign', '--platform', 'macos', '--file', str(self.pkg), '--key', str(self.dir / 'keys/test-1.key'),
                 '--keys', str(self.ring), '--notes', str(self.notes), '--out', str(out), *extra])
        return out

    def test_round_trip(self):
        info = um.verify_manifest(self.sign('--minimum-os', '13.0').read_bytes(), um.load_keys(self.ring), 'macos')
        self.assertEqual(info['platform'], 'macos')
        self.assertEqual(info['notes'], ['첫 번째', '두 번째'])
        self.assertEqual(info['file']['bytes'], len(b'not really a package'))
        self.assertEqual(info['file']['url'], 'https://dl.sebansios.com/maimusi/Maimusi-9.9.9.pkg')
        self.assertEqual(info['minimum_os'], '13.0')
        self.assertEqual(info['channel'], 'stable')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(um.main(['verify', str(self.dir / 'macos.json'), '--file', str(self.pkg),
                                      '--keys', str(self.ring)]), 0)

    def test_package_entry_follows_the_app_rules(self):
        payload = json.loads(um.unb64(json.loads(self.sign().read_text())['payload']))
        key = um.Ed25519PrivateKey.from_private_bytes(
            um.unb64(json.loads((self.dir / 'keys/test-1.key').read_text())['private']))
        def verify(**file):
            body = json.dumps(dict(payload, file=dict(payload['file'], **file))).encode()
            envelope = {'format': um.FORMAT, 'key': 'test-1', 'payload': um.b64(body),
                        'signature': um.b64(key.sign(um.DOMAIN + body))}
            return um.verify_manifest(json.dumps(envelope).encode(), um.load_keys(self.ring), 'macos')
        verify()
        for bad in ({'name': '../x.pkg'}, {'name': 'x.exe'}, {'name': None}, {'bytes': 0},
                    {'bytes': (1 << 30) + 1}, {'bytes': '5'}, {'bytes': True}, {'sha256': None}):
            with self.assertRaises(ValueError, msg=bad): verify(**bad)

    @unittest.skipUnless(os.name == 'posix', 'POSIX mode bits; release signing runs on macOS')
    def test_private_key_posix_permissions(self):
        self.assertEqual((self.dir / 'keys/test-1.key').stat().st_mode & 0o777, 0o600)

    def test_keygen_does_not_overwrite_existing_key(self):
        with self.assertRaises(SystemExit):
            um.main(['keygen', '--id', 'test-1', '--out', str(self.dir / 'keys')])

    def test_tampered_payload_rejected(self):
        envelope = json.loads(self.sign().read_text())
        payload = json.loads(base64.b64decode(envelope['payload']))
        payload['build'] += 1
        envelope['payload'] = base64.b64encode(json.dumps(payload).encode()).decode()
        with self.assertRaisesRegex(ValueError, 'signature'):
            um.verify_manifest(json.dumps(envelope).encode(), um.load_keys(self.ring))

    def test_key_outside_ring_refused(self):
        with contextlib.redirect_stdout(io.StringIO()):
            um.main(['keygen', '--id', 'stray', '--out', str(self.dir / 'keys')])
        with self.assertRaisesRegex(SystemExit, 'not in'):
            um.main(['sign', '--platform', 'macos', '--file', str(self.pkg), '--key', str(self.dir / 'keys/stray.key'),
                     '--keys', str(self.ring), '--out', str(self.dir / 'x.json')])

    def test_wrong_platform_and_file_mismatch(self):
        data = self.sign().read_bytes()
        with self.assertRaisesRegex(ValueError, 'platform'):
            um.verify_manifest(data, um.load_keys(self.ring), 'windows')
        self.pkg.write_bytes(b'changed')
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(um.main(['verify', str(self.dir / 'macos.json'), '--file', str(self.pkg),
                                      '--keys', str(self.ring)]), 1)

    def test_loopback_url_only_for_tests(self):
        with contextlib.redirect_stderr(io.StringIO()):
            data = self.sign('--url', 'http://127.0.0.1:8000/Maimusi-9.9.9.pkg').read_bytes()
        with self.assertRaisesRegex(ValueError, 'file'):
            um.verify_manifest(data, um.load_keys(self.ring))
        self.assertEqual(um.verify_manifest(data, um.load_keys(self.ring), allow_loopback=True)['build'] > 0, True)
        with self.assertRaises(SystemExit):
            self.sign('--url', 'http://dl.sebansios.com/x.pkg')

    def test_shipped_ring_is_valid(self):
        keys = um.load_keys(um.ROOT / 'packaging/update-keys.json')
        ring = json.loads((um.ROOT / 'packaging/update-keys.json').read_text())
        self.assertIn(ring['signing'], keys)
        self.assertGreaterEqual(len(keys), 2, 'keep a backup key for rotation')

    def linux_manifest(self, *extra):
        package = self.dir / 'maimusi_0.5.3_amd64.deb'
        package.write_bytes(b'test-only package')
        out = self.dir / 'linux.json'
        um.main(['sign', '--platform', 'linux-deb', '--file', str(package),
                 '--key', str(self.dir / 'keys/test-1.key'), '--keys', str(self.ring),
                 '--distribution-id', 'ubuntu', '--distribution-version', '24.04',
                 '--arch', 'x86_64', '--python-abi', '3.12', '--out', str(out), *extra])
        return out.read_bytes()

    def test_linux_signed_target_round_trip(self):
        info = um.verify_manifest(self.linux_manifest(), um.load_keys(self.ring), 'linux-deb')
        self.assertEqual(info['distribution'], {'id': 'ubuntu', 'version': '24.04'})
        self.assertEqual(um.manifest_path(info['platform'], info['distribution'], info['architectures']),
                         'linux/ubuntu/24.04/x86_64.json')
        with self.assertRaisesRegex(ValueError, 'platform'):
            um.verify_manifest(self.linux_manifest(), um.load_keys(self.ring), 'linux-rpm')

    def test_linux_requires_exact_target_and_package_type(self):
        for extra in [('--distribution-version', '../24.04'),
                      ('--distribution-id', 'fedora'), ('--arch', 'aarch64'),
                      ('--python-abi', '../3.12')]:
            with self.subTest(extra=extra), self.assertRaises(SystemExit):
                self.linux_manifest(*extra)

    def test_authenticated_but_invalid_linux_package_is_rejected(self):
        original = json.loads(self.linux_manifest())
        original_info = json.loads(base64.b64decode(original['payload']))
        key = json.loads((self.dir / 'keys/test-1.key').read_text())
        signer = um.Ed25519PrivateKey.from_private_bytes(base64.b64decode(key['private']))
        for field, value in [('name', '../package.deb'), ('name', 'package.rpm'),
                             ('bytes', 0), ('bytes', (1 << 30) + 1)]:
            with self.subTest(field=field, value=value):
                info = json.loads(json.dumps(original_info))
                info['file'][field] = value
                payload = json.dumps(info).encode()
                envelope = {**original, 'payload': um.b64(payload),
                            'signature': um.b64(signer.sign(um.DOMAIN + payload))}
                with self.assertRaisesRegex(ValueError, 'package'):
                    um.verify_manifest(json.dumps(envelope).encode(), um.load_keys(self.ring))


if __name__ == '__main__':
    unittest.main()
