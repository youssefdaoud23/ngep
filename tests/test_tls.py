import datetime,ipaddress,ssl,tempfile,threading,unittest,urllib.request
from pathlib import Path
from unittest.mock import patch
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
import studio
class TLSTest(unittest.TestCase):
    def test_direct_tls_health(self):
        with tempfile.TemporaryDirectory() as d:
            key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
            name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"localhost")])
            now=datetime.datetime.now(datetime.timezone.utc)
            cert=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(minutes=1)).not_valid_after(now+datetime.timedelta(days=1)).add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),False).sign(key,hashes.SHA256())
            cp=Path(d)/"cert.pem";kp=Path(d)/"key.pem"
            cp.write_bytes(cert.public_bytes(serialization.Encoding.PEM));kp.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
            with patch.object(studio,"TLS_CERT",str(cp)),patch.object(studio,"TLS_KEY",str(kp)):
                context=studio.tls_context()
            server=studio.BoundedServer(("127.0.0.1",0),studio.Handler,context)
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            try:
                with urllib.request.urlopen("https://127.0.0.1:"+str(server.server_port)+"/health",context=ssl.create_default_context(cafile=str(cp)),timeout=5) as r:self.assertEqual(r.status,200)
            finally:server.shutdown();server.server_close();t.join()
