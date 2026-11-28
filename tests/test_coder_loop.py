import unittest
from unittest.mock import AsyncMock, MagicMock

import test_planner_workflow as workflow  # Optional-dependency stubs used by the legacy suite.
from sources.agents.code_agent import CoderAgent


class CoderLoopTests(unittest.IsolatedAsyncioTestCase):
    def agent(self, replies, outcomes):
        agent = CoderAgent.__new__(CoderAgent)
        agent.stop = False
        agent.success = True  # A previous successful node must not leak into this one.
        agent.memory = MagicMock()
        agent.logger = MagicMock()
        agent.add_sys_info_prompt = lambda prompt: prompt
        agent.wait_message = AsyncMock()
        agent.llm_request = AsyncMock(side_effect=[(text, '') for text in replies])
        agent.show_answer = MagicMock()
        agent.remove_blocks = lambda text: text
        results = iter(outcomes)
        def execute(answer):
            agent.success = next(results)
            return agent.success, 'tool feedback'
        agent.execute_modules = MagicMock(side_effect=execute)
        return agent

    async def test_reading_does_not_finish_before_edit_and_final_reply(self):
        agent = self.agent(['```python\nread\n```', '```python\nedit\n```', 'Fixed and verified.'], [True, True])
        answer, _ = await agent.process('repair', None)
        self.assertEqual(agent.execute_modules.call_count, 2)
        self.assertEqual(agent.llm_request.await_count, 3)
        self.assertTrue(agent.success)
        self.assertEqual(answer, 'Fixed and verified.')

    async def test_two_successful_shell_turns_are_not_reported_as_failure(self):
        agent = self.agent(['```bash\nedit\n```', '```bash\nverify\n```', 'Done.'], [True, True])
        await agent.process('repair', None)
        self.assertTrue(agent.success)

    async def test_claim_without_tool_execution_cannot_reuse_previous_success(self):
        agent = self.agent(['Everything is fixed.'], [])
        await agent.process('repair', None)
        self.assertFalse(agent.success)
        agent.execute_modules.assert_not_called()

    async def test_failed_tool_then_completion_claim_stays_failed(self):
        agent = self.agent(['```bash\nverify\n```', 'Done.'], [False])
        await agent.process('repair', None)
        self.assertFalse(agent.success)

    async def test_endless_successful_inspection_stops_at_turn_limit(self):
        agent = self.agent(['```python\nread\n```'] * 2, [True, True])
        agent.max_tool_turns = 2
        answer, _ = await agent.process('repair', None)
        self.assertFalse(agent.success)
        self.assertIn('2 tool turns', answer)
