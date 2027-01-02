"""action-report-check (the neckbeard GitHub Action): say when a plugin's committed report and badge file do not match this commit.

Inputs reach it through the environment (action.yml's env:, and GITHUB_*): NB_INPUT_PATH, NB_INPUT_REPORT, NB_INPUT_REPO,
NB_INPUT_FAIL, GITHUB_WORKSPACE, GITHUB_REPOSITORY, GITHUB_EVENT_NAME, and the files GITHUB_OUTPUT and GITHUB_STEP_SUMMARY.
It reads the commit that is checked out, from a git clone in a temporary folder, with the global and system git config off; the
report is made by the vet in this folder's tree, never by one from the checkout. Nothing is written in the checkout, nothing is
commented or committed. Results: fresh, differs, missing, unchecked. Exit: 0, or 1 for any but fresh when fail is true; 2 for a
setup mistake (an ::error:: line). Run through tools/action-report-check, which checks python3."""
import json, os, re, shlex, shutil, signal, subprocess, sys, tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)   # python3 -I leaves out the script's folder; this is the Action's own, never the checkout's
from report_compare import badge_differs, report_difference

NB = os.path.dirname(HERE)
REPORT_DEFAULT, BADGE_NAME = "docs/neckbeard-report.md", "neckbeard-badge.json"
REPO_FORM = re.compile(r"https://github\.com/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")
HEADER = re.compile(r"^`\d{4}-\d{2}-\d{2}` · (?:\[([^\]]+)\]\((https://github\.com/[^)\s]+)\)|(\S+))"
                    r"(?: (?!@ )(\S+))?(?: @ `([^`]+)`)? · made by neckbeard (\S+)\s*$")
OLD_HEADER = re.compile(r"^`\d{4}-\d{2}-\d{2}` · neckbeard \S+ · ")   # before 2.0.0: the version comes first
LABEL = re.compile(r"[A-Za-z0-9._-]+")
BAD_EVENTS = ("pull_request_target", "workflow_run", "issue_comment")
GIT_ENV_OFF = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0", "GIT_ATTR_NOSYSTEM": "1"}


class Setup(Exception):
    """A setup mistake: the step stops with an error."""


class Unchecked(Exception):
    """A case the Action can't judge. `label` is the commit or tag the report's header named, when it got that far."""

    def __init__(self, why, label=None):
        super().__init__(why)
        self.label = label


def clean(text, colons=False):
    """TEXT safe to print: control characters and bytes that are not UTF-8 become ?, and :: is pulled apart unless COLONS."""
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "?", str(text).encode("utf-8", "replace").decode("utf-8"))
    return text if colons else text.replace("::", ": :")


def data(text, colons=False):
    return clean(text, colons).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def prop(text):
    return data(text).replace(":", "%3A").replace(",", "%2C")


def md(text):
    return re.sub(r"([\\`*_{}\[\]<>()#+!|~&])", r"\\\1", clean(text).replace("\r", " ").replace("\n", " "))


def cut(text, n=100):
    text = clean(text).replace("\r", " ").replace("\n", " ")
    return text if len(text) <= n else text[:n] + "..."


