import tempfile,unittest
from pathlib import Path
import ui5_assets
class UI5AssetTests(unittest.TestCase):
    def test_route_is_static_bounded_and_no_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            web=Path(tmp);resources=web/"ui5-runtime"/"resources";resources.mkdir(parents=True)
            (resources/"sap-ui-core.js").write_text("fixture")
            (resources/"test.html").write_text("not served")
            (web/"private.json").write_text("private")
            (resources/"outside.json").symlink_to(web/"private.json")
            self.assertTrue(ui5_assets.available(web))
            self.assertEqual(ui5_assets.resource(web,ui5_assets.PREFIX+"sap-ui-core.js")[1],"text/javascript; charset=utf-8")
            for path in ("../private.json","%2e%2e/private.json","test.html","outside.json","./sap-ui-core.js","not-found.js"):
                self.assertIsNone(ui5_assets.resource(web,ui5_assets.PREFIX+path))
        self.assertIn("sandbox allow-scripts",ui5_assets.FRAME_POLICY)
        self.assertNotIn("allow-same-origin",ui5_assets.FRAME_POLICY)
