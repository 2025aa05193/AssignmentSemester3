from api.utils.api_context import ApiContext


class GetRunLogs:
    """
    Detail 5 - log lines of the latest completed run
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
        body = {"logs": {"flow_run_id": {"any_": [self.Context.LatestRun["id"]]}}, "sort": "TIMESTAMP_ASC", "limit": 200}
        self.Context.Logs = self.Context.call("POST", "/logs/filter", body)
