"""The guard reads a command line the way bash does (gauntlet/hooks/guard.py, shell_code and the scanners).

Every command of the corpus uses two programs: `M <n>` is a command the guard must see whenever bash runs it,
`D <n>` is text that bash never runs - a comment, a heredoc body, a quoted word - and that the guard must never
take for a command. Each command is executed by the real bash and read by the hook; the two sets are compared.
Known residual, not in the corpus: a shell function defined in the same command that runs its arguments
(`f() { "$@"; }; f bash <<EOF ...`) - the hook cannot know what the function does.

The files a redirection writes are compared with bash the same way: every file bash writes through `>`, `>>`,
`>|`, `&>`, `>&` or `<>` is one the guard judges, whatever quotes, backslashes or globs build its name.
"""
import importlib.util
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

import kit

CORPUS = (
    # comments
    'M 1 # D 2\nM 3',
    "# don't D 1\nM 2",
    "M 1 # it's D 2\nM 3; echo 'x'",
    'echo a#b; M 1',
    'echo "a # b"; M 1',
    'echo $# ; M 1',
    'x=abc; echo ${#x}; M 1',
    'x=abc; echo ${x#a}; M 1',
    'M 1;# D 2\nM 3',
    '(M 1 # D 2\n)\nM 3',
    'echo $(M 1 # D 2\n)\nM 3',
    'echo \\# D 1; M 2',
    "echo '#' x; M 2",
    'echo a; #!/bin/bash D 1\nM 2',
    'M 1 2>&1 | cat #D 2',
    'echo a >/dev/null # D 1\nM 2',
    # heredocs
    'cat <<EOF\nD 1\nEOF\nM 2',
    "cat <<'EOF'\nD 1 don't\nEOF\nM 2",
    'cat <<-EOF\n\tD 1\n\tEOF\nM 2',
    'cat <<EOF; M 1\nD 2\nEOF\nM 3',
    'cat <<A; cat <<B\nD 1\nA\nD 2\nB\nM 3',
    'cat <<EOF\n$(M 1)\nEOF',
    "cat <<'EOF'\n$(D 1)\nEOF\nM 2",
    'cat <<EOF\n`M 1`\nEOF',
    'bash <<EOF\nM 1\nEOF',
    "bash <<'EOF'\nM 1 # D 2\nM 3\nEOF",
    'bash -s <<EOF\nM 1\nEOF',
    'cat <<EOF | bash\nM 1\nEOF',
    "cat <<'EOF' |\nM 1\nEOF\nbash",
    'x=$(cat <<EOF\nD 1\nEOF\n); M 2',
    'echo "$(cat <<\'EOF\'\nD 1 "quote\nEOF\n)"; M 2',
    'echo "$(cat <<\'EOF\'\nD 1 )paren\nEOF\n)" && M 2',
    "cat <<EOF\nD 1\nEOF\n# don't D 2\nM 3",
    'echo "x << y"\nM 1',
    'echo $((1<<2))\nM 1',
    '(( x = 1 << 2 ))\nM 1',
    'cat <<"EOF"\nD 1 $(D 2)\nEOF\nM 3',
    'cat <<\\EOF\nD 1 $(D 2)\nEOF\nM 3',
    "python3 - <<'EOF'\nimport subprocess\nsubprocess.run(['M','1'])\nEOF",
    "python3 <<'EOF'\nimport os\nos.system('M 1')\nEOF",
    '(cat <<EOF)\nD 1\nEOF\nM 2',
    'cat <<EOF >/dev/null\nD 1\nEOF\nM 2',
    'cat <<EOF\nD 1\nEOF',
    'bash <<EOF\nM 1\nEOF\nM 2',
    'if true; then cat <<EOF\nD 1\nEOF\nfi; M 2',
    'while read l; do M 1; done <<EOF\nD 2\nEOF',
    'cat <<EOF1 <<EOF2\nD 1\nEOF1\nD 2\nEOF2\nM 3',
    "cat <<EOF | python3\nimport os\nos.system('M 1')\nEOF",
    'x=$(cat <<EOF)\nD 1\nEOF\nM 2',
    "cat <<EOF\nit's D 1\nEOF\nM 2; echo 'x'",
    "cat > /dev/null <<EOF\ndon't D 1\nEOF\nM 2",
    'env X=1 bash <<EOF\nM 1\nEOF',
    # continuations
    'M \\\n1',
    'echo a \\\n; M 1',
    'echo "a\\\nb"; M 1',
    "echo 'a\\\nD 9'; M 1",
    'echo x \\\n# D 1\nM 2',
    'M 1 \\\n  && M 2',
    'echo a\\\\\nM 1',
    # case
    'case a in a) M 1 ;; b) M 2 ;; esac; M 3',
    'case a in (a) M 1 ;; esac; M 2',
    'case a in a|b) M 1 ;; *) M 2 ;; esac',
    'case a in\n  a)\n    M 1\n    ;;\n  *)\n    M 2\n    ;;\nesac\nM 3',
    'x=$(case a in a) M 1 ;; esac); M 2',
    'echo "$(case a in a) M 1; echo \')\' ;; esac)"; M 2',
    'case a in a) (cd /tmp; M 1) ;; esac; M 2',
    'case a in a) case b in b) M 1 ;; esac ;; esac; M 2',
    'f() { case $1 in a) M 1 ;; esac; }; f a; M 2',
    'for x in a b; do case $x in a) M 1 ;; b) M 2 ;; esac; done',
    'case a in a) M 1 ;& b) M 2 ;; esac',
    'echo case in point; M 1',
    'case "a b" in "a b") M 1 ;; esac',
    'case a in a) M 1 # D 2\n;; esac',
    'case a in a) cat <<EOF\nD 1\nEOF\n;; esac; M 2',
    'case a in a) echo ")" ; M 1 ;; esac',
    'case a in esac; M 1',
    'case a in a) M 1; esac; M 2',
    'case a in [ab]) M 1 ;; esac',
    'case $(M 1) in *) M 2 ;; esac',
    'case x in $(M 1)) M 2 ;; *) M 3 ;; esac',
    'case a in\n# D 1\n a) M 2 ;;\nesac',
    'if true; then case a in a) M 1 ;; esac; fi; M 2',
    'true && case a in a) M 1 ;; esac',
    'case a in a) M 1 ;; esac | cat; M 2',
    '( case a in a) M 1 ;; esac ); M 2',
    'case a in b) M 1 ;; a) ( case c in c) M 2 ;; esac ) ;; esac; M 3',
    # others
    'echo `M 1`',
    'echo $(echo $(M 1))',
    'echo "$(M 1)" \'$(D 2)\'',
    'M 1 | cat; M 2 || M 3; M 4 && M 5',
    '{ M 1; }; (M 2); M 3 &\nwait',
    'diff <(M 1) <(M 2) >/dev/null; M 3',
    "bash -c 'M 1; M 2 # D 3'",
    'bash -c "M 1 # D 2\nM 3"',
    'eval "M 1; M 2"',
    "echo 'M 1' | bash",
    'echo "it\'s"; M 1',
    "echo $'it\\'s D 1'; M 2",
    'arr=(a b); M 1',
    'echo ${x:-$(M 1)}',
    '[[ a == a ]] && M 1',
    "x='multi\nline # D 1'; M 2",
    "sh -c 'M 1' # D 2",
    "bash <<< 'M 1'",
    'bash <<< "M 1; M 2"',
    "cat <<< 'M 1' | bash",
    'python3 -c "import os; os.system(\'M 1\')"',
    'echo "print(1)" | python3; M 1',
    'printf \'import os\\nos.system("M 1")\\n\' | python3',
    'time M 1',
    '! M 1',
    'if M 1; then M 2; else M 3; fi',
    'wc -l <<< "D 1"; M 2',
    'cat <<< "$(M 1)"',
    "bash -c 'cat <<EOF\nD 1\nEOF\nM 2'",
    "bash -c 'bash <<EOF\nM 1\nEOF'",
    'echo "a"#b; M 1',
    'echo a # b \\\nM 1',
    # ANSI-C strings: bash decodes them before anything runs
    "bash -c $'M 1\\nM 2'",
    "$'M' 1",
    "bash <<< $'M 1'",
    "eval $'M 1; M 2'",
    "bash -c $'M\\x201'",
    "bash -c $'\\115 1'",
    "echo $'D 1\\x27'; M 2",
    "echo $'a\\\\'; M 1",
    "echo $'\\'D 1\\''; M 2",
    # >| is one operator; after an escaped > the | is a pipe and the & ends the command
    'M 1 >| out; M 2',
    'M 1 2>| out',
    'echo D 1 \\>| M 2',
    'echo D 1 \\>& M 2',
    'echo D 1 \\<& M 2',
    'echo x \\\\>| out; M 1',
)


