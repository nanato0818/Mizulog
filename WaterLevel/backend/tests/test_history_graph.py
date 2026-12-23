import importlib.util
from pathlib import Path
from unittest import TestCase, mock

spec = importlib.util.spec_from_file_location("graph_api", Path(__file__).parents[1] / "handler-console.py")
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


class HistoryGraphTests(TestCase):
    def test_extrema_gap_estimate_and_test_filter(self):
        rows = [{'measuredAt': t, 'percent': v} for t, v in
                [(1, 30), (2, 10), (3, 25), (4, 90), (5, 50), (1806, 100)]]
        rows[-1]['measurementStatus'] = 'estimated_full'
        rows.insert(1, {'measuredAt': 2, 'percent': 0, 'source': 'test'})
        with mock.patch.object(api, 'graph_rows', return_value=rows):
            points = api.graph_points('tank-1', 0, 2000)
        self.assertEqual([p[0] for p in points], [1, 2, 4, 5, 1806])
        self.assertEqual(points[-1][2], 1)

    def test_low_time_budget_leaves_paginated_fallback_available(self):
        context = mock.Mock()
        context.get_remaining_time_in_millis.return_value = 3000
        with mock.patch.object(api, 'graph_rows', return_value=[]):
            self.assertIsNone(api.graph_history('tank-1', 720, 86400 * 50, context))
