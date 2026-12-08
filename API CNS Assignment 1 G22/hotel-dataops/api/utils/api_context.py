import os

import requests


class ApiContext:
    """
    Shared context for the API commands: connection to the Prefect API,
    the results of each call and the log of requests/responses
    """

    FLOW_NAME = "hotel-cancellation-dataops-pipeline"
    DEPLOYMENT_NAME = "hotel-every-2-min"
    ARTIFACT_PREFIX = "hotel-"

    def __init__(self, is_write_log=True):
        self.IsWriteLog = is_write_log
        self.BaseUrl = (self.get_prefect_setting("PREFECT_API_URL") or "http://127.0.0.1:4200/api").rstrip("/")
        self.Session = requests.Session()
        self.Session.headers.update({"Content-Type": "application/json"})
        api_key = self.get_prefect_setting("PREFECT_API_KEY")
        if api_key:
            self.Session.headers["Authorization"] = f"Bearer {api_key}"

        self.CallLog = []
        self.TestResults = []

        # results filled by the commands
        self.Flow = None
        self.Deployment = None
        self.FlowRuns = []
        self.LatestRun = None
        self.TaskRuns = []
        self.Logs = []
        self.Artifacts = []
        self.RunCounts = {}
        self.TriggeredRun = None

    def get_prefect_setting(self, name):
        """
        Read setting from environment, otherwise from the active Prefect profile
        (filled by 'prefect cloud login'), using Prefect's own settings module
        """
        value = os.getenv(name)
        if value:
            return value
        try:
            from prefect.settings import get_current_settings
            settings = get_current_settings()
            if name == "PREFECT_API_URL" and settings.api.url:
                return str(settings.api.url)
            if name == "PREFECT_API_KEY" and settings.api.key is not None:
                return settings.api.key.get_secret_value()
        except Exception as ex:
            self.write_log(f"Could not read Prefect profile :: {ex}")
        return None

    def call(self, method, path, body=None, expected_status=200):
        """
        Call the Prefect API, check the HTTP status code and keep request/response for the documentation
        """
        response = self.Session.request(method, f"{self.BaseUrl}{path}", json=body, timeout=30)
        if response.status_code == expected_status:
            result = "PASS"
        else:
            result = "FAIL"
        self.write_log(f"  [{result}] {method} {path} -> HTTP {response.status_code} (expected {expected_status})")

        data = None
        if response.content:
            data = response.json()
        self.TestResults.append({"method": method, "path": path, "status": response.status_code,
                                 "expected": expected_status, "result": result})
        self.CallLog.append({"request": {"method": method, "url": path, "body": body},
                             "response": {"status": response.status_code, "body": data}})
        if result == "FAIL":
            raise Exception(f"{method} {path} returned HTTP {response.status_code}, expected {expected_status}")
        return data

    def write_log(self, message):
        if self.IsWriteLog:
            print(message)