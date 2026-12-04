"""Shared, session-scoped task ownership and idempotent execution."""
import copy
from contextlib import nullcontext
import threading
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from .executor import SimulatedGripper, TaskExecutor
from .planner import TaskPlanner

LIFETIME = 60.0
TOLERANCE = 0.02


class TaskError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class TaskManager:
    def __init__(self, owner, adapter):
        self.owner = owner
        self.adapter = adapter
        self.plans = {}
        self.executions = {}
        self.requests = {}

    def plan(self, data):
        with self.owner.plan_lock:
            with self.owner.lock:
                if self.owner.active_id:
                    raise TaskError(409, 'Another operation owns motion')
                start = self.owner.fresh_positions()
                selected = None
                registry = getattr(self.owner, 'simulated_objects', None)
                if registry and data.get('object_id') in registry.objects and 'pick_position_m' in data:
                    raise TaskError(422, 'Simulated object pick pose must be resolved server-side')
                if 'pick_position_m' not in data:
                    registry = getattr(self.owner, 'simulated_objects', None)
                    if registry is None:
                        raise TaskError(409, 'Simulated vision is disabled')
                    selected = registry.resolve(data.get('object_id'))
                    data = {**data, 'pick_position_m': selected['position_m']}
                reservation = 'task-plan:' + str(uuid4())
                self.owner.active_id = reservation
            try:
                context = self.adapter.planning_session() if hasattr(self.adapter, 'planning_session') else nullcontext()
                with context:
                    task = TaskPlanner(self.adapter).plan(
                        data.get('object_id'), data.get('pick_position_m'),
                        data.get('place_position_m'), start)
                with self.owner.lock:
                    current = self.owner.fresh_positions()
                    if any(abs(a-b) > TOLERANCE for a, b in zip(start, current)):
                        raise TaskError(409, 'Joint state changed during planning')
                    task_id = str(uuid4())
                    self.plans[task_id] = {'object_revision': selected['revision'] if selected else None, 'task': task, 'deadline': time.monotonic() + LIFETIME}
                expires = datetime.now(timezone.utc) + timedelta(seconds=LIFETIME)
                return {'task_plan_id': task_id, 'session_id': self.owner.session,
                        'status': 'planned', 'expires_at': expires.isoformat().replace('+00:00', 'Z'),
                        'stages': [{'name': s['name'], 'trajectory': s['trajectory']}
                                   for s in task['stages']]}
            finally:
                with self.owner.lock:
                    if self.owner.active_id == reservation and not getattr(self.adapter, 'poisoned', False):
                        self.owner.active_id = None

    @staticmethod
    def public(record):
        return {key: copy.deepcopy(record[key]) for key in
                ('execution_id', 'status', 'current_stage', 'completed_stages', 'error')}

    def start(self, data):
        with self.owner.plan_lock:
            return self._start(data)

    def _start(self, data):
        try:
            plan_id = str(UUID(data.get('task_plan_id')))
            request_id = str(UUID(data.get('request_id')))
        except (ValueError, TypeError, AttributeError):
            raise TaskError(422, 'task_plan_id and request_id must be UUIDs')
        with self.owner.lock:
            if request_id in self.requests:
                old = self.executions[self.requests[request_id]]
                if old['plan_id'] != plan_id:
                    raise TaskError(409, 'request_id already used with another task plan')
                return self.public(old)
            if request_id in self.owner.requests:
                raise TaskError(409, 'request_id already used by a motion execution')
            if self.owner.active_id:
                raise TaskError(409, 'Another operation owns motion')
            plan = self.plans.get(plan_id)
            if not plan:
                raise TaskError(404, 'Task plan not found')
            if time.monotonic() >= plan['deadline']:
                raise TaskError(409, 'Task plan expired')
            current = self.owner.fresh_positions()
            if plan.get('object_revision') is not None:
                obj = self.owner.simulated_objects.resolve(plan['task']['object_id'])
                if obj['revision'] != plan['object_revision'] or obj['position_m'] != plan['task']['pick_position_m']:
                    raise TaskError(409, 'Simulated object changed since planning')
            if any(abs(a-b) > TOLERANCE for a, b in zip(plan['task']['start_state'], current)):
                raise TaskError(409, 'Start state changed')
            ident = str(uuid4())
            runner = TaskExecutor(self.adapter.execution_adapter(), SimulatedGripper())
            record = {'execution_id': ident, 'plan_id': plan_id, 'status': 'accepted',
                      'current_stage': None, 'completed_stages': [], 'error': None, 'runner': runner}
            self.executions[ident] = record
            self.requests[request_id] = ident
            self.owner.active_id = ident
            threading.Thread(target=self._run, args=(record, plan['task']), daemon=True).start()
            return self.public(record)

    def _run(self, record, task):
        def stage(name, completed):
            with self.owner.lock:
                record['current_stage'] = name
                record['completed_stages'] = completed
                if record['status'] != 'cancel_requested':
                    record['status'] = 'executing'
        try:
            status, completed = record['runner'].execute(task, stage)
            with self.owner.lock:
                if record['status'] == 'unknown':
                    return
                record['status'] = status
                record['completed_stages'] = completed
                if status == 'succeeded':
                    self.owner.active_id = None
                else:
                    record['error'] = 'Task stopped; scene/gripper reconciliation required before a new execution'
                    self.owner.active_id = record['execution_id']
        except Exception as error:
            with self.owner.lock:
                record['status'] = 'unknown'
                record['error'] = str(error)

    def get(self, ident):
        with self.owner.lock:
            if ident not in self.executions:
                raise TaskError(404, 'Task execution not found')
            return self.public(self.executions[ident])

    def cancel(self, ident):
        with self.owner.lock:
            if ident not in self.executions:
                raise TaskError(404, 'Task execution not found')
            record = self.executions[ident]
            if record['status'] in ('accepted', 'executing'):
                record['status'] = 'cancel_requested'
                threading.Thread(target=self._cancel, args=(record,), daemon=True).start()
            return self.public(record)

    def _cancel(self, record):
        try:
            record['runner'].cancel()
        except Exception as error:
            with self.owner.lock:
                record['status'] = 'unknown'
                record['error'] = str(error)
