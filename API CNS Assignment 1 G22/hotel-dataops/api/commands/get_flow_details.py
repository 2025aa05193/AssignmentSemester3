from api.utils.api_context import ApiContext


class GetFlowDetails:
    """
    Detail 1 - flow registered in Prefect
    """

    def __init__(self, context: ApiContext):
        self.Context = context

    def can_execute(self):
        return True

    def execute(self):
        flows = self.Context.call("POST", "/flows/filter", {"flows": {"name": {"any_": [ApiContext.FLOW_NAME]}}})
        if len(flows) > 0:
            self.Context.Flow = flows[0]
        else:
            self.Context.Flow = None
