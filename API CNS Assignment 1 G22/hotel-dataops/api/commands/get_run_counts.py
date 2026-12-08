from api.utils.api_context import ApiContext


class GetRunCounts:
    """
    Detail 7 - number of completed, failed and upcoming runs
    """

    STATE_GROUPS = {
        "completed": ["COMPLETED"],
        "failed": ["FAILED", "CRASHED"],
        "scheduled": ["SCHEDULED"],
    }

    def __init__(self, context: ApiContext):
        self.Context = context

    def can_execute(self):
        """
        Can execute method - deployment must exist
        """
        if self.Context.Deployment is not None:
            return True
        else:
            return False

    def execute(self):
        for group_name, states in self.STATE_GROUPS.items():
            body = {"deployments": {"id": {"any_": [self.Context.Deployment["id"]]}},
                    "flow_runs": {"state": {"type": {"any_": states}}}}
            self.Context.RunCounts[group_name] = self.Context.call("POST", "/flow_runs/count", body)
