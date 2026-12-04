import unittest

import keika_memory


class PackageTest(unittest.TestCase):
    def test_it_has_a_version(self):
        self.assertRegex(keika_memory.__version__, r"^\d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
