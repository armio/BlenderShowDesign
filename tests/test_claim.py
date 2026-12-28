"""The claim workflow: what a comment does to a task, what the script asks of the API, and the workflow file."""

import http.server
import importlib.util
import json
import re
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "claim.yml"

_spec = importlib.util.spec_from_file_location("claim", ROOT / "tools" / "claim.py")
claim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(claim)

REPOSITORY = "acme-example/widgets"
FREE = "https://github.com/acme-example/widgets/issues?q=is%3Aissue+is%3Aopen+label%3Atask+no%3Aassignee"
TOKEN = "invented-token-0123456789"


def issue(state="open", labels=("task",), assignees=(), **more):
    return {
        "number": 7,
        "state": state,
        "labels": [{"name": name} for name in labels],
        "assignees": [{"login": login} for login in assignees],
        **more,
    }


def decide(text, task=None, writer="ada-example"):
    action, reply = claim.decide(text, writer, issue() if task is None else task, REPOSITORY)
    if reply is not None:
        assert "@" not in reply and "!" not in reply
        assert claim.command(reply) is None
    return action, reply


# The rows of the table


def test_claim_of_a_free_task_assigns_the_writer():
    action, reply = decide("/claim")
    assert action == "assign"
    assert "yours" in reply
    assert "draft pull request" in reply
    assert "`Closes #7`" in reply
    assert "`/release`" in reply


def test_claim_of_ones_own_task_does_nothing():
    action, reply = decide("/claim", issue(assignees=["Ada-Example"]))
    assert action is None
    assert reply == "It is yours already."


def test_claim_of_a_taken_task_says_who_has_it():
    action, reply = decide("/claim", issue(assignees=["bo-example", "cy-example"]))
    assert action is None
    assert "`bo-example` and `cy-example` have it" in reply
    assert FREE in reply
    assert "30 days" in reply


def test_claim_of_an_issue_that_is_no_task():
    action, reply = decide("/claim", issue(labels=["bug"]))
    assert action is None
    assert "not on the task list" in reply
    assert "maintainer" in reply


def test_claim_finds_the_task_label_among_others():
    action, _ = decide("/claim", issue(labels=["bug", "task", "help wanted"]))
    assert action == "assign"


@pytest.mark.parametrize(
    "labels, assignees",
    [(["tasks"], []), (["subtask", "bug"], []), ([], ["ada-example"]), (["bug"], ["bo-example"])],
)
def test_claim_needs_the_label_itself_whoever_is_assigned(labels, assignees):
    action, reply = decide("/claim", issue(labels=labels, assignees=assignees))
    assert action is None
    assert "not on the task list" in reply


def test_claim_names_the_issues_own_number():
    assert "`Closes #412`" in decide("/claim", issue(number=412))[1]


@pytest.mark.parametrize("task", [issue(state="closed"), issue(state="closed", assignees=["ada-example"], labels=[])])
def test_claim_of_a_closed_issue(task):
    action, reply = decide("/claim", task)
    assert action is None
    assert "closed" in reply


@pytest.mark.parametrize("state, labels", [("open", ["task"]), ("closed", ["task"]), ("open", []), ("closed", [])])
def test_release_of_ones_own_task(state, labels):
    action, reply = decide("/release", issue(state=state, labels=labels, assignees=["Ada-Example"]))
    assert action == "unassign"
    assert reply == "It is free again."


def test_release_says_who_still_has_it():
    action, reply = decide("/release", issue(assignees=["ada-example", "bo-example"]))
    assert action == "unassign"
    assert reply == "`bo-example` still has it."


@pytest.mark.parametrize("assignees", [[], ["bo-example"]])
def test_release_of_a_task_that_is_not_the_writers(assignees):
    action, reply = decide("/release", issue(assignees=assignees))
    assert action is None
    assert "not yours" in reply
    assert "nothing to give back" in reply


@pytest.mark.parametrize("text", ["/claim", "/release", "hello"])
def test_nothing_on_a_pull_request(text):
    assert decide(text, issue(assignees=["ada-example"], pull_request={"url": "x"})) == (None, None)


