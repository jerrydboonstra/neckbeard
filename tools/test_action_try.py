#!/usr/bin/env python3
"""The job in .github/workflows/self-check.yml that runs this repo's own Action on a small plugin (action-own-ci-job), run here the way the runner runs it.
The test reads the job's steps from the workflow file and runs each `run:` line by `bash -e` in a workspace folder that holds a checkout of this tree at
neckbeard-action (with a .git of its own), each `uses: ./neckbeard-action` step by the run line action.yml gives it, with that step's `with:` values, its own
GITHUB_OUTPUT file and the GITHUB_* variables GitHub sets. An `env:` value that reads a step's output is filled from that step's output file. A wrong path,
id or argument in the workflow file therefore fails here, not in the release's one CI run. No model is run.

    python3 tools/test_action_try.py
"""
import atexit, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(HERE)
WORKFLOW = os.path.join(NB, ".github", "workflows", "self-check.yml")
JOB = "action-report"
fail = checks = 0


def chk(name, got, want):
    global fail, checks
    checks += 1
    ok = got == want
    fail += not ok
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}" + ("" if ok else f": {got!r}, wanted {want!r}"))


def scratch(prefix):
    d = os.path.realpath(tempfile.mkdtemp(prefix=prefix))
    atexit.register(shutil.rmtree, d, True)
    return d


def block(lines, start, indent):
    """The lines after LINES[start] that are indented deeper than INDENT."""
    out = []
    for line in lines[start + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        out.append(line)
    return out


def mapping(lines, indent):
    """`key: value` lines at INDENT spaces, unquoted, as a dict."""
    out = {}
    for line in lines:
        m = re.match(r" {%d}([\w-]+):(?: (.*))?$" % indent, line)
        if m:
            value = (m.group(2) or "").strip()
            out[m.group(1)] = value[1:-1] if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'" else value
    return out


def job_keys(text, job=JOB):
    """The keys the job itself holds (at four spaces)."""
    lines = text.splitlines()
    return [m.group(1) for l in block(lines, lines.index(f"  {job}:"), 2) for m in [re.match(r" {4}([\w-]+):", l)] if m] if f"  {job}:" in lines else None


def job_steps(text, job=JOB):
    """The steps of one job in a workflow, each as a dict of id, uses, run, env and with. A small reader for the file's own layout, not a YAML parser."""
    lines = text.splitlines()
    try:
        at = lines.index(f"  {job}:")
    except ValueError:
        return None
    body = block(lines, at, 2)
    try:
        start = body.index("    steps:")
    except ValueError:
        return None
    steps, chunk = [], None
    for line in block(body, start, 4):
        if line.startswith("      - "):
            chunk = ["        " + line[8:]]
            steps.append(chunk)
        elif chunk is not None:
            chunk.append(line)
    out = []
    for chunk in steps:
        step = {k: v for k, v in mapping(chunk, 8).items() if k in ("id", "uses", "run", "name")}
        step["_keys"] = [m.group(1) for l in chunk for m in [re.match(r" {8}([\w-]+):", l)] if m]
        step["_run_raw"] = next((l.split("run:", 1)[1].strip() for l in chunk if l.startswith("        run:")), "")
        for key in ("env", "with"):
            if f"        {key}:" in chunk:
                step[key] = mapping(block(chunk, chunk.index(f"        {key}:"), 8), 10)
        out.append(step)
    return out


def action_parts():
    """action.yml's input defaults, the env it gives its run line, the run line, its outputs (name -> (step id, that step's output name)) and its step's id."""
    lines = open(os.path.join(NB, "action.yml")).read().splitlines()
    inputs = {}
    for i, line in enumerate(lines):
        m = re.match(r"  (\w[\w-]*):$", line)
        if m and lines[i + 1].startswith("    description:") and any(l.startswith("    default:") for l in block(lines, i, 2)):
            inputs[m.group(1)] = mapping(block(lines, i, 2), 4).get("default", "")
    env = {m.group(1): m.group(2) for l in lines for m in [re.match(r"        (NB_INPUT_\w+): \$\{\{ inputs\.([\w-]+) \}\}$", l)] if m}
    run = next(l.split("run: ", 1)[1] for l in lines if l.strip().startswith("run: "))
    if run.strip()[:1] in ("|", ">"):
        sys.exit("action.yml's run line is a block: this reader takes a single line")
    outs = {}
    for i, l in enumerate(lines):
        m = re.match(r"  ([\w-]+):$", l)
        if m:
            for v in lines[i + 1:i + 4]:
                mv = re.match(r"    value: \$\{\{ steps\.([\w-]+)\.outputs\.([\w-]+) \}\}$", v)
                if mv:
                    outs[m.group(1)] = (mv.group(1), mv.group(2))
    inner_id = next((m.group(1) for l in lines for m in [re.match(r"    - id: ([\w-]+)$", l)] if m), None)
    return inputs, env, run, outs, inner_id


def git(cwd, *a, env=None):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=cwd, env=env, capture_output=True, text=True, check=True).stdout.strip()


