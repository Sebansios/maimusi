import base64
import json
from pathlib import Path
import sys
import unittest
import io
import hashlib
import tempfile
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import platform_services as p
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.keys = {'test': base64.b64encode(self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()}
        self.payload = {'format':'maimusi-update','version':1,'channel':'stable','platform':'linux-deb','build':34,'distribution':{'id':'debian','version':'13'},'architectures':['x86_64'],'python_abi':'3.13','file':{'name':'maimusi.deb','url':'https://dl.sebansios.com/maimusi/linux/debian/13/x86_64/maimusi.deb','bytes':4,'sha256':'a'*64}}
    def envelope(self):
        payload = json.dumps(self.payload).encode()
        return json.dumps({'format':'maimusi-update','key':'test','payload':base64.b64encode(payload).decode(),'signature':base64.b64encode(self.key.sign(p.DOMAIN + payload)).decode()}).encode()
    def verify(self, data): return p.verify_update(data,self.keys,'debian','13','x86_64','3.13','deb')
    def test_signed_matching_release(self): self.assertEqual(self.verify(self.envelope())['build'],34)
    def test_release_text_is_limited_to_what_a_window_shows(self):
        self.assertEqual(p.describe({'build': 40, 'product': '0.5.4', 'notes': ['하나', ' ', 3] + ['x' * 300] * 5}),
                         {'version': '0.5.4', 'notes': ['하나'] + ['x' * 200] * 3})
        self.assertEqual(p.describe({'build': 40, 'product': '0.5.4', 'label': '시험판 2'})['version'], '0.5.4 시험판 2')
        for product in (None, 5, '<b>0.5.4</b>', '0.5.4\n'):
            self.assertEqual(p.describe({'build': 40, 'product': product, 'label': '\n', 'notes': 'x'}), {'version': '빌드 40', 'notes': []})
    def test_wrong_target_and_unsafe_file(self):
        for field, value in [('distribution', {'id':'fedora','version':'43'}), ('architectures',['aarch64']), ('python_abi','3.12')]:
            original = self.payload[field]; self.payload[field] = value
            with self.assertRaises(ValueError): self.verify(self.envelope())
            self.payload[field] = original
        self.payload['file']['url'] = 'http://example.com/test.deb'
        with self.assertRaises(ValueError): self.verify(self.envelope())
    def test_bad_signature(self):
        data = json.loads(self.envelope()); data['signature'] = base64.b64encode(b'0'*64).decode()
        with self.assertRaises(ValueError): self.verify(json.dumps(data).encode())
    def test_malformed_signed_payload_is_rejected(self):
        for value in (None, [], 'invalid'):
            previous = self.payload['file']; self.payload['file'] = value
            with self.assertRaises(ValueError): self.verify(self.envelope())
            self.payload['file'] = previous
        self.payload['file']['sha256'] = None
        with self.assertRaises(ValueError): self.verify(self.envelope())
    def test_download_rechecks_signature_target_and_build(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'keys.json').write_text(json.dumps({'keys': self.keys}))
            (root / 'versions.json').write_text(json.dumps({'build': 33}))
            target = ('debian', '13', 'x86_64', '3.13', 'deb')
            with patch.object(p, 'KEYS_FILE', root / 'keys.json'), patch.object(p, 'HERE', root), patch.object(p, 'system_target', return_value=target), patch.object(p, '_download', return_value=root / 'maimusi.deb') as download:
                with self.assertRaises(ValueError): p.download_update(self.payload, root)
                p.download_update(p.VerifiedRelease(self.envelope()), root)
                download.assert_called_once()
                (root / 'versions.json').write_text(json.dumps({'build': 34}))
                with self.assertRaises(ValueError): p.download_update(p.VerifiedRelease(self.envelope()), root)
                with self.assertRaises(ValueError): p.download_update(p.VerifiedRelease(b'{}'), root)
    def test_download_rejects_hash_and_size_without_replacing_existing(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'file.deb'
            target.write_bytes(b'old')
            with patch.object(p, '_request', side_effect=lambda url: io.BytesIO(b'abcd')):
                with self.assertRaises(ValueError): p._download('https://example.org/a', target, 4, '0' * 64, 100)
                self.assertEqual(target.read_bytes(), b'old')
                with self.assertRaises(ValueError): p._download('https://example.org/a', target, 3, hashlib.sha256(b'abc').hexdigest(), 100)
                self.assertEqual(target.read_bytes(), b'old')
                p._download('https://example.org/a', target, 4, hashlib.sha256(b'abcd').hexdigest(), 100)
                self.assertEqual(target.read_bytes(), b'abcd')
