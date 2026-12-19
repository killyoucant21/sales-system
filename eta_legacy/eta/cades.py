"""بناء توقيع CAdES-BES (CMS مفصول) بكود بسيط — التوقيع نفسه بيتم بالتوكين أو بمفتاح تجريبي."""
import hashlib, datetime
from cryptography import x509

OID_DATA = "1.2.840.113549.1.7.1"; OID_SIGNED = "1.2.840.113549.1.7.2"
OID_SHA256 = "2.16.840.1.101.3.4.2.1"; OID_RSA = "1.2.840.113549.1.1.1"
OID_CT, OID_MD, OID_ST, OID_SCV2 = "1.2.840.113549.1.9.3", "1.2.840.113549.1.9.4", "1.2.840.113549.1.9.5", "1.2.840.113549.1.9.16.2.47"

def _len(n):
    if n < 0x80: return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big"); return bytes([0x80 | len(b)]) + b
def tlv(tag, c): return bytes([tag]) + _len(len(c)) + c
def seq(*p): return tlv(0x30, b"".join(p))
def set_of(*p): return tlv(0x31, b"".join(sorted(p)))
def oid(s):
    a = [int(x) for x in s.split(".")]; body = bytes([a[0] * 40 + a[1]])
    for n in a[2:]:
        ch = [n & 0x7F]; n >>= 7
        while n: ch.append((n & 0x7F) | 0x80); n >>= 7
        body += bytes(reversed(ch))
    return tlv(0x06, body)
def integer(n): return tlv(0x02, n.to_bytes((n.bit_length() + 8) // 8, "big"))
def octets(b): return tlv(0x04, b)
NULL = b"\x05\x00"
def attr(o, v): return seq(oid(o), set_of(v))

OID_SHA256_RSA = "1.2.840.113549.1.1.11"; OID_DIGESTED = "1.2.840.113549.1.7.5"

# متغيرات شكل التوقيع (لتجربة اللي المصلحة بتقبله). الافتراضي A.
VARIANTS = {
    "A": dict(),
    "B": dict(sig_oid=OID_SHA256_RSA),
    "C": dict(sig_oid=OID_SHA256_RSA, issuer_serial=True, digest_null=True),
    "D": dict(sig_oid=OID_SHA256_RSA, issuer_serial=True, digest_null=True, signing_time=False),
    "E": dict(sig_oid=OID_SHA256_RSA, issuer_serial=True, digest_null=True, attached=True),
    "F": dict(sig_oid=OID_SHA256_RSA, issuer_serial=True, digest_null=True, content_type=OID_DIGESTED),
    "G": dict(sig_oid=OID_RSA, issuer_serial=True, digest_null=True, content_type=OID_DIGESTED),   # نفس F لكن بخوارزمية rsaEncryption (زي البرنامج القديم)
}

def build_cades(content: bytes, cert_der: bytes, sign_fn, signing_time=None, variant="A"):
    """sign_fn(data)->bytes: توقيع RSA-PKCS1v1.5 بـ SHA256 على البيانات (التوكين بيعمل الهاش جواه)"""
    o = {**dict(sig_oid=OID_RSA, issuer_serial=False, digest_null=False, signing_time=True, attached=False, content_type=OID_DATA),
         **(VARIANTS[variant] if isinstance(variant, str) else variant)}
    cert = x509.load_der_x509_certificate(cert_der)
    issuer_der = cert.issuer.public_bytes()
    alg_sha = seq(oid(OID_SHA256), NULL) if o["digest_null"] else seq(oid(OID_SHA256))
    t = (signing_time or datetime.datetime.now(datetime.timezone.utc)).strftime("%y%m%d%H%M%SZ").encode()
    cert_id = octets(hashlib.sha256(cert_der).digest())
    if o["issuer_serial"]:
        cert_id += seq(seq(tlv(0xA4, issuer_der)), integer(cert.serial_number))     # IssuerSerial
    attrs = [attr(OID_CT, oid(o["content_type"])),
             attr(OID_MD, octets(hashlib.sha256(content).digest())),
             attr(OID_SCV2, seq(seq(seq(cert_id))))]                                  # ESS signing-certificate-v2
    if o["signing_time"]: attrs.append(attr(OID_ST, tlv(0x17, t)))
    body = b"".join(sorted(attrs))
    signature = sign_fn(tlv(0x31, body))          # التوقيع بيتم على SET OF الكامل
    sid = seq(issuer_der, integer(cert.serial_number))
    signer_info = seq(integer(1), seq(issuer_der, integer(cert.serial_number)), alg_sha, tlv(0xA0, body),
                      seq(oid(o["sig_oid"]), NULL), octets(signature))
    encap = seq(oid(o["content_type"]), tlv(0xA0, octets(content))) if o["attached"] else seq(oid(o["content_type"]))
    signed = seq(integer(1), set_of(alg_sha), encap, tlv(0xA0, cert_der), set_of(signer_info))
    return seq(oid(OID_SIGNED), tlv(0xA0, signed))
