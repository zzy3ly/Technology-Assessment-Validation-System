import copy
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

# Reuse the legacy suite's optional-dependency stubs, not its test class.
import test_planner_workflow as workflow
from sources.checkpoint import CheckpointStore
from sources.planning_tools import PlanningTools
from sources.tools.tools import Tools
from sources.workflow_state_machine import WorkflowContext, WorkflowState


def reply(plan):
    return '```json\n' + json.dumps({'plan': [item[1] for item in plan]}) + '\n```', ''


def query(tool, **arguments):
    return '```json\n' + json.dumps({'queries': [{'tool': tool, 'arguments': arguments}]}) + '\n```', ''


def investigation_plan():
    return [
        ['Inspect', {'id': '1', 'agent': 'file', 'task': 'Identify data format', 'need': [], 'refine_after': True}],
        ['Analyze', {'id': '2', 'agent': 'coder', 'task': 'Read a CSV and calculate total', 'need': ['1']}],
    ]


class GroundedPlannerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.agent = workflow.TestPlannerWorkflow().make_agent()
        del self.agent.make_plan  # Exercise the real planning/query protocol.
        self.agent.tools = {'json': Tools()}
        self.agent.tools['json'].tag = 'json'
        self.agent.agents = {name: SimpleNamespace(tools={}, memory=None) for name in ('coder', 'file')}
        self.agent.memory = MagicMock()
        self.agent.llm = None
        self.agent.planning_tools = PlanningTools(self.root, self.agent.agents)
        self.agent.planning_enabled = True
        self.agent.max_planning_queries = 2
        self.agent.max_plan_refinements = 2
        self.agent.planning_query_timeout = 1
        self.agent.checkpoint_store = CheckpointStore(self.root / 'checkpoints')

    async def test_preflight_and_query_evidence_reach_model_and_checkpoint(self):
        (self.root / 'pom.xml').write_text('<project>Java</project>', encoding='utf-8')
        (self.root / 'module.txt').write_text('module evidence', encoding='utf-8')
        self.agent.llm_request = AsyncMock(side_effect=[query('read_file', path='module.txt'), reply(workflow.plan('1'))])
        answer, info = await self.agent.process('修复项目', None)
        self.assertEqual(answer, 'done')
        prompts = [call.args[1] for call in self.agent.memory.push.call_args_list]
        self.assertIn('Java', prompts[0])
        self.assertIn('module evidence', prompts[1])
        context = self.agent.last_workflow_context
        saved = self.agent.checkpoint_store.load(context.workflow_id)
        self.assertEqual(saved['planning_query_count'], 1)
        self.assertTrue(any(item.get('source', '').endswith('module.txt') for item in saved['planning_observations']))
        self.assertEqual(json.loads(info)['state'], 'succeeded')

    async def test_repeated_queries_are_cached_and_budget_is_enforced(self):
        (self.root / 'module.txt').write_text('evidence', encoding='utf-8')
        self.agent.planning_tools.observe = MagicMock(wraps=self.agent.planning_tools.observe)
        self.agent.llm_request = AsyncMock(side_effect=[
            query('read_file', path='module.txt'), query('read_file', path='module.txt'),
            query('read_file', path='module.txt'), reply(workflow.plan('1')),
        ])
        await self.agent.process('goal', None)
        calls = [call for call in self.agent.planning_tools.observe.call_args_list if call.args[0] == 'read_file']
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.agent.last_workflow_context.planning_query_count, 2)
        self.assertEqual(self.agent.llm_request.await_count, 4)

    async def test_bare_json_query_and_plan_are_accepted(self):
        (self.root / 'module.txt').write_text('real evidence', encoding='utf-8')
        self.agent.llm_request = AsyncMock(side_effect=[
            (json.dumps({'queries': [{'tool': 'read_file', 'arguments': {'path': 'module.txt'}}]}), ''),
            (json.dumps({'plan': [workflow.plan('1')[0][1]]}), ''),
        ])
        _, info = await self.agent.process('goal', None)
        self.assertEqual(json.loads(info)['state'], 'succeeded')
        self.assertEqual(self.agent.last_workflow_context.planning_query_count, 1)

    async def test_tool_timeout_becomes_evidence_and_does_not_abort_plan(self):
        context = WorkflowContext('goal')
        self.agent.last_workflow_context = context
        self.agent.planning_query_timeout = .01
        def slow(*args):
            time.sleep(.04)
            return {'content': 'late', 'status': 'ok'}
        self.agent.planning_tools.observe = slow
        self.agent.llm_request = AsyncMock(side_effect=[query('read_file', path='x'), reply(workflow.plan('1'))])
        plan = await self.agent.make_plan('goal')
        self.assertTrue(plan)
        self.assertIn('timed out', context.planning_observations[0]['content'])
        self.assertEqual(context.planning_query_count, 1)

    async def test_preflight_timeout_is_unknown_not_fatal(self):
        self.agent.planning_query_timeout = .01
        def slow(*args):
            time.sleep(.04)
            return []
        self.agent.planning_tools.preflight = slow
        self.agent.llm_request = AsyncMock(return_value=reply(workflow.plan('1')))
        _, info = await self.agent.process('goal', None)
        self.assertEqual(json.loads(info)['state'], 'succeeded')
        self.assertIn('unknown', self.agent.last_workflow_context.planning_observations[0]['content'])

    async def test_successful_investigation_refines_before_wrong_step_executes(self):
        initial = investigation_plan()
        revised = copy.deepcopy(initial)
        revised[1][1]['task'] = 'Read SQLite and calculate total'
        self.agent.llm_request = AsyncMock(side_effect=[reply(initial), reply(revised)])
        self.agent.start_agent_process = AsyncMock(side_effect=[('Data is in SQLite', True), ('total=42', True)])
        _, info = await self.agent.process('analyze data', None)
        context = self.agent.last_workflow_context
        self.assertEqual(context.plan[0][1], initial[0][1])
        self.assertEqual(self.agent.start_agent_process.await_args_list[1].args[0]['task'], revised[1][1]['task'])
        self.assertEqual(self.agent.start_agent_process.await_count, 2)
        self.assertEqual(context.replan_count, 0)
        self.assertEqual(context.plan_refinement_count, 1)
        self.assertIn('plan_refined', [event['event'] for event in json.loads(info)['transitions']])

    async def test_illegal_refinement_keeps_executed_prefix_and_records_rejection(self):
        initial = investigation_plan()
        revised = copy.deepcopy(initial)
        revised[0][1]['task'] = 'Rewrite completed work'
        self.agent.llm_request = AsyncMock(side_effect=[reply(initial), reply(revised)])
        self.agent.start_agent_process = AsyncMock(side_effect=[('Data found', True), ('done', True)])
        await self.agent.process('goal', None)
        context = self.agent.last_workflow_context
        self.assertEqual(context.plan[0][1], initial[0][1])
        self.assertIn('executed prefix', context.error_history[0]['message'])

    async def test_resume_rechecks_files_preserves_budget_and_refines_pending_work(self):
        target = self.root / 'pom.xml'
        target.write_text('old', encoding='utf-8')
        context = WorkflowContext('修复项目', workflow_id='grounded-resume')
        context.install_plan(investigation_plan())
        context.state = WorkflowState.READY
        context.record_success('Data found')
        context.pending_refinement = '1'
        context.planning_query_count = 2
        context.planning_observations = [self.agent.planning_tools.observe('read_file', {'path': 'pom.xml'})]
        self.agent.checkpoint_store.save(context.workflow_id, context.snapshot())
        target.write_text('new project configuration', encoding='utf-8')
        self.agent.llm_request = AsyncMock(return_value=('NO_UPDATE', ''))
        await self.agent.resume_from_checkpoint(context.workflow_id)
        restored = self.agent.last_workflow_context
        self.assertEqual(restored.planning_query_count, 2)
        self.assertTrue(restored.planning_observations[0]['stale'])
        self.assertTrue(any('new project configuration' in item.get('content', '') for item in restored.planning_observations))
        self.agent.start_agent_process.assert_awaited_once()
        self.assertEqual(self.agent.start_agent_process.await_args.args[0]['id'], '2')

    async def test_refinement_budget_survives_checkpoint(self):
        context = WorkflowContext('goal')
        context.install_plan(investigation_plan())
        context.state = WorkflowState.READY
        context.record_success('Data found')
        context.pending_refinement = '1'
        context.plan_refinement_count = context.max_plan_refinements
        restored = WorkflowContext.from_snapshot(context.snapshot())
        self.agent.llm_request = AsyncMock()
        await self.agent._refine_pending_plan(restored)
        self.agent.llm_request.assert_not_awaited()
        self.assertIsNone(restored.pending_refinement)

    async def test_skill_constraints_also_apply_to_refined_plans(self):
        from sources.skills import SkillRegistry
        skill = SkillRegistry(Path(__file__).resolve().parents[1] / 'skills').load('test-driven-code-repair')
        self.agent.active_skill = skill
        context = WorkflowContext('repair')
        context.install_plan(investigation_plan())
        context.state = WorkflowState.READY
        context.record_success('Data found')
        context.pending_refinement = '1'
        self.agent.last_workflow_context = context
        self.agent.llm_request = AsyncMock(return_value=reply(investigation_plan()))
        await self.agent._refine_pending_plan(context)
        self.assertEqual(self.agent.llm_request.await_count, 3)
        self.assertEqual(context.plan, investigation_plan())

    async def test_failure_replanning_receives_current_evidence_and_full_plan(self):
        del self.agent.update_plan
        self.agent.max_step_retries = 0
        (self.root / 'pom.xml').write_text('<project>Java</project>', encoding='utf-8')
        self.agent.llm_request = AsyncMock(side_effect=[reply(workflow.plan('1')), reply(workflow.plan('1', '2'))])
        self.agent.start_agent_process = AsyncMock(side_effect=[('request timed out', False), ('recovered', True)])
        answer, _ = await self.agent.process('repair project', None)
        self.assertEqual(answer, 'recovered')
        prompt = self.agent.memory.push.call_args_list[1].args[1]
        self.assertIn('Java', prompt)
        self.assertIn('Current complete plan', prompt)
        self.assertEqual(self.agent.last_workflow_context.replan_count, 1)

    async def test_stop_during_planning_does_not_execute_or_report_plan_failure(self):
        async def stop(*args):
            self.agent.stop = True
            return reply(workflow.plan('1'))
        self.agent.llm_request = AsyncMock(side_effect=stop)
        _, info = await self.agent.process('goal', None)
        self.assertEqual(json.loads(info)['state'], 'stopped')
        self.agent.start_agent_process.assert_not_awaited()

    async def test_exact_step_budget_can_finish_successfully(self):
        self.agent.max_total_steps = 1
        self.agent.llm_request = AsyncMock(return_value=reply(workflow.plan('1')))
        _, info = await self.agent.process('goal', None)
        self.assertEqual(json.loads(info)['state'], 'succeeded')


class PrefixProtectionTests(unittest.TestCase):
    def test_failed_recovery_cannot_rewrite_executed_nodes(self):
        context = WorkflowContext('goal')
        original = workflow.plan('1', '2')
        context.install_plan(original)
        context.cursor = 1
        revised = workflow.plan('1', '2', '3')
        revised[0][1]['task'] = 'repeat a completed side effect'
        with self.assertRaisesRegex(ValueError, 'executed prefix'):
            context.install_replanned_tail(revised)
        self.assertEqual(context.plan, original)
        self.assertEqual(context.cursor, 1)
