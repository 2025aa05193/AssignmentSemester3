from api.utils.api_context import ApiContext


class GetDeploymentDetails:
    """
    Detail 2 - deployment, schedule, tags and entrypoint
    """

    def __init__(self, context: ApiContext):
        self.Context = context

    def can_execute(self):
        """
        Can execute method - flow must exist
        """
        if self.Context.Flow is not None:
            return True
        else:
            return False

    def execute(self):
        self.Context.Deployment = self.Context.call(
            "GET", f"/deployments/name/{ApiContext.FLOW_NAME}/{ApiContext.DEPLOYMENT_NAME}")
