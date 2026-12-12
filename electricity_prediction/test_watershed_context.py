import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from watershed_context import lookup_context
class ContextTests(unittest.TestCase):
    def test_optional(self): self.assertEqual(lookup_context(None,None)["status"],"not_requested")
    def test_lookup(self):
        with TemporaryDirectory() as t:
            p=Path(t)/"outputs";p.mkdir()
            (p/"huc8_clusters_2030.csv").write_text("huc8,cluster,cluster_label\n01060001,2,example\n")
            self.assertEqual(lookup_context(t,"01060001")["cluster"]["huc8"],"01060001")
            (p/"huc8_cluster_feature_importance.csv").write_text("rank,feature\n1,example\n")
            self.assertEqual(lookup_context(t,"01060001")["status"],"existing_cluster_and_global_importance_only")
    def test_invalid_id(self):
        with self.assertRaises(ValueError): lookup_context(".","1060001")