def git(args, cwd=None, home=None, safe=None):
    env = dict(os.environ, **GIT_ENV_OFF, HOME=home or os.devnull)
    pre = ["-c", f"safe.directory={safe}"] if safe else []
    return subprocess.run(["git", *pre, "-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false", *args],
                          cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")


def inputs():
    env = os.environ
    for name in ("NB_INPUT_PATH", "NB_INPUT_REPORT", "NB_INPUT_REPO", "NB_INPUT_FAIL"):
        if re.search(r"[\x00-\x1f\x7f]", env.get(name, "")):
            raise Setup(f"{name[9:].lower()} holds a control character")
    path = env.get("NB_INPUT_PATH", "") or "."
    fail = env.get("NB_INPUT_FAIL", "") or "false"
    repo = env.get("NB_INPUT_REPO", "") or "https://github.com/" + env.get("GITHUB_REPOSITORY", "")
    if fail not in ("true", "false"):
        raise Setup("fail must be true or false")
    if not REPO_FORM.fullmatch(repo) or repo.endswith(".git"):
        raise Setup("repo must be https://github.com/<owner>/<name>")
    for label, value in (("path", path), ("report", env.get("NB_INPUT_REPORT", ""))):
        if value.startswith("/") or value.startswith("\\") or ".." in value.replace("\\", "/").split("/"):
            raise Setup(f"{label} must stay inside the repo: a folder or file from its root, with no .. or leading /")
    path = os.path.normpath(path)
    report = os.path.normpath(env.get("NB_INPUT_REPORT", "") or os.path.join(path, REPORT_DEFAULT))
    return path, report, repo, fail == "true"


def inside(root, rel):
    """REL's real path under ROOT (symlinks followed), or Setup when it leaves."""
    real_root = os.path.realpath(root)
    real = os.path.realpath(os.path.join(root, rel))
    if real != real_root and not real.startswith(real_root + os.sep):
        raise Setup(f"{clean(rel)} leaves the repo by a symlink")
    return real


def no_links_out(root, rel):
    """Setup mistake when any symlink below the folder REL leads out of the repo: vet reads every file there."""
    for here, dirs, files in os.walk(os.path.join(root, rel), followlinks=False):
        for name in dirs + files:
            full = os.path.join(here, name)
            if os.path.islink(full):
                inside(root, os.path.relpath(full, root))


def read_file(root, rel):
    """(bytes or None when it is not there). A path that leaves the repo is a setup mistake; nothing is opened first."""
    real = inside(root, rel)
    if not os.path.isfile(real):
        return None
    with open(real, "rb") as f:
        return f.read()


def nb_version():
    with open(os.path.join(NB, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
        return json.load(f)["version"]


def plugin_name(clone, path):
    for rel in (".claude-plugin/plugin.json", "plugin.json"):
        raw = read_file(clone, os.path.join(path, rel))
        if raw is None:
            continue
        try:
            name = json.loads(raw.decode("utf-8")).get("name")
        except (ValueError, AttributeError, RecursionError):
            raise Unchecked(f"{rel} can't be read")
        if not isinstance(name, str) or not name.strip():
            raise Unchecked(f"{rel} gives no plugin name")
        return name
    raise Unchecked("plugin.json is missing")


def header_label(report, repo, version):
    """The label (a commit or a release tag) the report's header names, or Unchecked with the reason."""
    try:
        text = report.decode("utf-8")
    except UnicodeDecodeError:
        raise Unchecked("the report can't be read as text")
    lines = text.split("\n")
    head = next((l for l in lines if re.match(r"^`\d{4}-\d{2}-\d{2}` ", l)), None)
    if head is None:
        raise Unchecked("the report's header line can't be read")
    if OLD_HEADER.match(head):
        raise Unchecked("the report was made before neckbeard 2.0.0 (its header puts the version first)")
    m = HEADER.match(head)
    if not m:
        raise Unchecked("the report's header line can't be read")
    _, url, _, _, label, made_by = m.groups()
    if not label:
        raise Unchecked("the report's header names no commit or release tag")
    if "uncommitted changes" in label:
        raise Unchecked("the report was made with uncommitted changes")
    if not LABEL.fullmatch(label):
        raise Unchecked("the report's header names a commit or release tag in a form vet doesn't write")
    if made_by != version:
        raise Unchecked(f"the report was made by neckbeard {cut(made_by, 40)}, and this Action is neckbeard {version}", label)
    if url != repo:
        raise Unchecked(f"the report's header names {cut(url, 80) if url else 'no GitHub address'}, not {repo}", label)
    # a facts report: the title line alone, then the header, then the Contents list that opens on the published layers
    title_ok = len(lines) > 7 and lines[0].startswith("# 🔍 ") and " · " not in lines[0]
    if not (title_ok and lines[4] == "**Contents**" and lines[6].startswith("1. [How it affects everyone](")):
        raise Unchecked("the file is not a facts report (a fit report, or another file)", label)
    return label


def command(repo, path, report, label, version):
    """The commands that make the report again, quoted for a shell."""
    q = shlex.quote
    tag = f" --release-tag {q(label)}" if label and not re.fullmatch(r"[0-9a-f]{7,40}", label) else ""
    return (f"git clone {q(repo + '.git')} plugin-repo && git clone --branch {q('v' + version)} "
            f"https://github.com/jerrydboonstra/neckbeard.git neckbeard && "
            f"neckbeard/tools/vet {q('plugin-repo/' + path)} {q('plugin-repo/' + report)} --facts --repo {q(repo)}{tag}")


def run_check(ctx):
    """(result, what the warning says, the command that makes the report again or '', fresh report path or ''). The command is
    kept apart from the words so that nothing quoted from the checkout can pass for it."""
    path, report, repo, work, clone, version = ctx["path"], ctx["report"], ctx["repo"], ctx["work"], ctx["clone"], ctx["version"]
    badge = os.path.join(os.path.dirname(report), BADGE_NAME)
    try:
        plugin_name(clone, path)
    except Unchecked as e:
        return "unchecked", f"could not compare: {e}.", command(repo, path, report, None, version), ""
    old, old_badge = read_file(clone, report), read_file(clone, badge)
    if old is None and old_badge is None:
        return "missing", "", command(repo, path, report, None, version), ""
    label = None
    if old is not None:
        try:
            label = header_label(old, repo, version)
        except Unchecked as e:
            return "unchecked", f"could not compare: {e}.", command(repo, path, report, e.label, version), ""
    if old is None or old_badge is None:
        gone = report if old is None else badge
        return "differs", f"{clean(gone)} is not in this commit.", command(repo, path, report, label, version), ""
    cmd = command(repo, path, report, label, version)
    out = os.path.join(work, "fresh")
    os.mkdir(out)
    fresh = os.path.join(out, "neckbeard-report.md")
    done = subprocess.run([os.path.join(NB, "tools", "vet"), os.path.join(clone, path), fresh, "--facts", "--repo", repo,
                           "--release-tag", label], cwd=work, env=dict(os.environ, **GIT_ENV_OFF, HOME=ctx["home"]),
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    fresh_bytes = read_file(out, "neckbeard-report.md")
    fresh_badge = read_file(out, BADGE_NAME)
    if done.returncode or fresh_bytes is None or fresh_badge is None:
        why = (done.stderr.strip().splitlines() or ["no report was written"])[-1]
        return "unchecked", f"could not compare: vet made no report ({cut(why)}).", cmd, ""
    kept = ctx["fresh_dir"]
    shutil.copy(fresh, os.path.join(kept, "neckbeard-report.md"))
    shutil.copy(os.path.join(out, BADGE_NAME), os.path.join(kept, BADGE_NAME))
    kept_report = os.path.join(kept, "neckbeard-report.md")
    n = report_difference(old, fresh_bytes)
    if n:
        line = old.decode("utf-8", "replace").split("\n")
        said = cut(line[n - 1]) if n <= len(line) else "(the report ends here)"
        return "differs", (f"{clean(report)} doesn't match this commit: line {n} is `{said}` and a fresh report says otherwise. "
                           f"The plugin has changed since the report was made, or the report was made with files that aren't in the "
                           f"commit."), cmd, kept_report
    if badge_differs(old_badge, fresh_badge):
        return "differs", f"{clean(badge)} differs from the badge file a fresh report writes for this commit.", cmd, kept_report
    return "fresh", "", cmd, kept_report


def summary_text(result, message, cmd, report):
    if result == "fresh":
        return f"neckbeard report check: the committed report and badge match this commit ({md(report)})."
    fence = "`" * max(4, max((len(m) for m in re.findall(r"`+", cmd)), default=0) + 1)
    box = f"\n\n{fence}\n{clean(cmd, colons=True)}\n{fence}"
    if result == "missing":
        return (f"neckbeard report check: neither a report nor a badge file is committed ({md(report)} and {md(BADGE_NAME)} beside it)."
                f"\n\nMake them, commit both, and add the badge line the vet command prints:{box}")
    return f"neckbeard report check: {result}. {md(message)}\n\nTo make it again:{box}"


def main():
    env = os.environ
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")   # a name from the checkout that is not UTF-8 must not stop a line being printed
    work = tempfile.mkdtemp(prefix="action-report-check-")
    fresh_dir = tempfile.mkdtemp(prefix="neckbeard-fresh-", dir=env.get("RUNNER_TEMP") or None)
    keep = False
    try:
        def on_term(*_):
            raise SystemExit(143)
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, on_term)
        home = os.path.join(work, "home")
        os.mkdir(home)
        if env.get("GITHUB_EVENT_NAME") in BAD_EVENTS:
            raise Setup(f"this Action does not run under {env['GITHUB_EVENT_NAME']}")
        server = env.get("GITHUB_SERVER_URL", "https://github.com")
        if server != "https://github.com":
            raise Setup("only github.com is supported")
        path, report, repo, fail = inputs()
        ws = env.get("GITHUB_WORKSPACE", "")
        if not ws or not os.path.isdir(ws):
            raise Setup("no workspace folder")
        top = git(["rev-parse", "--show-toplevel"], cwd=ws, home=home, safe=ws)
        if top.returncode or os.path.realpath(top.stdout.strip()) != os.path.realpath(ws):
            raise Setup("no git checkout at the workspace, or git can't read it (run actions/checkout first)")
        clone = os.path.join(work, "clone")
        made = git(["clone", "-q", "--no-local", "--no-hardlinks", ws, clone], cwd=work, home=home, safe=ws)
        if made.returncode:
            raise Setup("git can't read the checkout: " + cut(made.stderr.strip().splitlines()[-1] if made.stderr.strip() else "?"))
        real_path = inside(clone, path)
        if not os.path.isdir(real_path):
            raise Setup(f"path {clean(path)} is not a folder in the commit")
        no_links_out(clone, path)
        inside(clone, report)
        ctx = dict(path=path, report=report, repo=repo, work=work, clone=clone, home=home, fresh_dir=fresh_dir, version=nb_version())
        result, message, cmd, fresh = run_check(ctx)
        keep = bool(fresh)
        kind = {"fresh": None, "missing": None}.get(result, "warning")
        if kind == "warning":
            print(f"::warning file={prop(report)}::{data('neckbeard: ' + message)}{data(' To make the report again: ') + data(cmd, colons=True) if cmd else ''}")
        else:
            print(f"action-report-check: {result}")
        if env.get("GITHUB_OUTPUT"):
            with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                f.write(f"result={result}\nfresh-report={fresh}\n")
        if env.get("GITHUB_STEP_SUMMARY"):
            with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write(summary_text(result, message, cmd, report) + "\n")
        return 1 if fail and result != "fresh" else 0
    except Setup as e:
        print(f"::error::{data('action-report-check: ' + str(e))}")
        return 2
    except Exception as e:   # a case nobody foresaw is still one ::error:: line, never a traceback
        print(f"::error::{data('action-report-check: unexpected ' + type(e).__name__ + ': ' + str(e))}")
        return 2
    finally:
        shutil.rmtree(work, ignore_errors=True)
        if not keep:
            shutil.rmtree(fresh_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
