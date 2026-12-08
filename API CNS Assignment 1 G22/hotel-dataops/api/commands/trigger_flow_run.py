from api.utils.api_context import ApiContext


class TriggerFlowRun:
    """
    Start an ad-hoc run of the deployment through the API (expects HTTP 201)
    """

    def __init__(self, context: ApiContext, is_trigger):
        self.Context = context
        self.IsTrigger = is_trigger

    def can_execute(self):
        """
        Can execute method - only when --trigger is passed and deployment exists
        """
        if self.IsTrigger and self.Context.Deployment is not None:
            return True
        else:
            return False

    def execute(self):
        self.Context.TriggeredRun = self.Context.call(
            "POST", f"/deployments/{self.Context.Deployment['id']}/create_flow_run",
            {"parameters": {"source": "auto"}}, expected_status=201)