def read_outputs(path):
    return dict(l.split("=", 1) for l in open(path, encoding="utf-8").read().splitlines() if "=" in l) if os.path.exists(path) else {}


def run_job(event, mutate=None):
    """Run the job in a new workspace. Returns (steps run as (label, exit code, output), outputs by step id, the workspace, the neckbeard-action folder)."""
    steps = job_steps(open(WORKFLOW).read())
    ws, home, runner_temp = scratch("aot-ws-"), scratch("aot-home-"), scratch("aot-tmp-")
    nba = os.path.join(ws, "neckbeard-action")
    shutil.copytree(NB, nba, symlinks=True, ignore=shutil.ignore_patterns(".git", "__pycache__", "fixtures"))
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GITHUB_", "NB_", "RUNNER_"))}
    git(nba, "init", "-q", env=clean)
    git(nba, "add", "-A", env=clean)
    git(nba, "commit", "-q", "-m", "checkout", env=clean)
    if mutate:
        mutate(nba)
    ref = "refs/pull/7/merge" if event == "pull_request" else "refs/heads/release/2.2.0"
    base = dict(clean, HOME=home, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="user.useConfigOnly", GIT_CONFIG_VALUE_0="true", CI="true", GITHUB_ACTIONS="true", GITHUB_WORKSPACE=ws,
                GITHUB_REPOSITORY="jerrydboonstra/neckbeard-dev", GITHUB_SHA="0123456789abcdef0123456789abcdef01234567", GITHUB_REF=ref,
                GITHUB_EVENT_NAME=event, GITHUB_SERVER_URL="https://github.com", RUNNER_TEMP=runner_temp)
    inputs, action_env, action_run, action_outs, inner_id = action_parts()
    ran, outputs, wrong = [], {}, []
    for n, st in enumerate(steps or []):
        label = st.get("id") or st.get("uses") or st.get("run", "?")
        out_file = os.path.join(runner_temp, f"out-{n}")
        env = dict(base, GITHUB_OUTPUT=out_file, GITHUB_STEP_SUMMARY=os.path.join(runner_temp, f"sum-{n}"))
        if st.get("uses", "").startswith("actions/"):
            continue
        if st.get("uses") == "./neckbeard-action":
            values = dict(inputs, **st.get("with", {}))
            env.update(GITHUB_ACTION_PATH=nba, **{name: values[key] for name, key in action_env.items()})
            cmd = action_run
        elif "run" in st:
            for key, value in st.get("env", {}).items():
                m = re.fullmatch(r"\$\{\{ steps\.([\w-]+)\.outputs\.([\w-]+) \}\}", value)
                env[key] = outputs.get(m.group(1), {}).get(m.group(2), "<no such output>") if m else value
            cmd = st["run"]
        else:
            continue
        p = subprocess.run(["bash", "-e", "-c", cmd], cwd=ws, env=env, capture_output=True, text=True, errors="replace", timeout=600)
        ran.append((label, p.returncode, p.stdout + p.stderr))
        if st.get("id"):
            found = read_outputs(out_file)
            if st.get("uses") == "./neckbeard-action":   # what the step gives is what action.yml's outputs: name, from the step id they name
                found = {name: found.get(key, "") for name, (sid, key) in action_outs.items() if sid == inner_id}
            outputs[st["id"]] = found
        if p.returncode:
            break
    if ran and not ran[-1][1]:   # every step passed: each expect step again with a wrong result, which must fail
        for st in steps:
            if "action-try expect" in st.get("run", ""):
                env = dict(base, GITHUB_OUTPUT=os.path.join(runner_temp, "out-wrong"), GITHUB_STEP_SUMMARY=os.path.join(runner_temp, "sum-wrong"))
                env.update({key: "unchecked" for key in st.get("env", {})})
                p = subprocess.run(["bash", "-e", "-c", st["run"]], cwd=ws, env=env, capture_output=True, text=True, errors="replace", timeout=600)
                wrong.append((st["run"], p.returncode, p.stdout + p.stderr))
    return ran, outputs, ws, nba, wrong


