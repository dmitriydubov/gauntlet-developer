"""gauntlet/hooks/session_start.sh reads baseRef as everything else reads gauntlet.properties.

gauntlet.gradle loads the file with java.util.Properties, where `=`, `:` or blanks end a key; CI and the Stop hook read
it the same way. The SessionStart hook took only `baseRef=`: with `baseRef: origin/release` it fetched and reported
origin/main, and a cloud session's scoped checks ran against a base branch the clone had never fetched.
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import kit


def git(cwd, *args):
    r = kit.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args], cwd=cwd)
    assert r.code == 0, f"git {' '.join(args)}: {r.out}"
    return r.out.strip()


class BaseRef(unittest.TestCase):

    def session_start(self, line):
        """The hook in a cloud session's single-branch clone of main; the base branch `release` is not fetched yet."""
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "source")
            os.makedirs(source)
            git(source, "init", "-q", "-b", "main")
            shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(source, "gauntlet"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            props = os.path.join(source, "gauntlet", "config", "gauntlet.properties")
            kit.write(props, kit.read(props) + line + "\n")
            # modules a hook must never import from the project directory
            kit.write(os.path.join(source, "stop_gate.py"), "raise SystemExit('the project directory was imported')\n")
            kit.write(os.path.join(source, "re.py"), "raise SystemExit('the project directory was imported')\n")
            git(source, "add", "-A")
            git(source, "commit", "-q", "-m", "base")
            git(source, "branch", "release")
            git(tmp, "clone", "-q", "--bare", source, "origin.git")
            clone = os.path.join(tmp, "clone")
            git(tmp, "clone", "-q", "--single-branch", "--branch", "main", os.path.join(tmp, "origin.git"), clone)
            self.assertNotIn("origin/release", git(clone, "branch", "-r"))
            env = {k: v for k, v in os.environ.items() if not k.startswith(("GAUNTLET_", "CLAUDE_"))}
            env.update(CLAUDE_PROJECT_DIR=clone, CLAUDE_CODE_REMOTE="true", GAUNTLET_DOCKER="off")
            r = subprocess.run(["bash", os.path.join(clone, "gauntlet", "hooks", "session_start.sh")], cwd=clone,
                               input='{"session_id": "s"}', stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               env=env)
            fetched = "origin/release" in git(clone, "branch", "-r")
            bytecode = [d for d, _, _ in os.walk(os.path.join(clone, "gauntlet")) if d.endswith("__pycache__")]
            return r, fetched, bytecode

    def test_separators_java_util_properties_reads(self):
        for line in ("baseRef=origin/release", "baseRef: origin/release", "baseRef origin/release",
                     "baseRef\t:\torigin/release\r", "baseRef = origin/main\nbaseRef:origin/release"):
            with self.subTest(line=line):
                r, fetched, bytecode = self.session_start(line)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("[gauntlet] daily - rules: gauntlet/RULES.md; gate: gauntletQuick;", r.stdout)
                self.assertIn("\nscope: changed vs origin/release;", r.stdout)
                self.assertTrue(fetched, "the hook fetched another branch than baseRef names:\n" + r.stdout)
                self.assertEqual(bytecode, [])          # reading the setting leaves nothing in gauntlet/

    def test_empty_or_absent_value_is_the_default(self):
        # gauntlet.gradle falls back to origin/main for an empty value too
        for line in ("baseRef=origin/release\nbaseRef=", "baseRef=origin/release\nbaseRef", "# baseRef: origin/x"):
            with self.subTest(line=line):
                r, fetched, _ = self.session_start(line)
                self.assertIn("[gauntlet] daily - rules: gauntlet/RULES.md; gate: gauntletQuick;", r.stdout)
                self.assertIn("\nscope: changed vs origin/main;", r.stdout)
                self.assertFalse(fetched)


def load_guard():
    """guard.py of the unpacked kit as a module (no bytecode is left behind in the kit)."""
    spec = importlib.util.spec_from_file_location("gauntlet_guard_under_test",
                                                  os.path.join(kit.kit(), "gauntlet", "hooks", "guard.py"))
    module = importlib.util.module_from_spec(spec)
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


class BaseRefForms(unittest.TestCase):
    """Review of PR #24, round 3: the hook cut baseRef at its first `/` into a remote and a branch. Of
    refs/remotes/origin/release it made the remote `refs`, of up/stream/release (a remote named up/stream) the remote
    `up`: in a cloud session the fetch of the base fetched nothing, without a word, and the WARNING named a command
    that could not work. The remote and the branch are now placed as guard.py places them (full_base_ref,
    base_remote_branch): the longest configured remote that fits; a local branch has no remote and nothing to fetch."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        source = os.path.join(self.tmp, "source")
        os.makedirs(source)
        git(source, "init", "-q", "-b", "main")
        shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(source, "gauntlet"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        git(source, "add", "-A")
        git(source, "commit", "-q", "-m", "base")
        git(source, "branch", "release")
        git(self.tmp, "clone", "-q", "--bare", source, "origin.git")
        git(self.tmp, "init", "-q", "--bare", "-b", "main", "decoy.git")       # a remote that holds no branch at all
        # every `git fetch` of the hook, as it was called
        self.fetches = os.path.join(self.tmp, "fetches")
        wrapper = kit.write(os.path.join(self.tmp, "bin", "git"),
                            f'#!/bin/sh\n[ "$1" != fetch ] || echo "$*" >> "{self.fetches}"\n'
                            f'exec "{shutil.which("git")}" "$@"\n')
        os.chmod(wrapper, 0o755)
        # ... and every start of python3: `record-start` for the Stop hook's --record-start, `start` for any other
        self.pythons = os.path.join(self.tmp, "pythons")
        wrapper = kit.write(os.path.join(self.tmp, "bin", "python3"),
                            f'#!/bin/sh\ncase " $* " in *" --record-start "*) echo record-start ;; *) echo start ;; esac '
                            f'>> "{self.pythons}"\nexec "{shutil.which("python3")}" "$@"\n')
        os.chmod(wrapper, 0o755)

    def clone(self, name, base, remote="origin"):
        """A single-branch clone of main from the remote named `remote`, on a branch of its own, with baseRef=`base`
        and a second remote `up` beside it; the branch `release` of the remote is not fetched."""
        clone = os.path.join(self.tmp, name)
        git(self.tmp, "clone", "-q", "--single-branch", "--branch", "main", "--origin", remote,
            os.path.join(self.tmp, "origin.git"), clone)
        # ... written into the configuration: `git remote add up` beside a remote up/stream is refused by a newer git
        # ("remote name 'up' is a superset of existing remote"), while a clone made by an older one may hold both
        git(clone, "config", "remote.up.url", os.path.join(self.tmp, "decoy.git"))
        git(clone, "config", "remote.up.fetch", "+refs/heads/*:refs/remotes/up/*")
        git(clone, "checkout", "-q", "-b", "claude/task")
        kit.set_property(clone, "baseRef", base)
        self.assertEqual(git(clone, "branch", "-r", "--list", "*release*"), "")
        return clone

    def session_start(self, clone, cloud=True):
        if os.path.exists(self.fetches):
            os.remove(self.fetches)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GAUNTLET_", "CLAUDE_"))}
        env.update(CLAUDE_PROJECT_DIR=clone, GAUNTLET_DOCKER="off",
                   PATH=os.path.join(self.tmp, "bin") + os.pathsep + env.get("PATH", ""))
        if cloud:
            env.update(CLAUDE_CODE_REMOTE="true")
        r = subprocess.run(["bash", os.path.join(clone, "gauntlet", "hooks", "session_start.sh")], cwd=clone,
                           input='{"session_id": "s"}', stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        fetched = kit.read(self.fetches).splitlines() if os.path.exists(self.fetches) else []
        return r.stdout, fetched

    def merge_base(self, clone, ref):
        return kit.run(["git", "merge-base", "HEAD", ref], cwd=clone).code == 0

    FORMS = (("origin/release", "origin", "refs/remotes/origin/release"),
             ("refs/remotes/origin/release", "origin", "refs/remotes/origin/release"),
             ("up/stream/release", "up/stream", "refs/remotes/up/stream/release"),
             ("refs/remotes/up/stream/release", "up/stream", "refs/remotes/up/stream/release"))

    def test_a_cloud_session_fetches_the_base_from_its_remote_in_every_form_of_baseRef(self):
        for number, (base, remote, full) in enumerate(self.FORMS):
            with self.subTest(baseRef=base):
                clone = self.clone(f"cloud-{number}", base, remote)
                self.assertFalse(self.merge_base(clone, full))
                out, fetched = self.session_start(clone)
                self.assertEqual(fetched, [f"fetch --quiet {remote} +refs/heads/release:{full}"])
                self.assertTrue(self.merge_base(clone, full), out)
                self.assertIn(f"\nscope: changed vs {base};", out)

    def test_the_warning_names_the_fetch_that_works(self):
        for number, (base, remote, full) in enumerate(self.FORMS):
            with self.subTest(baseRef=base):
                clone = self.clone(f"local-{number}", base, remote)
                out, fetched = self.session_start(clone, cloud=False)           # no cloud session: nothing is fetched
                self.assertEqual(fetched, [])
                self.assertIn(f"\nWARNING: cannot find the merge base of HEAD and {base}, so the scoped "
                              f"checks will fail. Run 'git fetch {remote} +refs/heads/release:{full}' (after 'git "
                              f"fetch --unshallow {remote}' in a shallow clone) or use -Pgauntlet.scope=all.", out)
                hint = out.split("Run '", 1)[1].split("'", 1)[0]
                self.assertEqual(kit.run(hint.split(), cwd=clone).code, 0)      # the command as the hook wrote it
                self.assertIn(f"\nscope: changed vs {base};", self.session_start(clone, cloud=False)[0])

    def test_a_base_the_remote_does_not_have_is_a_warning_with_that_remote(self):
        for number, (base, remote, full) in enumerate(self.FORMS):
            with self.subTest(baseRef=base):
                gone, full_gone = base.replace("release", "nowhere"), full.replace("release", "nowhere")
                clone = self.clone(f"gone-{number}", gone, remote)
                out, fetched = self.session_start(clone)
                self.assertEqual(fetched[0], f"fetch --quiet {remote} +refs/heads/nowhere:{full_gone}")
                self.assertIn(f"Run 'git fetch {remote} +refs/heads/nowhere:{full_gone}' (after 'git fetch "
                              f"--unshallow {remote}' in a shallow clone)", out)

    def test_a_local_base_has_nothing_to_fetch(self):
        for number, base in enumerate(("main", "refs/heads/main")):
            with self.subTest(baseRef=base):
                clone = self.clone(f"main-{number}", base)
                out, fetched = self.session_start(clone)
                self.assertEqual(fetched, [])
                self.assertIn(f"\nscope: changed vs {base};", out)
        for number, base in enumerate(("nowhere", "refs/heads/nowhere", "refs/tags/v1", "gone/main",
                                       "refs/remotes/gone/main")):
            with self.subTest(baseRef=base):                                    # no branch here, and no remote for it
                clone = self.clone(f"none-{number}", base)
                out, fetched = self.session_start(clone)
                self.assertEqual(fetched, [])
                self.assertIn(f"\nWARNING: cannot find the merge base of HEAD and {base}, so the scoped "
                              f"checks will fail. No configured remote holds {base} (a local branch, or a name git "
                              f"cannot place here), so there is nothing to fetch: check baseRef in "
                              f"gauntlet/config/gauntlet.properties and the remotes of this clone (in a shallow "
                              f"clone run 'git fetch --unshallow' first) or use -Pgauntlet.scope=all.", out)
                self.assertNotIn("+refs/heads/", out)

    def test_a_tag_named_like_the_base_does_not_stand_in_for_it(self):
        clone = self.clone("tagged", "origin/release")
        git(clone, "tag", "origin/release", "HEAD")                             # git resolves origin/release to it first
        out, fetched = self.session_start(clone)
        self.assertEqual(fetched, ["fetch --quiet origin +refs/heads/release:refs/remotes/origin/release"])
        self.assertTrue(self.merge_base(clone, "refs/remotes/origin/release"), out)
        self.assertIn("\nscope: changed vs origin/release;", out)

    def test_one_python_start_reads_and_places_the_base(self):
        for number, base in enumerate(("refs/remotes/origin/release", "up/stream/release", "main")):
            with self.subTest(baseRef=base):
                clone = self.clone(f"starts-{number}", base, "up/stream" if base.startswith("up/") else "origin")
                os.path.exists(self.pythons) and os.remove(self.pythons)
                self.session_start(clone)
                starts = kit.read(self.pythons).splitlines()
                self.assertEqual(starts[:starts.index("record-start")], ["start"])

    def test_the_remote_and_the_branch_are_the_guard_s(self):
        """stop_gate.py places the base as guard.py does: the same full name, the same remote and branch."""
        guard, gate = load_guard(), kit.stop_gate()
        clone = self.clone("table", "origin/main", "up/stream")
        git(clone, "remote", "add", "origin", os.path.join(self.tmp, "origin.git"))
        git(clone, "branch", "feature/x")
        git(clone, "branch", "up/local")                    # a local branch under the name of a remote
        git(clone, "tag", "v1")

        def run_git(*args):
            return subprocess.run(["git", "-C", clone, *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

        self.assertEqual(sorted(gate.configured_remotes(run_git)), ["origin", "up", "up/stream"])
        self.assertEqual(sorted(gate.configured_remotes(run_git)), sorted(guard.configured_remotes(clone)))
        for base, expected in (("origin/main", ("refs/remotes/origin/main", "origin", "main")),
                               ("refs/remotes/origin/main", ("refs/remotes/origin/main", "origin", "main")),
                               ("up/stream/main", ("refs/remotes/up/stream/main", "up/stream", "main")),
                               ("refs/remotes/up/stream/main", ("refs/remotes/up/stream/main", "up/stream", "main")),
                               ("up/stream/release/1.x", ("refs/remotes/up/stream/release/1.x", "up/stream", "release/1.x")),
                               ("up/main", ("refs/remotes/up/main", "up", "main")),
                               ("up/local", ("refs/remotes/up/local", "up", "local")),
                               ("origin/feature/x", ("refs/remotes/origin/feature/x", "origin", "feature/x")),
                               ("main", ("refs/heads/main", None, "main")),
                               ("refs/heads/main", ("refs/heads/main", None, "main")),
                               ("feature/x", ("refs/heads/feature/x", None, "feature/x")),
                               ("refs/heads/feature/x", ("refs/heads/feature/x", None, "feature/x")),
                               ("refs/remotes/gone/main", ("refs/remotes/gone/main", "gone", "main")),
                               ("nowhere", ("nowhere", None, "nowhere")),
                               ("gone/main", ("gone/main", None, "main")),
                               ("v1", ("v1", None, "v1")),
                               ("refs/tags/v1", ("refs/tags/v1", None, "tags/v1"))):
            with self.subTest(baseRef=base):
                remotes = gate.configured_remotes(run_git)
                full = gate.full_base_ref(base, run_git, remotes)
                self.assertEqual((full, *gate.base_remote_branch(full, base, remotes)), expected)
                guard_remotes = guard.configured_remotes(clone)
                guard_full = guard.full_base_ref(clone, base, guard_remotes)
                self.assertEqual((full, *gate.base_remote_branch(full, base, remotes)),
                                 (guard_full, *guard.base_remote_branch(guard_full, base, guard_remotes)))
                self.assertEqual(gate.full_base_ref(base, run_git), guard.full_base_ref(clone, base))


@unittest.skipUnless(sys.platform.startswith("linux"),
                     "Linux-only: docker_pause_shim emulates cgroup freeze via /proc and short /tmp AF_UNIX paths")
class DockerPauseShim(unittest.TestCase):
    """gauntlet/hooks/docker_pause_shim.py emulates pause/unpause via SIGSTOP/SIGCONT when CgroupDriver=none."""

    def test_pause_unpause_keepalive_and_upgrade_streams(self):
        import socket
        import threading
        import time

        with tempfile.TemporaryDirectory() as tmp:
            upstream = os.path.join(tmp, "upstream.sock")
            listen = os.path.join(tmp, "shim.sock")
            fake_docker = os.path.join(tmp, "fake-docker")
            target = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            self.addCleanup(lambda: (target.kill(), target.wait()))

            kit.write(fake_docker, f"#!/bin/sh\nprintf 'PID\\n{target.pid}\\n'\n")
            os.chmod(fake_docker, 0o755)

            srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            srv.bind(upstream)
            srv.listen(8)
            self.addCleanup(srv.close)

            def serve_upstream():
                while True:
                    try:
                        conn, _ = srv.accept()
                    except OSError:
                        break
                    with conn:
                        req = b""
                        while b"\r\n\r\n" not in req:
                            chunk = conn.recv(4096)
                            if not chunk:
                                break
                            req += chunk
                        if b"Upgrade: tcp" in req:
                            # read until client half-closes (write_eof), then reply with exec stdout
                            while conn.recv(4096):
                                pass
                            conn.sendall(b"HTTP/1.1 101 UPGRADED\r\nUpgrade: tcp\r\n\r\nEXEC_OK\n")
                        elif req:
                            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")

            threading.Thread(target=serve_upstream, daemon=True).start()

            shim_src = os.path.join(kit.kit(), "gauntlet", "hooks", "docker_pause_shim.py")
            env = dict(os.environ, DOCKER_UPSTREAM_SOCK=upstream, DOCKER_CLI_BIN=fake_docker)
            shim = subprocess.Popen([sys.executable, "-I", shim_src, listen], env=env)
            self.addCleanup(lambda: (shim.terminate(), shim.wait()))
            for _ in range(50):
                if os.path.exists(listen):
                    break
                time.sleep(0.05)
            self.assertTrue(os.path.exists(listen))

            def call(raw, half_close=False):
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
                    c.connect(listen)
                    c.sendall(raw)
                    if half_close:
                        c.shutdown(socket.SHUT_WR)
                    chunks = []
                    while data := c.recv(4096):
                        chunks.append(data)
                    return b"".join(chunks)

            # 1. Normal HTTP/1.1 keep-alive request gets Connection: close and returns 200 OK
            ping = call(b"GET /v1.44/_ping HTTP/1.1\r\nHost: docker\r\nConnection: keep-alive\r\n\r\n")
            self.assertIn(b"200 OK", ping)
            # 2. Pause freezes the target PID (Linux /proc/<pid>/stat state 'T') and returns 204
            paused = call(b"POST /v1.44/containers/c123/pause HTTP/1.1\r\nHost: docker\r\n\r\n")
            self.assertIn(b"204 No Content", paused)
            if os.path.exists(f"/proc/{target.pid}/stat"):
                for _ in range(20):
                    if ") T " in kit.read(f"/proc/{target.pid}/stat"):
                        break
                    time.sleep(0.05)
                self.assertIn(") T ", kit.read(f"/proc/{target.pid}/stat"))
            # 3. Unpause resumes the target PID via SIGCONT and returns 204
            unpaused = call(b"POST /v1.44/containers/c123/unpause HTTP/1.1\r\nHost: docker\r\n\r\n")
            self.assertIn(b"204 No Content", unpaused)
            if os.path.exists(f"/proc/{target.pid}/stat"):
                for _ in range(20):
                    if ") T " not in kit.read(f"/proc/{target.pid}/stat"):
                        break
                    time.sleep(0.05)
                self.assertNotIn(") T ", kit.read(f"/proc/{target.pid}/stat"))
            # 4. Upgrade: tcp propagates half-close (write_eof) so docker exec receives full output
            upgraded = call(
                b"POST /v1.44/exec/e1/start HTTP/1.1\r\nHost: docker\r\nConnection: Upgrade\r\nUpgrade: tcp\r\n\r\n",
                half_close=True,
            )
            self.assertIn(b"EXEC_OK\n", upgraded)
            # 5. sys.dont_write_bytecode keeps gauntlet/hooks clean even without -B
            bytecode = [d for d, _, _ in os.walk(os.path.join(kit.kit(), "gauntlet")) if d.endswith("__pycache__")]
            self.assertEqual(bytecode, [])

    def test_session_start_auto_starts_shim_when_cgroup_driver_is_none(self):
        import stat

        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "repo")
            os.makedirs(repo)
            git(repo, "init", "-q", "-b", "main")
            shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(repo, "gauntlet"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "base")
            git(tmp, "clone", "-q", "--bare", repo, "origin.git")
            clone = os.path.join(tmp, "clone")
            git(tmp, "clone", "-q", os.path.join(tmp, "origin.git"), clone)

            bin_dir = os.path.join(tmp, "bin")
            os.makedirs(bin_dir)
            fake_docker = os.path.join(bin_dir, "docker")
            kit.write(fake_docker, "#!/bin/sh\nif [ \"$2\" = \"--format\" ]; then echo none; else echo ok; fi\n")
            os.chmod(fake_docker, 0o755)
            shim_sock = os.path.join(tmp, "auto-pause-shim.sock")
            self.addCleanup(lambda: subprocess.run(["pkill", "-f", shim_sock], stderr=subprocess.DEVNULL))

            env = {k: v for k, v in os.environ.items() if not k.startswith(("GAUNTLET_", "CLAUDE_"))}
            env.update(
                CLAUDE_PROJECT_DIR=clone,
                GAUNTLET_DOCKER="on",
                GAUNTLET_DOCKER_SHIM_SOCK=shim_sock,
                PATH=bin_dir + os.pathsep + env.get("PATH", ""),
            )
            r = subprocess.run(["bash", os.path.join(clone, "gauntlet", "hooks", "session_start.sh")], cwd=clone,
                               input='{"session_id": "s"}', stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(f"docker: up (pause-shim: {shim_sock})", r.stdout)
            self.assertTrue(stat.S_ISSOCK(os.stat(shim_sock).st_mode))

    def test_pause_falls_back_to_inspect_pid_and_docker_kill_when_docker_top_fails(self):
        import socket
        import time

        with tempfile.TemporaryDirectory() as tmp:
            upstream = os.path.join(tmp, "upstream.sock")
            listen = os.path.join(tmp, "shim-fallback.sock")
            fake_docker = os.path.join(tmp, "fake-docker")
            kill_log = os.path.join(tmp, "kills.log")
            target = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            self.addCleanup(lambda: (target.kill(), target.wait()))

            # Simulates Docker 29+ with CgroupDriver=none where `docker top` fails:
            # container `c-inspect` resolves via `docker inspect {{.State.Pid}}`, `c-kill` falls back to `docker kill --signal=...`
            kit.write(
                fake_docker,
                f"""#!/bin/sh
if [ "$3" = "top" ]; then
  echo "Error response from daemon: unable to get all container pids" >&2
  exit 1
fi
if [ "$3" = "inspect" ]; then
  if [ "$6" = "c-inspect" ]; then echo "{target.pid}"; else echo "0"; fi
  exit 0
fi
if [ "$3" = "kill" ]; then
  echo "$4 $5" >> "{kill_log}"
  exit 0
fi
exit 1
""",
            )
            os.chmod(fake_docker, 0o755)

            shim_src = os.path.join(kit.kit(), "gauntlet", "hooks", "docker_pause_shim.py")
            env = dict(os.environ, DOCKER_UPSTREAM_SOCK=upstream, DOCKER_CLI_BIN=fake_docker)
            shim = subprocess.Popen([sys.executable, "-I", shim_src, listen], env=env)
            self.addCleanup(lambda: (shim.terminate(), shim.wait()))
            for _ in range(50):
                if os.path.exists(listen):
                    break
                time.sleep(0.05)

            def call(raw):
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
                    c.connect(listen)
                    c.sendall(raw)
                    chunks = []
                    while data := c.recv(4096):
                        chunks.append(data)
                    return b"".join(chunks)

            # Tier 2: docker inspect + /proc freezes and resumes target.pid
            self.assertIn(b"204 No Content", call(b"POST /v1.47/containers/c-inspect/pause HTTP/1.1\r\nHost: d\r\n\r\n"))
            if os.path.exists(f"/proc/{target.pid}/stat"):
                for _ in range(20):
                    if ") T " in kit.read(f"/proc/{target.pid}/stat"):
                        break
                    time.sleep(0.05)
                self.assertIn(") T ", kit.read(f"/proc/{target.pid}/stat"))
            self.assertIn(b"204 No Content", call(b"POST /v1.47/containers/c-inspect/unpause HTTP/1.1\r\nHost: d\r\n\r\n"))
            if os.path.exists(f"/proc/{target.pid}/stat"):
                for _ in range(20):
                    if ") T " not in kit.read(f"/proc/{target.pid}/stat"):
                        break
                    time.sleep(0.05)
                self.assertNotIn(") T ", kit.read(f"/proc/{target.pid}/stat"))

            # Tier 3: docker kill --signal=SIGSTOP / SIGCONT fallback
            self.assertIn(b"204 No Content", call(b"POST /v1.47/containers/c-kill/pause HTTP/1.1\r\nHost: d\r\n\r\n"))
            self.assertIn(b"204 No Content", call(b"POST /v1.47/containers/c-kill/unpause HTTP/1.1\r\nHost: d\r\n\r\n"))
            self.assertEqual("--signal=SIGSTOP c-kill\n--signal=SIGCONT c-kill\n", kit.read(kill_log))

    def test_session_start_replaces_stale_shim_socket(self):
        import socket

        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "repo")
            os.makedirs(repo)
            git(repo, "init", "-q", "-b", "main")
            shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(repo, "gauntlet"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "base")
            git(tmp, "clone", "-q", "--bare", repo, "origin.git")
            clone = os.path.join(tmp, "clone")
            git(tmp, "clone", "-q", os.path.join(tmp, "origin.git"), clone)

            shim_sock = os.path.join(tmp, "stale-pause-shim.sock")
            stale = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            stale.bind(shim_sock)
            stale.close()  # leaves a dead socket file on disk

            bin_dir = os.path.join(tmp, "bin")
            os.makedirs(bin_dir)
            fake_docker = os.path.join(bin_dir, "docker")
            kit.write(
                fake_docker,
                f"""#!{sys.executable}
import socket, sys
if "--host" in sys.argv:
    sock_path = sys.argv[sys.argv.index("--host") + 1].removeprefix("unix://")
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(sock_path)
    s.close()
    sys.exit(0)
if "--format" in sys.argv:
    print("none")
else:
    print("ok")
""",
            )
            os.chmod(fake_docker, 0o755)
            self.addCleanup(lambda: subprocess.run(["pkill", "-f", shim_sock], stderr=subprocess.DEVNULL))

            env = {k: v for k, v in os.environ.items() if not k.startswith(("GAUNTLET_", "CLAUDE_"))}
            env.update(
                CLAUDE_PROJECT_DIR=clone,
                GAUNTLET_DOCKER="on",
                GAUNTLET_DOCKER_SHIM_SOCK=shim_sock,
                PATH=bin_dir + os.pathsep + env.get("PATH", ""),
            )
            r = subprocess.run(["bash", os.path.join(clone, "gauntlet", "hooks", "session_start.sh")], cwd=clone,
                               input='{"session_id": "s"}', stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(f"docker: up (pause-shim: {shim_sock})", r.stdout)


if __name__ == "__main__":
    unittest.main()
