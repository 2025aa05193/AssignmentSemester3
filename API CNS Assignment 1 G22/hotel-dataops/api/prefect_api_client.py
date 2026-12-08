"""
Sub-objective 2 - access application details through Prefect's built-in REST API.

Works against Prefect Cloud or a local Prefect server. Settings come from the
environment (or from the active Prefect profile after `prefect cloud login`):

    PREFECT_API_URL  e.g. https://api.prefect.cloud/api/accounts/<account_id>/workspaces/<workspace_id>
                     or   http://127.0.0.1:4200/api
    PREFECT_API_KEY  your Prefect Cloud API key (not needed for a local server)

Each API call is a command class (api/commands) with can_execute() and execute().

Usage:
    python api/prefect_api_client.py            # print the application details
    python api/prefect_api_client.py --trigger  # also start an ad-hoc run via the API
    python api/prefect_api_client.py --save     # also write every response to docs/api_samples/
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.commands.get_artifacts import GetArtifacts
from api.commands.get_deployment_details import GetDeploymentDetails
from api.commands.get_flow_details import GetFlowDetails
from api.commands.get_flow_runs import GetFlowRuns
from api.commands.get_run_counts import GetRunCounts
from api.commands.get_run_logs import GetRunLogs
from api.commands.get_task_runs import GetTaskRuns
from api.commands.trigger_flow_run import TriggerFlowRun
from api.commands.validate_unknown_deployment import ValidateUnknownDeployment
from api.utils.api_context import ApiContext

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "docs" / "api_samples"


def print_application_details(context):
    """
    Display the application details retrieved through the API
    """
    flow = context.Flow
    deployment = context.Deployment
    schedules = deployment.get("schedules") or []
    interval = None
    if len(schedules) > 0:
        interval = schedules[0]["schedule"].get("interval")

    print("\n================ APPLICATION DETAILS (via Prefect API) ================")
    print(f"1. Flow         : {flow['name']} (id {flow['id']}, created {flow['created'][:19]})")
    print(f"2. Deployment   : {deployment['name']} | status {deployment.get('status')} | paused {deployment.get('paused')}")
    print(f"                  schedule every {interval} s | tags {deployment.get('tags')} | entrypoint {deployment.get('entrypoint')}")
    print(f"3. Run history  : {context.RunCounts.get('completed')} completed, {context.RunCounts.get('failed')} failed/crashed, "
          f"{context.RunCounts.get('scheduled')} scheduled ahead")
    print("   Latest runs  :")
    for run in context.FlowRuns:
        print(f"     - {run['name']:<22} {run['state_name']:<10} start {str(run.get('start_time'))[:19]}  {run.get('total_run_time', 0):.1f}s")
    if context.LatestRun is not None:
        print(f"4. Task runs of '{context.LatestRun['name']}':")
        for task_run in context.TaskRuns:
            print(f"     - {task_run['name']:<32} {task_run['state_name']}")
        print(f"5. Logs         : {len(context.Logs)} log lines for '{context.LatestRun['name']}', e.g.")
        for log in context.Logs[:3]:
            print(f"     {log['timestamp'][:19]}  {log['message'][:90]}")
    print(f"6. Artifacts    : {len(context.Artifacts)} -> {sorted({a['key'] for a in context.Artifacts})}")
    if context.TriggeredRun is not None:
        print(f"7. Triggered run: {context.TriggeredRun['name']} ({context.TriggeredRun['state_type']})")
    print("=======================================================================")


def save_samples(context):
    """
    Write each request/response to docs/api_samples (lists cut to 5 items)
    """
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    for index, entry in enumerate(context.CallLog, 1):
        file_name = entry["request"]["url"].strip("/").replace("/", "_")[:60]
        body = entry["response"]["body"]
        if isinstance(body, list) and len(body) > 5:
            entry = {**entry, "response": {**entry["response"], "body": body[:5],
                                           "note": f"{len(body)} items returned, first 5 shown"}}
        (SAMPLES_DIR / f"{index:02d}_{file_name}.json").write_text(json.dumps(entry, indent=2, default=str))
    print(f"\nSaved {len(context.CallLog)} request/response samples to {SAMPLES_DIR}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trigger", action="store_true", help="create an ad-hoc flow run of the deployment")
    parser.add_argument("--save", action="store_true", help="save request/response samples to docs/api_samples")
    args = parser.parse_args()

    context = ApiContext()
    print(f"Prefect API: {context.BaseUrl}")
    if "api.prefect.cloud" in context.BaseUrl:
        print("Target     : Prefect Cloud\n")
    else:
        print("Target     : local Prefect server - run 'prefect cloud login' first to use Prefect Cloud\n")
    print("Calling APIs:")

    commands = [
        GetFlowDetails(context),
        GetDeploymentDetails(context),
        GetFlowRuns(context),
        GetTaskRuns(context),
        GetRunLogs(context),
        GetArtifacts(context),
        GetRunCounts(context),
        TriggerFlowRun(context, args.trigger),
        ValidateUnknownDeployment(context),
    ]
    for command in commands:
        if command.can_execute():
            command.execute()
        else:
            print(f"  [SKIP] {type(command).__name__} - required input is missing")

    if context.Flow is None or context.Deployment is None:
        print("\nFlow or deployment not found - run deploy.py first")
        return

    print_application_details(context)
    if args.save:
        save_samples(context)


if __name__ == "__main__":
    main()