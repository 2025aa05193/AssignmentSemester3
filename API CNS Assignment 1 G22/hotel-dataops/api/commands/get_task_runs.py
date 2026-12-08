from api.utils.api_context import ApiContext


class GetTaskRuns:
    """
    Detail 4 - state of each task in the latest completed run
    """

    def __init__(self, context: ApiContext):
        self.Context = context

    def can_execute(self):
        """
        Can execute method - a completed run must exist
        """
        if self.Context.LatestRun is not None:
            return True
        else:
            return False

    def execute(self):
        body = {"flow_runs": {"id": {"any_": [self.Context.LatestRun["id"]]}}, "sort": "EXPECTED_START_TIME_ASC"}
        self.Context.TaskRuns = self.Context.call("POST", "/task_runs/filter", body)
