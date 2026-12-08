from api.utils.api_context import ApiContext


class ValidateUnknownDeployment:
    """
    Negative test - unknown deployment name must return HTTP 404
    """

    def __init__(self, context: ApiContext):
        self.Context = context

    def can_execute(self):
        return True

    def execute(self):
        self.Context.call("GET", f"/deployments/name/{ApiContext.FLOW_NAME}/does-not-exist", expected_status=404)
