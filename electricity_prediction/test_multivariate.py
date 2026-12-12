import unittest
import numpy as np
import pandas as pd
from multivariate_models import fit, predict, splits
class RegressionTests(unittest.TestCase):
    def test_known_line(self):
        x=np.arange(1.,11.).reshape(-1,1); y=10+3*x[:,0]
        np.testing.assert_allclose(predict(fit(x,y),x),y)
    def test_ridge_reference(self):
        from sklearn.linear_model import Ridge
        x=np.array([[1.,2.],[2.,3.],[4.,7.],[7.,3.]]);y=np.array([2.,3.,4.,8.]);a=10
        med,mu,sd,b=fit(x,y,a)
        ref=Ridge(alpha=a).fit((x-mu)/sd,y)
        np.testing.assert_allclose(predict((med,mu,sd,b),x),ref.predict((x-mu)/sd))
    def test_groups(self):
        d=pd.DataFrame({'facility_group':list('aabbcdefghijk')});seen=[]
        for tr,te in splits(d):
            self.assertFalse(set(d.facility_group.iloc[tr])&set(d.facility_group.iloc[te]));seen.extend(te)
        self.assertEqual(sorted(seen),list(range(len(d))))
    def test_train_only_imputation(self):
        x=np.array([[1.],[2.],[np.nan],[4.]]);y=np.array([1.,2.,3.,4.]);params=fit(x,y)
        self.assertEqual(params[0][0],2.);np.testing.assert_allclose(predict(params,[[np.nan]]),predict(params,[[2.]]))
if __name__=='__main__':unittest.main()
