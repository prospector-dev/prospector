import os
import unittest


class Unused:
    pass


class MyTest(unittest.TestCase):
    def setUp(self):
        return None
        print("unreachable")

    def never_called(self):
        pass