steps = job_steps(open(WORKFLOW).read())
chk("the workflow has the job, with its eight steps", len(steps or []), 8)
chk("the job holds only runs-on, permissions and steps", sorted(job_keys(open(WORKFLOW).read()) or ["<none>"]), ["permissions", "runs-on", "steps"])
chk("each step holds only id, name, uses, run, env and with, so the reader here leaves out nothing GitHub would act on",
    [s["_keys"] for s in steps or [] if not set(s["_keys"]) <= {"id", "name", "uses", "run", "env", "with"}], [])
chk("no run value is a block (| or >), and each step has a run or a uses", ([s["_run_raw"] for s in steps or [] if s["_run_raw"][:1] in ("|", ">")], [s for s in steps or [] if "run" not in s and "uses" not in s]), ([], []))

for event in ("push", "pull_request"):
    ran, outputs, ws, nba, wrong = run_job(event)
    chk(f"{event}: every step of the job exits 0", [code for _, code, _ in ran], [0] * 6)
    if any(code for _, code, _ in ran):
        print("\n".join(f"      {label}: {out.strip()[-300:]}" for label, code, out in ran if code))
    chk(f"{event}: each expect step given a wrong result exits 1", [code for _, code, _ in wrong], [1, 1])
    chk(f"{event}: the first run of the Action says fresh, the second differs",
        (outputs.get("first", {}).get("result"), outputs.get("second", {}).get("result")), ("fresh", "differs"))
    if event == "push":
        look = lambda *a: subprocess.run(["git", *a], cwd=ws, env=dict(os.environ, HOME=ws, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1"), capture_output=True, text=True,
                                         timeout=60).stdout.strip()
        chk("the workspace tracks the manifest, the skill, the report and the badge by name, and not neckbeard-action",
            (sorted(look("ls-files").split()), look("rev-list", "--count", "HEAD"), look("status", "--porcelain")),
            ([".claude-plugin/plugin.json", "docs/neckbeard-badge.json", "docs/neckbeard-report.md", "skills/demo/SKILL.md"], "3", "?? neckbeard-action/"))
        chk("neckbeard-action has a .git of its own, as a checkout has", os.path.isdir(os.path.join(nba, ".git")), True)
        push_nba = nba

print("-- expect --")
try_tool = os.path.join(push_nba, "tools", "action-try")   # the workspace's copy, run by its path as the job runs it
for given, want_code in (("fresh", 0), ("differs", 1)):
    p = subprocess.run([try_tool, "expect", "fresh", given], capture_output=True, text=True, timeout=60) if os.access(try_tool, os.X_OK) else None
    chk(f"expect fresh {given}: exit {want_code}, and both results are printed when they differ",
        p and (p.returncode, want_code == 0 or ("fresh" in p.stdout + p.stderr and "differs" in p.stdout + p.stderr)), (want_code, True))

print("-- a workspace that already holds a .git --")
for kind in ("folder", "file"):
    ws_held = scratch("aot-held-")
    (os.mkdir if kind == "folder" else lambda p: open(p, "w").write("gitdir: elsewhere\n"))(os.path.join(ws_held, ".git"))
    p = subprocess.run([try_tool, "setup"], env=dict(os.environ, GITHUB_WORKSPACE=ws_held), capture_output=True, text=True, timeout=60)
    chk(f"setup in a workspace holding a .git {kind}: exit 1, the same words, and nothing written",
        (p.returncode, p.stderr.strip(), sorted(os.listdir(ws_held))), (1, f"action-try: {ws_held} is already a git repo", [".git"]))

print("-- a report made in the workspace and not in a clean clone --")


def in_workspace(nba):
    path = os.path.join(nba, "tools", "action-try")
    text = open(path).read() if os.path.exists(path) else ""
    mutated = text.replace("vet_tree = clean", "vet_tree = ws")
    chk("the line the mutant changes is in tools/action-try", mutated != text, True)
    open(path, "w").write(mutated)


ran, outputs, ws, nba, wrong = run_job("push", mutate=in_workspace)
chk("with the report made in the workspace the first run of the Action says differs, and the job stops there",
    (outputs.get("first", {}).get("result"), [code for _, code, _ in ran][-1:] != [0]), ("differs", True))

print(f"\n{checks - fail} passed, {fail} failed")
sys.exit(1 if fail else 0)
