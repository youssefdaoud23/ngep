import base64,json,sqlite3,time,unittest
from urllib.parse import urlsplit,parse_qs
from unittest.mock import patch
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
import oidc,identity
class OIDCTest(unittest.TestCase):
    def config(self):
        return {"issuer":"https://id.example.com/realm","authorization_url":"https://id.example.com/auth","token_url":"https://id.example.com/token","jwks_url":"https://id.example.com/jwks","redirect_uri":"https://ngep.example.com/api/oidc/callback","client_id":"ngep","client_secret":"fixture-secret","label":"SSO","token_auth_method":"client_secret_post"}
    def test_config_and_one_time_state(self):
        with patch.dict("os.environ",{"NGEP_OIDC_JSON":json.dumps(self.config())}):
            with self.assertRaises(ValueError):oidc.config(False)
            p=oidc.config(True)
        url,browser=oidc.start(p);q=parse_qs(urlsplit(url).query)
        self.assertEqual(q["code_challenge_method"],["S256"])
        state=q["state"][0]
        with self.assertRaises(ValueError):oidc.consume(state,"wrong-browser")
        record=oidc.consume(state,browser)
        self.assertEqual(record["nonce"],q["nonce"][0])
        with self.assertRaises(ValueError):oidc.consume(state,browser)
    def test_signed_token_and_explicit_link(self):
        p=self.config();key=rsa.generate_private_key(public_exponent=65537,key_size=2048);jwk=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()));jwk.update(kid="key",alg="RS256",use="sig")
        claims={"iss":p["issuer"],"sub":"subject-1","aud":"ngep","iat":int(time.time()),"exp":int(time.time()+120),"nonce":"nonce"}
        def sign(x):return jwt.encode(x,key,algorithm="RS256",headers={"kid":"key"})
        self.assertEqual(oidc.validate_id_token(p,sign(claims),{"keys":[jwk]},"nonce"),"subject-1")
        for overrides in ({"aud":"another"},{"iss":"https://evil.example"},{"nonce":"wrong"},{"exp":int(time.time()-100)},{"azp":"other"},{"aud":["ngep","other"]}):
            with self.subTest(overrides=overrides),self.assertRaises(ValueError):oidc.validate_id_token(p,sign({**claims,**overrides}),{"keys":[jwk]},"nonce")
        with patch("oidc.request_json",side_effect=[{"id_token":sign(claims)},{"keys":[jwk]}]) as req:
            self.assertEqual(oidc.exchange(p,"code",{"nonce":"nonce","verifier":"verifier"}),"subject-1")
            self.assertEqual(req.call_args_list[0].args[1]["code_verifier"],"verifier")
        c=sqlite3.connect(":memory:");c.row_factory=sqlite3.Row
        c.execute("CREATE TABLE apps(id TEXT PRIMARY KEY,published INTEGER)")
        identity.initialize(c);oidc.initialize(c)
        uid=identity.create(c,{"username":"person","password":"long-fixture-password","role":"user"},"admin")
        self.assertIsNone(oidc.linked_user(c,p,"subject-1"))
        oidc.link(c,p,uid,"subject-1")
        self.assertEqual(oidc.linked_user(c,p,"subject-1")["id"],uid)
        self.assertIsNone(oidc.linked_user(c,{**p,"client_id":"other"},"subject-1"))
        c.execute("UPDATE users SET enabled=0 WHERE id=?",(uid,))
        self.assertIsNone(oidc.linked_user(c,p,"subject-1"))
        c.close()