# What counts as a command


@pytest.mark.parametrize(
    "text, expected",
    [
        ("/claim", "claim"),
        ("/CLAIM", "claim"),
        ("/Release", "release"),
        ("   /claim \t ", "claim"),
        ("/claim\r\n", "claim"),
        ("Hello.\r\n\r\n/release\r\nThanks.", "release"),
        ("I would like this.\n/claim", "claim"),
        ("/claim\n/release", "claim"),
        ("/release\n/claim", "release"),
        ("```\ncode\n```\n/claim", "claim"),
        ("```/claim```\n/release", "release"),
        ("> /claim\n/release", "release"),
        ("> /claim", None),
        ("Can I /claim this?", None),
        ("/claim please", None),
        ("/claimed", None),
        ("/ claim", None),
        ("claim", None),
        ("`/claim`", None),
        ("```\n/claim\n```", None),
        ("~~~text\r\n/claim\r\n~~~", None),
        ("````\n```\n/claim\n````", None),
        ("```\n/claim", None),
        ("```\n``` not the end\n/claim\n```", None),
        ("```\n```python\n/claim", None),
        # A fence behind a list mark, nested ones too.
        ("- ```\n  /claim\n  ```", None),
        ("* ~~~\n/claim\n~~~", None),
        ("+ ```python\n  /claim\n  ```", None),
        ("1. ```\n   /claim\n   ```", None),
        ("12) ```\n    /claim\n    ```", None),
        ("- - ```\n    /claim\n    ```", None),
        ("- one\n  1. ```\n     /claim\n     ```", None),
        ("- ```\n  code\n  ```\n/claim", "claim"),
        ("1. - ```\n     code\n     ```\n/release", "release"),
        ("```\n- ```\n/claim\n```", None),
        # Any white space is space.
        ("\u00a0/claim\u00a0", "claim"),
        ("/release\u3000", "release"),
        ("\u2003\f/Claim \u202f\r\n", "claim"),
        ("\u00a0/claim please", None),
        ("", None),
        (None, None),
    ],
)
def test_command(text, expected):
    assert claim.command(text) == expected
    if expected is None:
        assert decide(text) == (None, None)


# main() against an API on this machine


