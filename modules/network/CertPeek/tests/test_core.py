import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from certpeek.core import inspect,read_certificate,MAX_BYTES
try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes,serialization
    from cryptography.hazmat.primitives.asymmetric import rsa,ed25519
    from cryptography.x509.oid import NameOID
    HAS_CRYPTO=True
except ImportError: HAS_CRYPTO=False

class Bounds(unittest.TestCase):
    def test_limit(self):
        with self.assertRaises(ValueError): inspect(b"A"*(MAX_BYTES+1))
    def test_file_bound(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"big.crt"; p.write_bytes(b"A"*(MAX_BYTES+1))
            with self.assertRaises(ValueError): read_certificate(str(p))
    def test_missing_dependency(self):
        with patch.dict(sys.modules,{"cryptography":None}):
            with self.assertRaisesRegex(ValueError,"dependency missing"): inspect(b"test")

@unittest.skipUnless(HAS_CRYPTO,"optional cryptography not installed")
class Certificate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"fixture-private.invalid")])
        builder=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(42).not_valid_before(datetime(2025,1,1,tzinfo=timezone.utc)).not_valid_after(datetime(2025,12,31,tzinfo=timezone.utc)).add_extension(x509.SubjectAlternativeName([x509.DNSName("test-only.invalid"),x509.RFC822Name("example@example.invalid")]),critical=False)
        cls.cert=builder.sign(key,hashes.SHA256())
        cls.pem=cls.cert.public_bytes(serialization.Encoding.PEM)
        cls.der=cls.cert.public_bytes(serialization.Encoding.DER)
        cls.private=key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
    def test_pem(self): self.assertEqual(inspect(self.pem)["encoding"],"PEM")
    def test_der(self): self.assertEqual(inspect(self.der)["encoding"],"DER")
    def test_fingerprint(self):
        self.assertEqual(inspect(self.pem)["sha256_fingerprint"],self.cert.fingerprint(hashes.SHA256()).hex())
        self.assertEqual(inspect(self.der)["sha256_fingerprint"],inspect(self.pem)["sha256_fingerprint"])
    def test_key(self): self.assertEqual(inspect(self.pem)["public_key_algorithm"],"RSA"); self.assertEqual(inspect(self.pem)["public_key_bits"],2048)
    def test_current(self): self.assertEqual(inspect(self.pem,"2025-02-01")["validity_status"],"within-validity-period")
    def test_future(self): self.assertEqual(inspect(self.pem,"2024-12-31")["validity_status"],"not-yet-valid")
    def test_expired(self): self.assertEqual(inspect(self.pem,"2026-01-01")["validity_status"],"expired")
    def test_near(self): self.assertEqual(inspect(self.pem,"2025-12-15")["validity_status"],"expires-within-30-days")
    def test_exact_expiry(self): self.assertEqual(inspect(self.pem,"2025-12-31")["days_remaining_floor"],0)
    def test_bad_date(self):
        for value in ["2025-13-01","20250201","bad"]:
            with self.assertRaises(ValueError): inspect(self.pem,value)
    def test_default_private(self):
        s=json.dumps(inspect(self.pem))
        for marker in ["fixture-private","test-only","example@example","local_reveal"]: self.assertNotIn(marker,s)
    def test_reveal(self):
        s=json.dumps(inspect(self.pem,reveal=True))
        for marker in ["fixture-private","test-only","example@example"]: self.assertIn(marker,s)
    def test_reject_private(self):
        with self.assertRaises(ValueError): inspect(self.private)
    def test_reject_bundle(self):
        for data in [self.pem+self.pem,self.pem+self.private,self.der+b"X",b"not a cert"]:
            with self.assertRaises(ValueError): inspect(data)
    def test_cli_no_name(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.pem"; p.write_bytes(self.pem)
            r=subprocess.run([sys.executable,"-m","certpeek","--file",str(p),"--json"],capture_output=True)
            self.assertEqual(r.returncode,0); self.assertNotIn(b"fixture-private",r.stdout)
    def test_cli_reveal(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.pem"; p.write_bytes(self.pem)
            r=subprocess.run([sys.executable,"-m","certpeek","--file",str(p),"--json","--reveal"],capture_output=True)
            self.assertEqual(r.returncode,0); self.assertIn(b"fixture-private",r.stdout)
if __name__=="__main__": unittest.main()
