"""Opt-in, real-model paired trials. No synthetic scores or model calls without --live."""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
ARMS = {'baseline': (False, 0, 0), 'preflight': (True, 0, 0), 'grounded': (True, 4, 2)}


class CallCounter:
    """Count real tool invocations, not Planner node starts."""
    def __init__(self):
        self.calls = Counter()
        self.local = threading.local()
        self.trace = []

    def wrap(self, function, name, planning=False):
        def counted(*args, **kwargs):
            nested = getattr(self.local, 'planning', False)
            event = None
            if not nested:
                signature = hashlib.sha256(json.dumps([name, args, kwargs], sort_keys=True,
                                                       default=str).encode()).hexdigest()
                self.calls[("planning" if planning else "execution", signature)] += 1
                event = {'kind': 'planning' if planning else 'execution', 'name': name,
                         'arguments': json.loads(json.dumps([args, kwargs], default=str))}
                self.trace.append(event)
            started = time.perf_counter()
            self.local.planning = nested or planning
            try:
                result = function(*args, **kwargs)
                if event is not None:
                    event['result_preview'] = str(result)[:6000]
                return result
            except Exception as exc:
                if event is not None:
                    event['error'] = f'{type(exc).__name__}: {exc}'
                raise
            finally:
                if event is not None:
                    event['seconds'] = round(time.perf_counter() - started, 3)
                self.local.planning = nested
        return counted

    def metrics(self):
        return {
            'tool_calls': sum(self.calls.values()),
            'repeated_tool_calls': sum(max(0, count - 1) for count in self.calls.values()),
            'planning_observation_calls': sum(count for (kind, _), count in self.calls.items() if kind == 'planning'),
        }


class CountedBrowser:
    def __init__(self, browser, counter):
        self.browser, self.counter = browser, counter

    def __getattr__(self, name):
        value = getattr(self.browser, name)
        if name in ('go_to', 'fill_form'):
            return self.counter.wrap(value, 'browser.' + name)
        return value


async def trial(case, arm, manifest_dir):
    from sources.skills import SkillRegistry
    from sources.web_runtime import AgentRuntime
    with tempfile.TemporaryDirectory(prefix='planner-ab-') as folder:
        work = Path(folder) / 'work'
        shutil.copytree((manifest_dir / case['fixture']).resolve(), work)
        original_tests = {path.relative_to(work): path.read_bytes() for path in work.rglob('test_*.py')}
        protected = {name: (work / name).read_bytes() for name in case.get('protected_paths', [])}
        old_work = os.environ.get('WORK_DIR')
        os.environ['WORK_DIR'] = str(work)
        runtime = None
        started = time.perf_counter()
        counter = CallCounter()
        row = {'case_id': case['id'], 'arm': arm}
        try:
            command = [sys.executable if part == '{python}' else part for part in case['verify_command']]
            before = subprocess.run(command, cwd=work, capture_output=True, text=True,
                                    encoding='utf-8', errors='replace', timeout=60)
            row['verification_before'] = {'returncode': before.returncode,
                                          'output_tail': (before.stdout + before.stderr)[-2000:]}
            runtime = AgentRuntime(ROOT, SkillRegistry(ROOT / 'skills'))
            row.update(provider=runtime.provider.provider_name, model=runtime.provider.get_model_name())
            enabled, queries, refinements = ARMS[arm]
            planner = runtime.planner
            planner.planning_enabled = enabled
            planner.max_planning_queries = queries
            planner.max_plan_refinements = refinements
            planner.planning_tools.observe = counter.wrap(planner.planning_tools.observe, 'observe', planning=True)
            for agent_name, agent in planner.agents.items():
                for name, tool in agent.tools.items():
                    tool.execute = counter.wrap(tool.execute, agent_name + '.' + name)
                if agent_name == 'web':
                    agent.browser = CountedBrowser(agent.browser, counter)
            result = await runtime.run({'query': case['query'], 'mode': 'planner'})
            verification = subprocess.run(command, cwd=work, capture_output=True, text=True,
                                          encoding='utf-8', errors='replace', timeout=60)
            tests_unchanged = bool(original_tests) and all(
                (work / name).is_file() and (work / name).read_bytes() == data
                for name, data in original_tests.items())
            protected_unchanged = all((work / name).is_file() and (work / name).read_bytes() == data
                                      for name, data in protected.items())
            no_tests = 'Ran 0 tests' in verification.stderr or 'no tests ran' in verification.stdout.lower()
            row.update(task_correct=verification.returncode == 0 and tests_unchanged and protected_unchanged and not no_tests,
                       protected_files_unchanged=protected_unchanged,
                       tests_unchanged=tests_unchanged, workflow_status=result['status'],
                       answer=result['answer'], verification_returncode=verification.returncode,
                       verification_tail=(verification.stdout + verification.stderr)[-2000:],
                       usage=runtime.provider.get_usage())
            context = planner.last_workflow_context
            row['replan_count'] = context.replan_count if context else 0
            row['refinement_count'] = context.plan_refinement_count if context else 0
        except Exception as exc:
            row.update(task_correct=False, error=f'{type(exc).__name__}: {exc}')
        finally:
            row.update(counter.metrics(), latency_seconds=round(time.perf_counter() - started, 3))
            if runtime is not None:
                row.setdefault('usage', runtime.provider.get_usage())
                row['execution'] = runtime.snapshot()
                runtime.close()
            row['tool_trace'] = counter.trace
            if old_work is None:
                os.environ.pop('WORK_DIR', None)
            else:
                os.environ['WORK_DIR'] = old_work
        return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Actually call the configured model and execute tools')
    parser.add_argument('--cases', type=Path, default=ROOT / 'benchmarks/planner_grounding_cases.example.json')
    parser.add_argument('--output', type=Path, default=ROOT / 'tests/artifacts/planner_grounding_ab.jsonl')
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--seed', type=int, default=7)
    parser.add_argument('--arms', nargs='+', choices=list(ARMS), default=list(ARMS))
    args = parser.parse_args()
    if not args.live:
        parser.error('Use --live to opt into model API costs and execution in temporary fixture copies.')
    if args.repeats < 1:
        parser.error('--repeats must be positive')
    if Path.cwd().resolve() != ROOT:
        parser.error('Run from the repository root so config and prompts resolve consistently.')
    from dotenv import load_dotenv
    load_dotenv(ROOT / '.env')
    cases = json.loads(args.cases.read_text(encoding='utf-8'))['cases']
    # Warm up heavy optional imports before measuring individual task latency.
    from sources.agents import PlannerAgent
    tasks = [(case, arm, repeat) for repeat in range(args.repeats) for case in cases for arm in args.arms]
    random.Random(args.seed).shuffle(tasks)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', encoding='utf-8') as stream:
        for case, arm, repeat in tasks:
            row = asyncio.run(trial(case, arm, args.cases.resolve().parent))
            row['repeat'] = repeat
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
            stream.flush()
            print(case['id'], arm, row['task_correct'], row['tool_calls'])


if __name__ == '__main__':
    main()
