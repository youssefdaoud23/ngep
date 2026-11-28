import unittest,threading
from http.server import ThreadingHTTPServer
from sap_fixture import SAPFixture,V4
import sap_connector
class SAPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),SAPFixture)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.addClassCleanup(cls.server.server_close);cls.addClassCleanup(cls.server.shutdown)
        cls.origin="http://127.0.0.1:"+str(cls.server.server_port)
    def service(self,version):
        return {"origin":self.origin,"root":"/"+version,"version":version,"client":"","username":"","password":"","token":"","entities":["Materials"],"label":"Fixture"}
    def test_v2_v4_read(self):
        for version in ("v2","v4"):
            with self.subTest(version=version):
                s=self.service(version);m=sap_connector.metadata(s)
                self.assertEqual(m["version"],version)
                self.assertTrue(m["entities"][0]["fields"][0]["key"])
                result=sap_connector.read(s,"Materials",25)
                self.assertEqual(result["records"],[{"ID":"M001","Name":"Fixture material"}])
                self.assertTrue(result["has_more"])
                for entity in ("Other","../Materials","Materials?$top=1000"):
                    with self.assertRaises(ValueError):sap_connector.read(s,entity)
    def test_reject_xml_entities(self):
        with self.assertRaises(ValueError):sap_connector.parse_metadata("<!DOCTYPE a [<!ENTITY x 'x'>]>"+V4)
    def test_no_metadata_access_outside_allowlist(self):
        s=self.service("v4");s["entities"]=["Other"]
        self.assertEqual(sap_connector.metadata(s)["entities"],[])
        with self.assertRaises(ValueError):sap_connector.read(s,"Materials")
