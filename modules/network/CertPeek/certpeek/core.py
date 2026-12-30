"""Read-only local X.509 certificate parser using optional cryptography."""
from datetime import datetime, date, time, timezone, timedelta
from pathlib import Path
import os
import re
import stat

MAX_BYTES=512*1024
PEM_CERT=re.compile(br"\s*-----BEGIN CERTIFICATE-----\s+[A-Za-z0-9+/=\r\n]+-----END CERTIFICATE-----\s*")
def _library():
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes,serialization
        from cryptography.hazmat.primitives.asymmetric import rsa,dsa,ec,ed25519,ed448
        return x509,hashes,serialization,rsa,dsa,ec,ed25519,ed448
    except ImportError:
        raise ValueError("Optional cryptography dependency missing; install it to inspect certificates.") from None

def read_certificate(path:str)->bytes:
    p=Path(path)
    if os.name=="nt" and str(p).startswith(("\\\\","//")):
        raise ValueError("Remote paths are unsupported")
    try:
        if p.is_symlink() or not stat.S_ISREG(p.stat().st_mode):
            raise ValueError("Choose a regular local certificate file")
        with p.open("rb") as f: data=f.read(MAX_BYTES+1)
    except OSError: raise ValueError("Unable to read selected file") from None
    if len(data)>MAX_BYTES: raise ValueError("Certificate exceeds 512 KiB")
    return data

def _date(value:str|None):
    if value is None: return datetime.now(timezone.utc)
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value): raise ValueError
        return datetime.combine(date.fromisoformat(value),time.min,tzinfo=timezone.utc)
    except ValueError: raise ValueError("Use a date in YYYY-MM-DD format (00:00 UTC).") from None

def inspect(data:bytes,as_of:str|None=None,reveal:bool=False)->dict:
    if len(data)>MAX_BYTES: raise ValueError("Certificate exceeds 512 KiB")
    x509,hashes,serialization,rsa,dsa,ec,ed25519,ed448=_library()
    # Do not call any private-key loader. PEM input must be exactly one certificate.
    if b"-----BEGIN" in data or b"-----END" in data:
        if not PEM_CERT.fullmatch(data):
            raise ValueError("Only one PEM CERTIFICATE block is accepted; no private keys or bundles.")
        pem=True
    else: pem=False
    try:
        cert=x509.load_pem_x509_certificate(data) if pem else x509.load_der_x509_certificate(data)
        # Ensure DER input contains only one exact certificate, no trailing bytes.
        if not pem and cert.public_bytes(serialization.Encoding.DER)!=data:
            raise ValueError("DER must contain exactly one certificate.")
    except (ValueError,TypeError):
        raise ValueError("Input is not a single readable X.509 certificate.") from None
    now=_date(as_of)
    # Older cryptography releases expose naive datetimes representing UTC.
    start=cert.not_valid_before_utc if hasattr(cert,"not_valid_before_utc") else cert.not_valid_before.replace(tzinfo=timezone.utc)
    end=cert.not_valid_after_utc if hasattr(cert,"not_valid_after_utc") else cert.not_valid_after.replace(tzinfo=timezone.utc)
    if end<now: state="expired"
    elif now<start: state="not-yet-valid"
    elif end-now<=timedelta(days=30): state="expires-within-30-days"
    else: state="within-validity-period"
    try:
        key=cert.public_key()
        if isinstance(key,rsa.RSAPublicKey): algorithm,size="RSA",key.key_size
        elif isinstance(key,dsa.DSAPublicKey): algorithm,size="DSA",key.key_size
        elif isinstance(key,ec.EllipticCurvePublicKey): algorithm,size="EC",key.key_size
        elif isinstance(key,ed25519.Ed25519PublicKey): algorithm,size="Ed25519",256
        elif isinstance(key,ed448.Ed448PublicKey): algorithm,size="Ed448",456
        else: algorithm,size="other/unknown",None
    except Exception: algorithm,size="unsupported/unknown",None
    report={"encoding":"PEM" if pem else "DER","sha256_fingerprint":cert.fingerprint(hashes.SHA256()).hex(),
        "not_before_utc":start.isoformat(),"not_after_utc":end.isoformat(),"as_of_utc":now.isoformat(),
        "validity_status":state,"days_remaining_floor":(end-now).days,
        "public_key_algorithm":algorithm,"public_key_bits":size,
        "notice":"Validity dates only. No chain trust, revocation, hostname matching or signature validation performed."}
    if reveal:
        # Local explicit reveal only; arbitrary name strings can be sensitive.
        details={"subject":cert.subject.rfc4514_string(),"issuer":cert.issuer.rfc4514_string(),"subject_alternative_names":[]}
        try:
            san=cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            for i,name in enumerate(san):
                if i>=1000: break
                if isinstance(name,(x509.DNSName,x509.RFC822Name,x509.UniformResourceIdentifier,x509.IPAddress,x509.RegisteredID)):
                    value=str(name.value)
                elif isinstance(name,x509.DirectoryName): value=name.value.rfc4514_string()
                else: value="[unsupported value omitted]"
                details["subject_alternative_names"].append({"type":type(name).__name__,"value":value})
            details["omitted_san_entries"]=max(len(san)-1000,0)
        except x509.ExtensionNotFound: pass
        except (ValueError,TypeError): details["san_status"]="Unable to decode SAN extension"
        report["local_reveal"]=details
    return report
