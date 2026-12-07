"""Execute a precomputed fake-hardware task through provided adapters."""
import threading


class SimulatedGripper:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True

    def open(self):
        self.closed = False


class TaskExecutor:
    def __init__(self, motion, gripper):
        self.motion = motion
        self.gripper = gripper
        self.cancelled = threading.Event()

    def cancel(self):
        self.cancelled.set()
        self.motion.cancel()

    def execute(self, plan, on_stage):
        completed = []
        if self.cancelled.is_set():
            return 'cancelled', completed
        self.motion.add_object(plan['object_id'], plan['pick_position_m'])
        for stage in plan['stages']:
            if self.cancelled.is_set():
                return 'cancelled', completed
            name = stage['name']
            on_stage(name, list(completed))
            if name == 'grasp':
                self.gripper.close()
                self.motion.attach_object(plan['object_id'])
            elif name == 'release':
                self.gripper.open()
                self.motion.detach_object(plan['object_id'], plan['place_position_m'])
            elif not stage['trajectory']:
                pass  # e.g. home when the arm is already there
            else:
                result = self.motion.execute_trajectory(stage['trajectory'])
                if result == 'cancelled':
                    return 'cancelled', completed
                if result == 'unknown':
                    return 'unknown', completed
                if result != 'succeeded':
                    return 'failed', completed
            completed.append(name)
        return 'succeeded', completed