def load_guard():
    """guard.py of the unpacked kit as a module (no bytecode is left behind in the kit)."""
    path = os.path.join(kit.kit(), "gauntlet", "hooks", "guard.py")
    spec = importlib.util.spec_from_file_location("gauntlet_guard_under_test", path)
    module = importlib.util.module_from_spec(spec)
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


def seen(guard, text, found, depth=0):
    """Markers the hook takes for commands: in the line itself and in every piece of code it descends into."""
    if depth > 8:
        return found
    code = guard.shell_code(text)
    for segment in guard.split_shell(code):
        if segment in ("(", ")"):
            continue
        words = guard.words_of(segment)
        if len(words) > 1 and words[0] in ("M", "D"):
            found.add(words[0] + words[1])
        nested = guard.shell_payloads(words) + guard.stdin_programs(segment)
        if words:
            nested += guard.inline_code_strings(os.path.basename(words[0]), words[1:])
        for inner in nested:
            if inner != text:
                seen(guard, inner, found, depth + 1)
    for inner in guard.piped_shell_code(code) + guard.command_substitutions(code):
        if inner != text:
            seen(guard, inner, found, depth + 1)
    return found


@unittest.skipUnless(shutil.which("bash") and shutil.which("python3"), "needs bash and python3")
class ReaderAgainstBash(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.guard = load_guard()
        cls.root = tempfile.mkdtemp(prefix="gauntlet-reader-")
        os.makedirs(os.path.join(cls.root, "bin"))
        os.makedirs(os.path.join(cls.root, "work"))
        for name in ("M", "D"):
            path = os.path.join(cls.root, "bin", name)
            kit.write(path, "#!/bin/sh\nprintf '%s%s\\n' " + name + ' "$1" >> "$GAUNTLET_MARKERS"\n')
            os.chmod(path, 0o755)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def executed(self, command):
        log = os.path.join(self.root, "markers")
        open(log, "w").close()
        env = dict(os.environ, PATH=os.path.join(self.root, "bin") + os.pathsep + os.environ["PATH"],
                   GAUNTLET_MARKERS=log)
        subprocess.run(["bash", "-c", command], cwd=os.path.join(self.root, "work"), env=env, timeout=60,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return set(kit.read(log).split())

    def test_whatever_bash_runs_the_guard_sees_and_data_is_never_a_command(self):
        for command in CORPUS:
            with self.subTest(command=command):
                ran, found = self.executed(command), seen(self.guard, command, set())
                self.assertEqual(sorted(m for m in ran if m.startswith("D")), [], "the corpus is wrong: bash ran data")
                self.assertEqual(sorted(ran - found), [], "bash ran it, the guard did not see it")
                self.assertEqual(sorted(m for m in found if m.startswith("D")), [], "data taken for a command")

    def test_the_corpus_exercises_bash(self):
        ran = set()
        for command in CORPUS:
            ran |= self.executed(command)
        self.assertGreater(len(ran), 4)

    def test_reading_its_own_output_changes_nothing(self):
        for command in CORPUS:
            with self.subTest(command=command):
                once = self.guard.shell_code(command)
                self.assertEqual(self.guard.shell_code(once), once)

    def test_a_reader_failure_leaves_the_raw_command(self):
        self.assertEqual(self.guard.shell_code(None), None)

    def test_an_ansi_c_string_that_is_never_closed_stays_as_written(self):
        # bash runs nothing of it; the reader keeps every character instead of guessing a word
        for command in ("echo $'abc", "echo $'ab\\'", "ls; echo $'x\\'"):
            with self.subTest(command=command):
                self.assertEqual(self.guard.shell_code(command), command)


# the target of each redirection is built in another way; every command writes one file of the tree below
REDIRECTIONS = (
    "echo x > 'gauntlet'/config/gauntlet.properties",
    'echo x > "gauntlet"/config/gauntlet.properties',
    "echo x > gaunt'let'/config/gauntlet.properties",
    "echo x >> gauntlet''/config/gauntlet.properties",
    "echo x > gaunt\\let/config/gauntlet.properties",
    "echo x > $'gauntlet'/config/gauntlet.properties",
    "echo x > $'\\147auntlet'/config/gauntlet.properties",
    'echo x > "$CLAUDE_PROJECT_DIR"/gauntlet/config/gauntlet.properties',
    "echo x > gauntle?/config/gauntlet.properties",
    "echo x > gauntl[e]t/config/*.properties",
    "echo x >& gauntlet/config/gauntlet.properties",
    "echo x 1>&gauntlet/config/gauntlet.properties",
    "echo x &> 'gauntlet'/config/gauntlet.properties",
    "echo x &>> gauntlet/config/gauntlet.properties",
    "echo x >| gauntlet/config/gauntlet.properties",
    "echo x >|'gauntlet'/config/gauntlet.properties",
    "echo x 2>| gauntlet/config/gauntlet.properties",
    "echo x 1<> gauntlet/config/gauntlet.properties",
    "echo x > 'notes dir'/'a b.txt'",
    "cd gauntlet && echo x > 'config'/gauntlet.properties",
    "(echo x) > 'gauntlet'/config/gauntlet.properties",
    "{ echo x; } >| gauntlet/config/gauntlet.properties",
    "echo x | tee >(cat > 'gauntlet'/config/gauntlet.properties) > /dev/null",
    'echo x > /dev/null 2>&1; echo y > gaunt"let"/config/gauntlet.properties',
)
# a file descriptor is no file
NO_FILE = ("echo x >&2", "echo x 2>&1", "echo x >&-", "echo x 1>&2-", "echo x > >(cat)",
           'exec {fd}>&2; echo x 2>&"$fd"')
# >& with a word the guard cannot compute (a variable): bash writes the file after >& and 1>&, and after any other
# descriptor or {name} takes the word for a descriptor - one that is no number is an "ambiguous redirect", no file
UNKNOWN_AFTER_DUP = (
    ('f=out.txt; echo x >&"$f"', True),
    ('f=out.txt; echo x 1>&"$f"', True),
    ('f=out.txt; echo x 01>&"$f"', True),
    ('f=out.txt; echo x >& "$f"', True),
    ('f=out.txt; echo x a2>&"$f"', True),
    ('f=out.txt; echo x 2 >&"$f"', True),
    ('f=out.txt; { echo x; }>&"$f"', True),
    ('f=out.txt; echo x 2>&"$f"', False),
    ('f=out.txt; echo x 3>&"$f"', False),
    ('f=out.txt; (echo x)2>&"$f"', False),
    ('f=out.txt; exec {fd}>&"$f"', False),
    ('exec {saved}>&2; echo x 2>&"$saved"', False),
)


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class RedirectionsAgainstBash(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.guard = load_guard()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="gauntlet-redirect-")
        self.addCleanup(self.tmp.cleanup)
        self.work = os.path.realpath(self.tmp.name)

    def tree(self):
        """{path: content} of every file under the work directory."""
        files = {}
        for top, _, names in os.walk(self.work):
            for name in names:
                path = os.path.join(top, name)
                files[path] = kit.read(path)
        return files

    def written_by_bash(self, command, expect_write=False):
        shutil.rmtree(self.work)
        kit.write(os.path.join(self.work, "gauntlet", "config", "gauntlet.properties"), "original\n")
        os.makedirs(os.path.join(self.work, "notes dir"))
        before = self.tree()
        subprocess.run(["bash", "-c", command], cwd=self.work, env=dict(os.environ, CLAUDE_PROJECT_DIR=self.work),
                       timeout=60, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # A process substitution (`>(cat > f)`) writes asynchronously: bash may exit before it does,
        # and under load the corpus check flaked. Wait for the write when one is expected.
        deadline = time.monotonic() + 5
        while True:
            written = {path for path, text in self.tree().items() if before.get(path) != text}
            if written or not expect_write or time.monotonic() > deadline:
                return written
            time.sleep(0.05)

    def judged_by_guard(self, command):
        """The files the guard judges as written by a redirection, read the way command_violation reads them."""
        g = self.guard
        code = g.shell_code(command)
        neutral = g.QUOTED.sub(lambda m: re.sub(r"[>;&|()`\n]", "_", m.group(0)), code)
        files = set()
        for segment, _, at in g.walk(g.segments_scoped(neutral), self.work, self.work):
            for target in g.redirect_targets(segment, at, self.work):
                files.add(os.path.normpath(os.path.join(at, g.expand(target, at, self.work))))
        return files

    def test_every_file_bash_writes_is_judged(self):
        for command in REDIRECTIONS:
            with self.subTest(command=command):
                written = self.written_by_bash(command, expect_write=True)
                self.assertTrue(written, "the corpus is wrong: bash wrote nothing")
                self.assertEqual(sorted(written - self.judged_by_guard(command)), [], "bash wrote it, the guard did not judge it")

    def test_a_file_descriptor_is_no_file(self):
        for command in NO_FILE:
            with self.subTest(command=command):
                self.assertEqual(self.written_by_bash(command), set(), "the corpus is wrong: bash wrote a file")
                self.assertEqual(self.judged_by_guard(command), set())

    def test_a_variable_after_the_duplication_operator_is_a_file_where_bash_makes_one(self):
        # review of 7061885: f578834 took every word it could not compute after >& for a descriptor, and the reviewer
        # wrote through `>&"$output"`; efa4c50 had taken it for a file even after 2>&, and denied restoring stderr
        g = self.guard
        for command, writes in UNKNOWN_AFTER_DUP:
            with self.subTest(command=command):
                self.assertEqual(bool(self.written_by_bash(command)), writes, "the corpus is wrong")
                code = g.shell_code(command)
                neutral = g.QUOTED.sub(lambda m: re.sub(r"[>;&|()`\n]", "_", m.group(0)), code)
                targets = [t for segment, _, at in g.walk(g.segments_scoped(neutral), self.work, self.work)
                           for t in g.redirect_targets(segment, at, self.work)]
                self.assertEqual(bool(targets), writes, targets)


class UnreadableCommand(unittest.TestCase):
    """A command the guard cannot read in time or at all is refused: a hook that crashes or exceeds Claude Code's timeout
    lets the command run (review of 7061885: 1000 nested $( ... ) overflowed the reader, 300 took a minute)."""

    @classmethod
    def setUpClass(cls):
        cls.guard = load_guard()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="gauntlet-unreadable-")
        self.addCleanup(self.tmp.cleanup)
        self.ctx = self.guard.Context(self.tmp.name)

    @staticmethod
    def nested(levels, quoted_paren=False):
        command = "touch gauntlet/config/x"
        for _ in range(levels):
            command = f"echo ')' $({command})" if quoted_paren else f"echo $({command})"
        return command

    def test_deep_nesting_is_refused_before_it_is_read(self):
        reason = self.guard.bash_violation("main", self.nested(300), self.ctx, self.tmp.name)
        self.assertIn("cannot judge", reason or "")
        self.assertIn("300 levels", reason)

    def test_a_reading_that_overflows_is_refused(self):
        command = self.nested(1000, quoted_paren=True)
        self.assertLessEqual(self.guard.nesting_depth(command), self.guard.MAX_NESTING, "the count must be fooled here")
        self.assertIn("nests too deeply", self.guard.bash_violation("main", command, self.ctx, self.tmp.name) or "")

    @unittest.skipUnless(hasattr(signal, "SIGALRM"), "needs SIGALRM")
    def test_a_reading_that_runs_out_of_time_is_refused(self):
        command = self.nested(300, quoted_paren=True)
        self.assertLessEqual(self.guard.nesting_depth(command), self.guard.MAX_NESTING, "the count must be fooled here")
        before = self.guard.JUDGE_SECONDS
        self.guard.JUDGE_SECONDS = 1
        try:
            reason = self.guard.bash_violation("main", command, self.ctx, self.tmp.name)
        finally:
            self.guard.JUDGE_SECONDS = before
        self.assertIn("longer than 1 s", reason or "")

    def test_a_command_of_ordinary_depth_is_judged_as_before(self):
        reason = self.guard.bash_violation("main", self.nested(10), self.ctx, self.tmp.name)
        self.assertIn("could modify gauntlet", reason or "")


class InlineCodeAndVariableRefusalHints(unittest.TestCase):
    """Revision 4.22.0, item 2: guard refusal hints on inline code and unresolved written paths."""

    INLINE_HINT = (
        "inline code is judged by its whole text: a protected path or name anywhere in it is a refusal, whatever it "
        "really writes. To read, use the file read or search tool (or `cat`, `rg`, `sed -n`); to write a file outside "
        "the protected paths, use the file write or edit tool"
    )
    VAR_HINT = "the written path comes from a variable or a substitution: spell the path out"

    @classmethod
    def setUpClass(cls):
        cls.guard = load_guard()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="gauntlet-hints-")
        self.addCleanup(self.tmp.cleanup)
        kit.write(os.path.join(self.tmp.name, "gauntlet", "CLAUDE.md"), "# kit\n")
        self.ctx = self.guard.Context(self.tmp.name)

    def test_inline_code_and_heredoc_refusals_carry_the_hint_and_owner_text(self):
        for cmd in (
            "python3 -c \"print(open('gauntlet/CLAUDE.md').read())\"",
            "node -e \"console.log(require('fs').readFileSync('.claude/settings.json','utf8'))\"",
            "ruby -e \"puts File.read('gauntlet/CLAUDE.md')\"",
            "python3 - <<'EOF'\nprint(open('gauntlet/CLAUDE.md').read())\nEOF",
            "python3 <<EOF\nprint(open('gauntlet/CLAUDE.md').read())\nEOF",
        ):
            with self.subTest(cmd=cmd):
                r = self.guard.bash_violation("main", cmd, self.ctx, self.tmp.name)
                self.assertIn("Human-owned files and the specification change only through the human.", r or "")
                self.assertIn(self.INLINE_HINT, r or "")
        uc = self.guard.bash_violation("main", "python3 -c \"open('~/.env').read()\"", self.ctx, self.tmp.name)
        self.assertIn("Do not touch it.", uc or "")
        self.assertIn(self.INLINE_HINT, uc or "")

    def test_variable_and_substitution_refusals_carry_spell_the_path_out_where_specified(self):
        for agent, cmd in (
            ("main", "D=/tmp/out; cp gauntlet/CLAUDE.md $D/"),
            ("main", "cp gauntlet/CLAUDE.md $(mktemp -d)/"),
            ("main", "cp ~/.env $D/"),
            ("hardener", "D=/tmp/out; cp gauntlet/CLAUDE.md $D/"),
            ("specifier", "D=/tmp/out; cp gauntlet/CLAUDE.md `mktemp -d`/"),
        ):
            with self.subTest(agent=agent, cmd=cmd):
                self.assertIn(self.VAR_HINT, self.guard.bash_violation(agent, cmd, self.ctx, self.tmp.name) or "")
        # Unchanged per 7.6.3 (8.6.4): exact refusal text for known path, read-only unexpanded_reason, and cd not followed
        for agent, cmd, expected in (
            ("main", "cp /tmp/x gauntlet/CLAUDE.md",
             "This command could modify gauntlet, which the main agent must not change. "
             "Human-owned files and the specification change only through the human."),
            ("reviewer", "D=/tmp/out; cp /tmp/x $D/",
             "The reviewer is read-only: outside the project it writes only where the guard reads the path as written, "
             "and $D/ holds a variable, a substitution or ~ whose value the same line may set. "
             "Write the full path (/tmp/notes.txt, <clone>/src/...) or ./name after cd; else report findings instead."),
            ("main", "cd - && touch agents.md",
             "This command could modify AGENTS.md, which the main agent must not change. "
             "Human-owned files and the specification change only through the human."),
        ):
            with self.subTest(unchanged_763=(agent, cmd)):
                got = self.guard.bash_violation(agent, cmd, self.ctx, self.tmp.name)
                self.assertEqual(got, expected)
                self.assertNotIn(self.VAR_HINT, got)
        # 8.3.2: no hint on resolved target when substitution follows, hint when real destination went into substitution
        for cmd in (
            "rm gauntlet/CLAUDE.md $(cat /tmp/list)",
            "chmod +x gauntlet/CLAUDE.md $(echo)",
            "cp -t gauntlet/ $(printf %s /tmp/source)",
        ):
            with self.subTest(no_hint=cmd):
                r = self.guard.bash_violation("main", cmd, self.ctx, self.tmp.name)
                self.assertIsNotNone(r, cmd)
                self.assertNotIn(self.VAR_HINT, r)
        r_spec = self.guard.bash_violation("specifier", "cp /tmp/x src/test/java/T.java $(date)", self.ctx, self.tmp.name)
        self.assertIn(self.VAR_HINT, r_spec or "")

    def test_831_substitution_in_source_word_judges_statement_and_allows_unprotected_target(self):
        for agent in ("main", "hardener", "specifier"):
            for op in ("cp", "mv"):
                for sub in ("$(echo a)", "`echo a`", "$((1+1))"):
                    for dst in ("gauntlet/x", ".claude/x", "gauntlet/config/x"):
                        cmd = f"{op} /tmp/{sub} {dst}"
                        with self.subTest(agent=agent, deny=cmd):
                            r = self.guard.bash_violation(agent, cmd, self.ctx, self.tmp.name)
                            self.assertIsNotNone(r, cmd)
                            self.assertIn(self.VAR_HINT, r)
                    ok_cmd = f"{op} /tmp/{sub} /tmp/out"
                    with self.subTest(agent=agent, allow=ok_cmd):
                        self.assertIsNone(self.guard.bash_violation(agent, ok_cmd, self.ctx, self.tmp.name), ok_cmd)

    def test_834_run_logged_in_shell_background_is_refused_with_run_in_background_hint(self):
        base = "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast"
        for agent in ("main", "hardener", "specifier", "reviewer", "checker"):
            self.assertIsNone(self.guard.bash_violation(agent, base, self.ctx, self.tmp.name), agent)
            for cmd in (f"{base} &", f"nohup {base}", f"setsid {base}", f"{base} & disown", f"{base} ; disown"):
                with self.subTest(agent=agent, bg=cmd):
                    r = self.guard.bash_violation(agent, cmd, self.ctx, self.tmp.name)
                    self.assertIsNotNone(r, cmd)
                    self.assertIn("run_in_background", r)


if __name__ == "__main__":
    unittest.main()
