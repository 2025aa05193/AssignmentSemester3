from api.utils.api_context import ApiContext


class GetFlowRuns:
    """
    Detail 3 - latest runs of the deployment (runs that actually executed)
    """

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
        body = {
            "deployments": {"id": {"any_": [self.Context.Deployment["id"]]}},
            "flow_runs": {"state": {"type": {"any_": ["COMPLETED", "FAILED", "CRASHED", "RUNNING"]}}},
            "sort": "START_TIME_DESC",
            "limit": 5,
        }
        self.Context.FlowRuns = self.Context.call("POST", "/flow_runs/filter", body)

        # latest completed run is used for task runs and logs
        self.Context.LatestRun = None
        for run in self.Context.FlowRuns:
            if run["state_type"] == "COMPLETED":
                self.Context.LatestRun = run
                break
