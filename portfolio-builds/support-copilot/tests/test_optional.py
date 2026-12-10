import importlib.util
import unittest
from copilot import Search
from pg_backend import literal


@unittest.skipUnless(importlib.util.find_spec("langgraph"), "optional LangGraph dependency is not installed")
class Graph(unittest.TestCase):
    def test_same_result_through_both_branches(self):
        s = Search()
        for q in ("webhook returns HTTP 500", "where is the holiday calendar"):
            self.assertEqual(s.run(q), s.run(q, langgraph=True))


class PgEncoding(unittest.TestCase):
    def test_vector_parameter_format(self):
        self.assertEqual(literal([1, -0.25, 0]), "[1,-0.25,0]")
