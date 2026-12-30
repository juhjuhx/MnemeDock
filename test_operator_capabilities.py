import unittest

import operator_capabilities


class DescribeTests(unittest.TestCase):
    def keys(self, result):
        self.assertEqual(set(result), {'state', 'protocol', 'receipt', 'capabilities'})
        self.assertNotIn('launch', result['capabilities'])
        return result

    def test_devin_not_installed_blocked(self):
        result = self.keys(operator_capabilities.describe(
            'devin', installed=False, version='0.1.0', allowed=False, disabled=False))
        self.assertEqual(result['state'], 'BLOCKED_NOT_INSTALLED')

    def test_orca_not_installed_blocked(self):
        result = self.keys(operator_capabilities.describe(
            'orca', installed=False, version='0.1.0', allowed=False, disabled=False))
        self.assertEqual(result['state'], 'BLOCKED_NOT_INSTALLED')

    def test_mira_installed_source_required(self):
        result = self.keys(operator_capabilities.describe(
            'mira', installed=True, version='0.1.0', allowed=True, disabled=False))
        self.assertEqual(result['state'], 'SOURCE_REQUIRED')

    def test_paseo_0_22_1_incompatible(self):
        result = self.keys(operator_capabilities.describe(
            'paseo', installed=True, version='0.22.1', allowed=True, disabled=False))
        self.assertEqual(result['state'], 'INCOMPATIBLE')

    def test_paseo_0_23_0_auth_required(self):
        result = self.keys(operator_capabilities.describe(
            'paseo', installed=True, version='0.23.0', allowed=False, disabled=False))
        self.assertEqual(result['state'], 'AUTH_REQUIRED')

    def test_opencode_disabled(self):
        result = self.keys(operator_capabilities.describe(
            'opencode', installed=True, version='0.1.0', allowed=True, disabled=True))
        self.assertEqual(result['state'], 'DISABLED')



class Boundaries(unittest.TestCase):
    def test_never_guess_source_or_permission(self):
        for label in ('go','Rust ACP','0.1.0'):
            row=operator_capabilities.describe('mira',True,label,False,False)
            self.assertEqual(row['state'],'SOURCE_REQUIRED')
            self.assertEqual(row['capabilities'],[])
        self.assertEqual(operator_capabilities.describe('opencode',True,'1.0.0',True,False)['capabilities'],['draft'])
