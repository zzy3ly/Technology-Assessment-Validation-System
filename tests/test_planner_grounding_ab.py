import unittest

from benchmarks.run_planner_grounding_ab import CallCounter


class PlannerBenchmarkCountingTests(unittest.TestCase):
    def test_nested_search_is_not_counted_twice_and_repetition_is_explicit(self):
        counter = CallCounter()
        search = counter.wrap(lambda query: 'result', 'web.search')
        observe = counter.wrap(lambda tool, query: search(query), 'observe', planning=True)
        observe('web_search', 'same query')
        observe('web_search', 'same query')
        search('execution query')
        metrics = counter.metrics()
        self.assertEqual(metrics['tool_calls'], 3)
        self.assertEqual(metrics['planning_observation_calls'], 2)
        self.assertEqual(metrics['repeated_tool_calls'], 1)

    def test_failed_calls_are_still_counted(self):
        counter = CallCounter()
        def fail():
            raise TimeoutError('injected timeout')
        with self.assertRaises(TimeoutError):
            counter.wrap(fail, 'tool')()
        self.assertEqual(counter.metrics()['tool_calls'], 1)
