"""Answer `/claim` and `/release` in an issue comment, for .github/workflows/claim.yml."""

import http.client
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

FENCE = re.compile(r"[ \t]*(`{3,}(?=[^`]*$)|~{3,})")
# A block may also open behind one or more list marks; it does not close behind one.
OPENING = re.compile(r"(?:[ \t]*(?:[-*+]|[0-9]{1,9}[.)])(?=[ \t]))*" + FENCE.pattern)

# What an answer of the API must hold: a dict names its keys, a list what each of its items is.
ASSIGNEES = {"assignees": [{"login": str}]}
ISSUE = {"number": int, "state": str, "labels": [{"name": str}], **ASSIGNEES}


def command(text):
    """"claim" or "release" from the first line of the comment that is nothing but that command, else None."""
    fence = None
    for line in (text or "").split("\n"):
        line = line.rstrip("\r")
        match = (FENCE if fence else OPENING).match(line)
        if fence:
            # A block of code ends at a run of the same mark, at least as long, with nothing after it.
            if match and match[1].startswith(fence) and not line[match.end() :].strip():
                fence = None
        elif match:
            fence = match[1]
        elif line.strip().lower() in ("/claim", "/release"):
            return line.strip().lower()[1:]
    return None


def names(logins):
    quoted = [f"`{login}`" for login in logins]
    return quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " and " + quoted[-1]


def decide(text, login, issue, repository):
    """What to do, "assign", "unassign" or None, and the reply or None."""
    wanted = command(text)
    if wanted is None or "pull_request" in issue:
        return None, None
    assignees = [assignee["login"] for assignee in issue["assignees"]]
    others = [name for name in assignees if name.lower() != login.lower()]
    assigned = len(others) < len(assignees)

    if wanted == "release":
        if not assigned:
            return None, "It is not yours, so there is nothing to give back."
        if others:
            return "unassign", f"{names(others)} still {'has' if len(others) == 1 else 'have'} it."
        return "unassign", "It is free again."

    if issue["state"] == "closed":
        return None, "This issue is closed."
    if "task" not in [label["name"] for label in issue["labels"]]:
        return None, "This is not on the task list yet; a maintainer adds it."
    if assigned:
        return None, "It is yours already."
    if others:
        free = f"https://github.com/{repository}/issues?q=is%3Aissue+is%3Aopen+label%3Atask+no%3Aassignee"
        return None, (
            f"{names(others)} {'has' if len(others) == 1 else 'have'} it; the [task list]({free}) has others. "
            "If nothing has been heard for 30 days, ask here."
        )
    return "assign", (
        f"It is yours. Open a draft pull request early and write `Closes #{issue['number']}` in it; "
        "a comment with `/release` gives it back."
    )


class Failed(Exception):
    """A request that did not succeed. The message never holds the token."""


def fits(value, shape):
    if isinstance(shape, dict):
        return isinstance(value, dict) and all(key in value and fits(value[key], shape[key]) for key in shape)
    if isinstance(shape, list):
        return isinstance(value, list) and all(fits(item, shape[0]) for item in value)
    return isinstance(value, shape)


class GetRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect of a GET only: any other request that is redirected has failed."""

    def redirect_request(self, req, *args):
        return super().redirect_request(req, *args) if req.get_method() == "GET" else None


def request(method, path, body=None, shape={}):
    """One call of the API; the decoded answer, which has at least the given shape."""
    call = urllib.request.Request(
        os.environ["GITHUB_API_URL"] + path,
        data=None if body is None else json.dumps(body).encode(),
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "claim-script",
            "X-GitHub-Api-Version": "2026-03-10",
        },
    )
    # Not sent on to wherever a redirect points.
    call.add_unredirected_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    try:
        with urllib.request.build_opener(GetRedirects).open(call, timeout=30) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as error:
        raise Failed(f"{method} {path} failed: {error.code}") from None
    except (OSError, http.client.HTTPException, ValueError) as error:
        # Only the kind of error: its text can quote a header.
        raise Failed(f"{method} {path} failed: {type(error).__name__}") from None
    if not fits(answer, shape):
        raise Failed(f"{method} {path} failed: the answer is not of the expected shape")
    return answer


def handle(event):
    """Act on one new comment; the exit status."""
    comment = event["comment"]
    if comment["user"]["type"] == "Bot" or "pull_request" in event["issue"]:
        return 0
    number = event["issue"]["number"]
    if type(number) is not int or number <= 0:
        print("The issue number in the event is not a whole number.", file=sys.stderr)
        return 1
    login = comment["user"]["login"]
    repository = urllib.parse.quote(os.environ["GITHUB_REPOSITORY"])
    path = f"/repos/{repository}/issues/{number}"

    # Afresh: the event holds the issue as it was when the comment was written.
    action, reply = decide(comment["body"], login, request("GET", path, shape=ISSUE), repository)
    status = 0
    if action:
        assign = action == "assign"
        method = "POST" if assign else "DELETE"
        answer = request(method, path + "/assignees", {"assignees": [login]}, ASSIGNEES)
        # An assignee, or a removal, that is not accepted is left out without an error.
        if (login.lower() in [assignee["login"].lower() for assignee in answer["assignees"]]) != assign:
            reply = f"{'Assigning you' if assign else 'Giving it back'} did not work; a maintainer will see to it."
            status = 1
            print(f"The {'assignee' if assign else 'removal'} was not accepted on issue {number}.", file=sys.stderr)
    if reply is not None:
        request("POST", path + "/comments", {"body": reply})
    return status


def main():
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as file:
        event = json.load(file)
    try:
        return handle(event)
    except Failed as failure:
        print(failure, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
