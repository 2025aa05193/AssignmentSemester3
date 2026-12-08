from api.utils.api_context import ApiContext


class GetArtifacts:
    """
    Detail 6 - EDA results published by the pipeline as artifacts
    """

    def __init__(self, context: ApiContext):
        self.Context = context

    def can_execute(self):
        return True

    def execute(self):
        body = {"artifacts": {"key": {"like_": ApiContext.ARTIFACT_PREFIX}}, "sort": "CREATED_DESC", "limit": 20}
        self.Context.Artifacts = self.Context.call("POST", "/artifacts/filter", body)