class Api(http.server.ThreadingHTTPServer):
    """Plays the API: `answers` maps (method, path) to (status, body); every request is kept."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.answers = {}
        self.requests = []


class Handler(http.server.BaseHTTPRequestHandler):
    def answer(self):
        data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.server.requests.append((self.command, self.path, self.headers, json.loads(data) if data else None))
        answer = self.server.answers.get((self.command, self.path), (404, {"message": "Not Found"}))
        if answer is None:  # hang up without a word
            return
        if answer == "cut off":
            self.send_response(200)
            self.send_header("Content-Length", "100")
            self.end_headers()
            self.wfile.write(b"{")
            return
        status, body, *location = answer
        payload = json.dumps(body).encode()
        self.send_response(status)
        if location:
            self.send_header("Location", location[0])
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = do_DELETE = answer

    def log_message(self, *args):
        pass


ISSUE = "/repos/acme-example/widgets/issues/7"


@pytest.fixture
def api():
    with Api() as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        yield server
        server.shutdown()
        thread.join()


@pytest.fixture
def run(api, tmp_path, monkeypatch):
    def run(body="/claim", number=7, user_type="User", event_issue=None, url=None):
        event = {
            "action": "created",
            "issue": {**(event_issue or issue()), "number": number},
            "comment": {"body": body, "user": {"login": "ada-example", "type": user_type}},
        }
        path = tmp_path / "event.json"
        path.write_text(json.dumps(event), encoding="utf-8")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(path))
        monkeypatch.setenv("GITHUB_TOKEN", TOKEN)
        monkeypatch.setenv("GITHUB_API_URL", url or f"http://127.0.0.1:{api.server_port}")
        monkeypatch.setenv("GITHUB_REPOSITORY", REPOSITORY)
        monkeypatch.setenv("no_proxy", "127.0.0.1")
        return claim.main()

    return run


def calls(api):
    return [(method, path) for method, path, _, _ in api.requests]


def test_main_assigns_and_replies(api, run):
    api.answers = {
        ("GET", ISSUE): (200, issue()),
        ("POST", ISSUE + "/assignees"): (201, issue(assignees=["Ada-Example"])),
        ("POST", ISSUE + "/comments"): (201, {}),
    }
    assert run() == 0
    assert calls(api) == [("GET", ISSUE), ("POST", ISSUE + "/assignees"), ("POST", ISSUE + "/comments")]
    assert all(headers["Authorization"] == f"Bearer {TOKEN}" for _, _, headers, _ in api.requests)
    assert api.requests[1][3] == {"assignees": ["ada-example"]}
    assert "It is yours" in api.requests[2][3]["body"]


def test_main_unassigns_and_replies(api, run):
    api.answers = {
        ("GET", ISSUE): (200, issue(assignees=["ada-example", "bo-example"])),
        ("DELETE", ISSUE + "/assignees"): (200, issue(assignees=["bo-example"])),
        ("POST", ISSUE + "/comments"): (201, {}),
    }
    assert run("/release") == 0
    assert calls(api) == [("GET", ISSUE), ("DELETE", ISSUE + "/assignees"), ("POST", ISSUE + "/comments")]
    assert api.requests[1][3] == {"assignees": ["ada-example"]}
    assert api.requests[2][3] == {"body": "`bo-example` still has it."}


def test_main_goes_by_the_issue_as_it_is_now(api, run):
    api.answers = {
        ("GET", ISSUE): (200, issue(assignees=["bo-example"])),
        ("POST", ISSUE + "/comments"): (201, {}),
    }
    assert run(event_issue=issue()) == 0
    assert calls(api) == [("GET", ISSUE), ("POST", ISSUE + "/comments")]
    assert "`bo-example` has it" in api.requests[1][3]["body"]
    assert FREE in api.requests[1][3]["body"]


def test_main_says_so_when_the_assignee_is_ignored(api, run):
    api.answers = {
        ("GET", ISSUE): (200, issue()),
        ("POST", ISSUE + "/assignees"): (201, issue()),
        ("POST", ISSUE + "/comments"): (201, {}),
    }
    assert run() == 1
    assert calls(api)[-1] == ("POST", ISSUE + "/comments")
    reply = api.requests[-1][3]["body"]
    assert "did not work" in reply and "maintainer" in reply
    assert "yours" not in reply


def test_main_stays_silent_without_a_command(api, run):
    api.answers = {("GET", ISSUE): (200, issue())}
    assert run("Who would /claim this?") == 0
    assert calls(api) == [("GET", ISSUE)]


@pytest.mark.parametrize("more", [{"user_type": "Bot"}, {"event_issue": issue(pull_request={"url": "x"})}])
def test_main_asks_nothing_for_a_bot_or_a_pull_request(api, run, more):
    assert run(**more) == 0
    assert calls(api) == []


@pytest.mark.parametrize("number", ["7", "7/../8", 7.5, True, None, 0, -7])
def test_main_refuses_a_number_that_is_not_whole(api, run, number, capsys):
    assert run(number=number) == 1
    assert calls(api) == []
    assert "issue number" in capsys.readouterr().err


@pytest.mark.parametrize(
    "failing, status",
    [(("GET", ISSUE), 500), (("POST", ISSUE + "/assignees"), 403), (("POST", ISSUE + "/comments"), 410)],
)
def test_main_names_a_failed_request_and_not_the_token(api, run, capsys, failing, status):
    api.answers = {
        ("GET", ISSUE): (200, issue()),
        ("POST", ISSUE + "/assignees"): (201, issue(assignees=["ada-example"])),
        ("POST", ISSUE + "/comments"): (201, {}),
        failing: (status, {"message": "no"}),
    }
    assert run() == 1
    assert calls(api)[-1] == failing
    output = capsys.readouterr()
    assert f"{failing[0]} {failing[1]}" in output.err and str(status) in output.err
    assert TOKEN not in output.out + output.err


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
@pytest.mark.parametrize(
    "body, failing",
    [
        ("/claim", ("POST", ISSUE + "/assignees")),
        ("/claim", ("POST", ISSUE + "/comments")),
        ("/release", ("DELETE", ISSUE + "/assignees")),
    ],
)
def test_main_follows_no_redirect_of_a_change(api, run, capsys, body, failing, code):
    api.answers = {
        ("GET", ISSUE): (200, issue(assignees=["ada-example"] if body == "/release" else [])),
        ("POST", ISSUE + "/assignees"): (201, issue(assignees=["ada-example"])),
        ("POST", ISSUE + "/comments"): (201, {}),
        failing: (code, {}, "/elsewhere"),
        ("GET", "/elsewhere"): (200, issue(assignees=["ada-example"])),
    }
    assert run(body) == 1
    assert calls(api)[-1] == failing
    output = capsys.readouterr()
    assert f"{failing[0]} {failing[1]} failed: {code}" in output.err
    assert TOKEN not in output.out + output.err


@pytest.mark.parametrize(
    "answer",
    [
        [],
        None,
        "text",
        {},
        {**issue(), "assignees": None},
        {**issue(), "assignees": ["ada-example"]},
        {**issue(), "assignees": [{}]},
        {**issue(), "labels": [{"name": None}]},
        {key: value for key, value in issue().items() if key != "assignees"},
        {key: value for key, value in issue().items() if key != "labels"},
        {key: value for key, value in issue().items() if key != "state"},
        {key: value for key, value in issue().items() if key != "number"},
    ],
)
def test_main_names_an_issue_of_another_shape(api, run, capsys, answer):
    api.answers = {("GET", ISSUE): (200, answer)}
    assert run() == 1
    assert calls(api) == [("GET", ISSUE)]
    assert f"GET {ISSUE} failed" in capsys.readouterr().err


@pytest.mark.parametrize("answer", [[], None, {}, {"assignees": [None]}])
@pytest.mark.parametrize("body, method", [("/claim", "POST"), ("/release", "DELETE")])
def test_main_names_a_change_answered_in_another_shape(api, run, capsys, body, method, answer):
    api.answers = {
        ("GET", ISSUE): (200, issue(assignees=["ada-example"] if body == "/release" else [])),
        (method, ISSUE + "/assignees"): (200, answer),
    }
    assert run(body) == 1
    assert calls(api)[-1] == (method, ISSUE + "/assignees")
    assert f"{method} {ISSUE}/assignees failed" in capsys.readouterr().err


@pytest.mark.parametrize("answer", [[], None])
def test_main_names_a_comment_answered_in_another_shape(api, run, capsys, answer):
    api.answers = {("GET", ISSUE): (200, issue(state="closed")), ("POST", ISSUE + "/comments"): (201, answer)}
    assert run() == 1
    assert f"POST {ISSUE}/comments failed" in capsys.readouterr().err


def test_main_says_so_when_the_removal_is_ignored(api, run, capsys):
    api.answers = {
        ("GET", ISSUE): (200, issue(assignees=["ada-example"])),
        ("DELETE", ISSUE + "/assignees"): (200, issue(assignees=["Ada-Example"])),
        ("POST", ISSUE + "/comments"): (201, {}),
    }
    assert run("/release") == 1
    assert calls(api)[-1] == ("POST", ISSUE + "/comments")
    reply = api.requests[-1][3]["body"]
    assert "Giving it back did not work" in reply and "maintainer" in reply
    assert "free" not in reply
    assert "removal was not accepted" in capsys.readouterr().err


def test_main_names_a_request_to_an_address_that_refuses(run, capsys):
    # Bound and not listening: a connection to it is refused.
    with socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))
        assert run(url=f"http://127.0.0.1:{closed.getsockname()[1]}") == 1
    output = capsys.readouterr()
    assert f"GET {ISSUE} failed: URLError" in output.err
    assert TOKEN not in output.out + output.err


def test_the_program_ends_with_the_status(tmp_path):
    event = {"comment": {"body": "/claim", "user": {"login": "ada-example", "type": "User"}}, "issue": {"number": 7}}
    (tmp_path / "event.json").write_text(json.dumps(event), encoding="utf-8")
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{free.getsockname()[1]}"
    done = subprocess.run(
        [sys.executable, ROOT / "tools" / "claim.py"], capture_output=True, text=True, timeout=60,
        env={"GITHUB_EVENT_PATH": str(tmp_path / "event.json"), "GITHUB_API_URL": address,
             "GITHUB_REPOSITORY": REPOSITORY, "GITHUB_TOKEN": TOKEN},
    )
    assert done.returncode == 1
    assert "GET /repos/acme-example/widgets/issues/7 failed" in done.stderr
    assert TOKEN not in done.stdout + done.stderr


@pytest.mark.parametrize("answer", [None, "cut off"])
def test_main_names_a_request_that_gets_no_whole_answer(api, run, capsys, answer):
    api.answers = {("GET", ISSUE): answer}
    assert run() == 1
    assert f"GET {ISSUE} failed" in capsys.readouterr().err


def test_main_does_not_print_a_token_that_cannot_be_sent(api, run, monkeypatch, capsys):
    monkeypatch.setattr(sys.modules[__name__], "TOKEN", TOKEN + "\nsecond-line")
    assert run() == 1
    output = capsys.readouterr()
    assert f"GET {ISSUE} failed" in output.err
    assert "invented-token" not in output.out + output.err
    assert "second-line" not in output.out + output.err


def test_main_does_not_send_the_token_on_to_a_redirect(api, run):
    api.answers = {("GET", ISSUE): (302, {}, "/elsewhere"), ("GET", "/elsewhere"): (200, issue(state="closed"))}
    assert run("hello") == 0
    assert calls(api) == [("GET", ISSUE), ("GET", "/elsewhere")]
    assert api.requests[1][2]["Authorization"] is None


# The workflow file, read as text


def flat(text):
    return " ".join(text.split())


def test_workflow_runs_on_new_comments_only():
    text = WORKFLOW.read_text(encoding="utf-8")
    # All that stands under `on:`, up to the next key at the left margin.
    blocks = re.findall(r"^on:(.*?)(?=^[^\s#])", text, re.M | re.S)
    assert [flat(block) for block in blocks] == ["issue_comment: types: [created]"]


def test_workflow_permissions():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert text.count("permissions:") == 1
    assert "\npermissions:\n  contents: read\n  issues: write\n\n" in text


def test_workflow_job_starts_for_a_command_on_an_issue_from_a_person():
    text = WORKFLOW.read_text(encoding="utf-8")
    conditions = re.findall(r"^    if:(.*?)(?=^ {0,4}\S)", text, re.M | re.S)
    assert [flat(condition) for condition in conditions] == [
        ">- !github.event.issue.pull_request && github.event.comment.user.type != 'Bot' && "
        "(contains(github.event.comment.body, '/claim') || contains(github.event.comment.body, '/release'))"
    ]


def test_workflow_job():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "group: claim-${{ github.event.issue.number }}" in text
    assert "cancel-in-progress: false" in text
    assert "queue: max" in text
    assert "persist-credentials: false" in text
    assert "timeout-minutes: 5" in text


def test_workflow_puts_no_visitors_value_in_a_run_line():
    text = WORKFLOW.read_text(encoding="utf-8")
    lines = text.splitlines()
    runs = []
    for i, line in enumerate(lines):
        if found := re.match(r"( *(?:- )?)run:", line):
            # The line and whatever is indented deeper than the key `run`.
            runs.append(line)
            for more in lines[i + 1 :]:
                if more.strip() and len(more) - len(more.lstrip(" ")) <= len(found[1]):
                    break
                runs.append(more)
    assert flat("\n".join(runs)) == "- run: python tools/claim.py"
    assert set(re.findall(r"\$\{\{ *(.*?) *\}\}", text)) == {"github.event.issue.number", "github.token"}
