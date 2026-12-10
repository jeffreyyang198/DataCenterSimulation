import unittest
import numpy as np
from nonlinear_models import load_data
from final_predictor import FinalPredictor, regional_burden, select_models, PRIMARY, ALTERNATIVE
class FinalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=load_data('.',True);cls.model=FinalPredictor().fit(cls.d)
    def test_partition(self):
        a=self.model.audit();self.assertFalse(a.facility_group.duplicated().any());self.assertEqual(len(a),133)
    def test_positive_order(self):
        p=self.model.predict_facility(150000,25,'CEC');self.assertTrue(0<p['lower_grid_mwh']<=p['predicted_grid_mwh']<=p['upper_grid_mwh']);self.assertAlmostEqual(p['average_grid_mw_8760h']*8760,p['predicted_grid_mwh'])
    def test_unsupported(self):
        p=self.model.predict_facility(150000,0,'OTHER');self.assertEqual(p['support_status'],'unsupported_or_extrapolative');self.assertIn('New construction',p['warnings'])
    def test_invalid(self):
        with self.assertRaises(ValueError):self.model.predict_facility(0,25,'CEC')
        with self.assertRaises(ValueError):self.model.predict_facility(1000,-1,'CEC')
    def test_burden(self):
        p=self.model.predict_facility(150000,25,'CEC');r=regional_burden(p,1e6,baseline_source='synthetic',region='example',year=2025)
        self.assertAlmostEqual(r['increment_pct_point'],100*p['predicted_grid_mwh']/1e6);self.assertLess(r['post_project_share_pct_point'],r['increment_pct_point'])
        with self.assertRaises(ValueError):regional_burden(p,0,baseline_source='synthetic',region='example',year=2025)
    def test_selection(self):
        p,t=select_models();self.assertEqual(t.iloc[0].model,PRIMARY);self.assertEqual(t.loc[t.group_coverage_grouped_5fold.idxmax(),'model'],ALTERNATIVE)
if __name__=='__main__':unittest.main()
