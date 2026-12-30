"""The guard reads a command line the way bash does (gauntlet/hooks/guard.py, shell_code and the scanners).

Every command of the corpus uses two programs: `M <n>` is a command the guard must see whenever bash runs it,
`D <n>` is text that bash never runs - a comment, a heredoc body, a quoted word - and that the guard must never
take for a command. Each command is executed by the real bash and read by the hook; the two sets are compared.
Not in the corpus: a shell function defined in the same command that runs its arguments
(`f() { "$@"; }; f bash <<EOF ...`) - the hook cannot know what the function does, and refuses the line: `"$@"`
is a command word it does not read (contract 10.1, MadeCommandWord).

The files a redirection writes are compared with bash the same way: every file bash writes through `>`, `>>`,
`>|`, `&>`, `>&` or `<>` is one the guard judges, whatever quotes, backslashes or globs build its name.
"""
import importlib.util
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

import kit

def as_word(path):
    """The path as one word of a command line, wherever a form puts it: outside quotes, in the code a quoted string
    hands to another shell, in the body of a substitution. Every character that is not of a plain name is escaped
    (contract 11.9.3, Astra 19): written as it is, a path with a space in it was two operands, and with TMPDIR in
    such a directory the fixtures judged other commands than the ones their tests name."""
    return re.sub(r"[^\w/.+:@%,-]", lambda m: "\\" + m.group(0), path)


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
    # contract 11.5.2 - what a double-quoted string holds is a context of its own, with quotes of its own.
    # A string inside a substitution inside a string: the outer string goes on after it
    'echo "$(echo "D 1"; M 2)"; M 3',
    'echo "a $(echo "b $(echo "D 1"; M 2)")"; M 3',
    'x="$(echo "it\'s D 1")"; M 2',
    'echo "$(echo ")" "D 1")"; M 2',
    'echo "$(echo \'D 1\' ")")"; M 2',
    'echo "$(printf %s "a;b" "c|d")" && M 1',
    # a quote inside the substitution pairs inside it: what follows the string is a command of the line
    'echo "$(: \'"\')" && M 1 && : \'"\'',
    'echo "$(: "\'")" && M 1 && : "\'"',
    'echo "$(: \\")" ; M 1 ; : "$(: \\")"',
    # backticks: the body ends at the next backtick that is not escaped, whatever quotes it holds
    'echo "`: \'"\'`" && M 1 && : \'"\'',
    'echo "`echo \\"D 1\\"; M 2`"; M 3',
    'echo "`echo "D 1"; M 2`"; M 3',
    'echo `echo "D 1"; M 2`; M 3',
    'echo "`echo \\`M 1\\``"; M 2',
    ': `: "` ; M 1 ; : `"`',
    'echo `cat <<EOF`\nM 1\nEOF',
    # ${ ... } in a string: a `"` opens a string that ends inside it
    'echo "${X:-"\'"}" && M 1 && : "\'"',
    'echo "${X:-"D 1; D 2"}" "${Y:-\'D 3\'}"; M 4',
    'echo "${X:-"$(M 1)"}"; M 2',
    'echo "${X:-`M 1`}"; M 2',
    'echo "${X:-${Y:-"D 1"}}"; M 2',
    'echo "${X:-\\}; D 1}"; M 2',
    # a backslash before n, t or r between the single quotes of a pair in it means nothing to bash or to zsh
    'X=a:b; echo "${X//:/$\'\\n\'}" && M 1 && : "\'"',
    'echo "${X:-$\'D 1\\tD 2\'}"; M 3',
    # an arithmetic expansion in a string
    'echo "$(( 1 + $(M 1 >/dev/null; echo 2) ))"; M 2',
    'echo "$(( (1 + 2) * 3 ))"; M 1',
    'echo "$[ 1 + $(M 1 >/dev/null; echo 2) ]"; M 2',
    'a=(1 2); echo "$[ a[0] + 1 ]"; M 1',
    # a backslash before a quote outside quotes: no string opens
    'echo \\" ; M 1 ; echo " "',
    "echo \\' ; M 1 ; echo ' '",
    'echo \\"\nM 1\necho "',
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


def judged(guard, text, found, depth=0):
    """The same markers in the line as the rules of a simple command read it - neutralised(), where what is text
    inside quotes is written as _ - and in every piece of code the hook descends into."""
    if depth > 8:
        return found
    code = guard.shell_code(text)
    for segment in guard.segments_scoped(guard.neutralised(code)):
        words = [] if segment in ("(", ")") else guard.words_of(segment)
        if len(words) > 1 and words[0] in ("M", "D"):
            found.add(words[0] + words[1])
    nested = guard.piped_shell_code(code) + guard.command_substitutions(code)
    for segment in guard.split_shell(code):
        if segment not in ("(", ")"):
            words = guard.words_of(segment)
            nested += guard.shell_payloads(words) + guard.stdin_programs(segment)
            if words:
                nested += guard.inline_code_strings(os.path.basename(words[0]), words[1:])
    for inner in nested:
        if inner != text:
            judged(guard, inner, found, depth + 1)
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

    def test_1152_the_line_the_rules_judge_holds_the_same_commands(self):
        # 11.5.2: the quoted parts of a line are told by one scanner, so the line with its quoted text written
        # as _ (neutralised) holds every command bash runs, and no data, as the line itself does
        for command in CORPUS:
            with self.subTest(command=command):
                ran, found = self.executed(command), judged(self.guard, command, set())
                self.assertEqual(sorted(ran - found), [], "bash ran it, the rules do not judge it")
                self.assertEqual(sorted(m for m in found if m.startswith("D")), [], "data judged as a command")

    def test_1152_neutralising_keeps_every_offset(self):
        for command in CORPUS:
            with self.subTest(command=command):
                code = self.guard.shell_code(command)
                neutral = self.guard.neutralised(code)
                self.assertEqual(len(neutral), len(code))
                self.assertEqual([k for k in range(len(code)) if neutral[k] != code[k] and neutral[k] != "_"], [])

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
        neutral = g.neutralised(code)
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
                neutral = g.neutralised(code)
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
            ("tester", "D=/tmp/out; cp gauntlet/CLAUDE.md $D/"),
            ("tester", "D=/tmp/out; cp gauntlet/CLAUDE.md `mktemp -d`/"),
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
        r_tester = self.guard.bash_violation("tester", "cp /tmp/x src/test/java/T.java $(date)", self.ctx, self.tmp.name)
        self.assertIn(self.VAR_HINT, r_tester or "")

    def test_831_substitution_in_source_word_is_matched_as_text_and_only_the_main_agent_writes_elsewhere(self):
        for agent in ("main", "tester"):
            for op in ("cp", "mv"):
                for sub in ("$(echo a)", "`echo a`", "$((1+1))"):
                    for dst in ("gauntlet/x", ".claude/x", "gauntlet/config/x"):
                        cmd = f"{op} /tmp/{sub} {dst}"
                        with self.subTest(agent=agent, deny=cmd):
                            r = self.guard.bash_violation(agent, cmd, self.ctx, self.tmp.name)
                            self.assertIsNotNone(r, cmd)
                            self.assertIn(self.VAR_HINT, r)
                    ok_cmd = f"{op} /tmp/{sub} /tmp/out"
                    with self.subTest(agent=agent, outside=ok_cmd):
                        r = self.guard.bash_violation(agent, ok_cmd, self.ctx, self.tmp.name)
                        if agent == "main":
                            self.assertIsNone(r, ok_cmd)
                        else:                   # contract 9.4.2: a role with a scope - a refusal whatever the target
                            self.assertIn(self.VAR_HINT, r or "")

    def test_5_3_1_run_logged_writes_the_journals_next_to_its_log(self):
        # review of PR #41 (Carbon 3): --run-logged writes <log>.journal.jsonl and <log>.quick.journal.jsonl next to the
        # log and its stamp - the guard judges each of them as a write
        from unittest import mock
        judged = []
        real = self.guard.write_violation

        def spy(agent, target, *rest):
            judged.append(target)
            return real(agent, target, *rest)
        with mock.patch.object(self.guard, "write_violation", spy):
            self.assertIsNone(self.guard.bash_violation(
                "main", "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast --log /tmp/fast.log", self.ctx,
                self.tmp.name))
        for target in ("/tmp/fast.log", "/tmp/fast.log.stamp.json", "/tmp/fast.log.journal.jsonl",
                       "/tmp/fast.log.quick.journal.jsonl"):
            self.assertIn(target, judged)

    def test_834_run_logged_in_shell_background_is_refused_with_run_in_background_hint(self):
        base = "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast"
        for agent in ("main", "tester", "reviewer", "precheck-card"):
            self.assertIsNone(self.guard.bash_violation(agent, base, self.ctx, self.tmp.name), agent)
            for cmd in (f"{base} &", f"nohup {base}", f"setsid {base}", f"{base} & disown"):
                with self.subTest(agent=agent, bg=cmd):
                    r = self.guard.bash_violation(agent, cmd, self.ctx, self.tmp.name)
                    self.assertIsNotNone(r, cmd)
                    self.assertIn("run_in_background", r)
            # contract 9.5.2: a disown with no background job that holds the run refuses nothing - the run of
            # `RUN ; disown` is over, in the foreground, before disown is read
            self.assertIsNone(self.guard.bash_violation(agent, f"{base} ; disown", self.ctx, self.tmp.name), agent)


class SubstitutedWritesAndCommandWords(unittest.TestCase):
    """Revision 4.22.0, contract 9.4: a writing command whose words go on into a substitution, and a command word that
    bash makes from a substitution or a variable. `SRC` in a command is a file outside the project.
    Contract 10.1 made 9.4.3 stricter: such a command word is a refusal for every role, and the hint says so."""

    VAR_HINT = "the written path comes from a variable or a substitution: spell the path out."
    WORD_HINT = ("the name of this command comes from a variable, a substitution, a brace expansion or a pattern, so the "
                 "guard cannot tell what it runs: spell the command out.")
    WORD_REFUSED = "This command is refused for every role: the guard cannot read {} as the name of a command. " + WORD_HINT
    OWNER = "Human-owned files and the specification change only through the human."
    FEATURE = "src/acceptanceTest/resources/features/order.feature"

    @classmethod
    def setUpClass(cls):
        cls.guard = load_guard()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="gauntlet-substituted-")
        self.addCleanup(self.tmp.cleanup)
        self.project = os.path.join(os.path.realpath(self.tmp.name), "service")
        for rel, text in (("gauntlet/CLAUDE.md", "# kit\n"), ("gauntlet/config/gauntlet.properties", "module=\n"),
                          (".claude/settings.json", "{}\n"), ("src/main/java/x/Order.java", "package x; class Order {}\n"),
                          ("src/test/java/T.java", "class T {}\n"), ("build.gradle", "plugins { id 'java' }\n"),
                          ("README.md", "# service\n"), ("docs/x.md", "x\n"), (self.FEATURE, "Feature: order\n")):
            kit.write(os.path.join(self.project, rel), text)
        # a branch without a base to compare with: the specification is not frozen, the specifier may write it
        subprocess.run(["git", "init", "-q", self.project], check=True, capture_output=True)
        # SRC of a command: a file outside the project, in a directory with a space in its name
        self.src = kit.write(os.path.join(os.path.realpath(self.tmp.name), "outside dir", "a-src"), "source\n")
        self.ctx = self.guard.Context(self.project)

    def judge(self, agent, command):
        return self.guard.bash_violation(agent, command.replace("SRC", as_word(self.src)), self.ctx, self.project)

    def test_941_a_write_that_goes_on_into_a_substitution_is_judged_by_the_whole_command(self):
        # 9.4.1: the statement of such a segment was cut at ; && || and a newline with no regard to nesting, and taken
        # by the first place its text occurs; a process substitution did not count as one at all.
        bodies = ("$(true; true)", "$(true && true)", "$(true || true)", "$(true\ntrue)", "`true; true`",
                  "$(printf '')", "`printf ''`", "$((0))", "$(true; true)$(true)", "$((0))`true`")
        main = [f"cp SRC{body} gauntlet/CLAUDE.md" for body in bodies]
        main += [f"cp SRC$(true; true) {target}" for target in
                 ("gauntlet/config/gauntlet.properties", ".claude/settings.json", "~/.claude/settings.json", "AGENTS.md")]
        main += [f"{tool} SRC$(true; true) gauntlet/CLAUDE.md" for tool in ("mv", "install -m 644", "ln -f", "rsync")]
        main += ["echo cp SRC ; cp SRC$(printf '') gauntlet/CLAUDE.md",
                 ": cp SRC && cp SRC$(printf '') gauntlet/config/gauntlet.properties",
                 "cp SRC <(true) gauntlet/", "cp SRC >(cat) gauntlet/", "cp SRC <(true) gauntlet/config/",
                 # the cost of reading the whole line: a protected path that a neighbour only reads
                 "mkdir -p /tmp/out-$(date +%s) && cat gauntlet/CLAUDE.md", "touch /tmp/mark-$(date +%s); ls gauntlet/"]
        # the words of the same command after the substitution are its operands, whatever quotes they stand in
        main += ["cp SRC$(true; true) 'gauntlet/CLAUDE.md'", 'cp SRC$(printf \'\') "gauntlet/CLAUDE.md"',
                 "cp SRC <(true) 'gauntlet/'", 'mv SRC`true; true` "gauntlet/config/gauntlet.properties"',
                 "cp SRC$(true)$(true) 'gauntlet/CLAUDE.md'", "cp SRC$((0))$(true) 'AGENTS.md'", "cp $(echo SRC) -t 'gauntlet/'",
                 'cp SRC$(true; true) "$CLAUDE_PROJECT_DIR/gauntlet/CLAUDE.md"']
        cases = [("main", command) for command in main]
        cases += [("tester", "cp SRC$(true; true) src/main/java/x/Order.java"),
                  ("tester", "cp SRC$(true; true) gauntlet/CLAUDE.md"),
                  ("tester", "echo cp SRC ; cp SRC$(printf '') src/main/java/x/Order.java"),
                  ("tester", "cp SRC <(true) src/main/java/x/"),
                  ("tester", "cp SRC$(true; true) 'src/main/java/x/Order.java'"),
                  ("tester", "cp SRC <(true) gauntlet/config/"),
                  ("tester", "cp SRC$(true; true) 'gauntlet/CLAUDE.md'")]
        for agent, command in cases:
            with self.subTest(agent=agent, refused=command):
                reason = self.judge(agent, command)
                self.assertIsNotNone(reason, command)
                self.assertIn(self.OWNER, reason)
                self.assertTrue(reason.endswith(self.VAR_HINT), reason)
        for command in ("cp SRC$(true; true) ~/.gradle/init.d/x.gradle", "cp SRC$(true; true) ~/.env"):
            with self.subTest(agent="main", refused=command):       # the user's configuration, named in the text
                reason = self.judge("main", command) or ""
                self.assertIn("Do not touch it.", reason)
                self.assertTrue(reason.endswith(self.VAR_HINT), reason)
        for agent in ("reviewer", "precheck-card"):
            for command in ("cp SRC$(true; true) /tmp/out", "cp SRC <(true) /tmp/", "cp SRC$(true; true) gauntlet/CLAUDE.md"):
                with self.subTest(agent=agent, refused=command):
                    self.assertIn(f"The {agent} is read-only", self.judge(agent, command) or "")

    def test_941_the_main_agent_still_writes_where_no_protected_path_is_named(self):
        for command in ("cp SRC$(true; true) /tmp/out", "cp SRC$(printf '') build.gradle", "mv SRC`echo a` docs/y.md",
                        "cp SRC <(true) /tmp/", "tee >(cat) < README.md", "mkdir -p /tmp/out-$(date +%s) && cat README.md",
                        "touch /tmp/mark-$(date +%s); ls docs/", "cp SRC$((0)) src/main/java/x/Order.java",
                        "cp SRC$(true; true) '/tmp/out'", 'cp SRC$(true; true) "/tmp/out dir"', "cp SRC$(true)$(true) docs/y.md",
                        # quoted text of a neighbour is no word of the writing command: as with a path from a variable
                        'mkdir -p /tmp/out-$(date +%s) && cat "gauntlet/CLAUDE.md"'):
            with self.subTest(allowed=command):
                self.assertIsNone(self.judge("main", command), command)

    def test_941_what_was_refused_before_is_refused_as_before(self):
        owner = "This command could modify {}, which the {} agent must not change. " + self.OWNER
        for agent, command, expected in (
            ("main", "cp SRC gauntlet/CLAUDE.md", owner.format("gauntlet", "main")),
            ("main", "cp SRC .claude/settings.json", owner.format(".claude", "main")),
            ("tester", "cp SRC src/main/java/x/Order.java", owner.format("src/main", "tester")),
            ("tester", "cp SRC gauntlet/CLAUDE.md", owner.format("gauntlet", "tester")),
            ("main", "D=gauntlet/CLAUDE.md; cp SRC $D", owner.format("gauntlet", "main") + " " + self.VAR_HINT),
            ("main", "cp SRC$(printf '') gauntlet/CLAUDE.md", owner.format("gauntlet", "main") + " " + self.VAR_HINT),
        ):
            with self.subTest(agent=agent, command=command):
                self.assertEqual(self.judge(agent, command), expected)

    def test_942_a_role_with_a_scope_is_refused_every_write_that_goes_on_into_a_substitution(self):
        # 9.4.2, the owner's decision: as with a path from a variable, the role is refused whatever follows the
        # substitution - the text match knows the protected paths, not the role's scope.
        scope = {"tester": ("build.gradle", "README.md", "docs/x.md", "/tmp/out", "build/tmp/x", "src/test/java/T.java",
                            "docs/registry/tasks/r-tester.md")}
        said = {"tester": "The tester may only change files under src/test/, src/acceptanceTest/java/, "
                          "docs/registry/tasks/*-tester.md, docs/registry/release-*.md "
                          "(the words of this command go on into a substitution, and the guard does not know what it writes). "
                          + self.VAR_HINT}
        for agent, targets in scope.items():
            for target in targets:
                for form in ("cp SRC$(printf '') {}", "cp SRC`printf ''` {}", "cp SRC$(true; true) {}", "cp SRC <(true) {}",
                             "mv SRC$((0)) {}", "cp SRC$(printf '') '{}'"):
                    command = form.format(target)
                    with self.subTest(agent=agent, refused=command):
                        self.assertEqual(self.judge(agent, command), said[agent])
            for command in ("mkdir -p /tmp/h-$(date +%s)", "rm -f $(find src/test -name '*.orig')",
                            "tee $(echo x) src/test/java/T.java"):
                with self.subTest(agent=agent, refused=command):
                    self.assertEqual(self.judge(agent, command), said[agent])
        # the words before the substitution are judged as they were: here they name a directory outside the scope
        self.assertEqual(self.judge("tester", "touch docs/notes/$(date +%s).md"),
                         "The tester may only change files under src/test/, src/acceptanceTest/java/, "
                         "docs/registry/tasks/*-tester.md, docs/registry/release-*.md "
                         "(this command touches docs/notes).")
        self.assertEqual(self.judge("tester", "touch src/test/java/$(date +%s).java"), said["tester"])
        # ... as the same targets are, written out or through a variable, where they are outside the scope
        for agent, target in (("tester", "build.gradle"), ("tester", "README.md"), ("tester", "docs/x.md")):
            for command in (f"cp SRC {target}", f"D={target}; cp SRC $D"):
                with self.subTest(agent=agent, refused=command):
                    self.assertIn(f"The {agent} may only change files under ", self.judge(agent, command) or "")
        # ... and the scope itself stays open to a path that is written out, and a substitution to a command that reads
        for agent, command in (("tester", "cp SRC src/test/java/T.java"), ("tester", "cp SRC docs/registry/tasks/r-tester.md"),
                               ("tester", "cat $(ls src/test/java | head -1)"),
                               ("tester", "grep -c x $(find src -name '*.java') > /dev/null"),
                               ("tester", "./gradlew test --tests $(cat /tmp/list.txt)")):
            with self.subTest(agent=agent, allowed=command):
                self.assertIsNone(self.judge(agent, command), command)

    # `TOOL` stands for the made command word, `DST` for what the command would write
    MADE_WORDS = (
        "$(echo cp) SRC DST", "c$(printf p) SRC DST", "`echo cp` SRC DST", "$TOOL SRC DST", "X=cp; $X SRC DST",
        '"$X" SRC DST', "${X:-cp} SRC DST", '"$(echo cp)" SRC DST', '"${cmd[@]}" SRC DST',
        # after what the guard passes on the way to a command word: wrappers, keywords, assignments, redirections
        "sudo $(echo cp) SRC DST", "env A=1 $TOOL SRC DST", "env -i $TOOL SRC DST", "timeout 5 $TOOL SRC DST",
        "command $TOOL SRC DST", "exec $(echo cp) SRC DST", "nohup $TOOL SRC DST", "time $TOOL SRC DST", "! $TOOL SRC DST",
        "xargs $TOOL SRC DST < /dev/null", "if $(echo cp) SRC DST; then :; fi", "while $TOOL SRC DST; do break; done",
        "true && { $TOOL SRC DST; }", "for f in a; do $TOOL SRC DST; done", "X=$(date) $TOOL SRC DST",
        "X=a$(date)b $TOOL SRC DST", "arr[0]=1 $TOOL SRC DST", "A+=x $(echo cp) SRC DST", "2>/dev/null $TOOL SRC DST",
        ">/dev/null $(echo cp) SRC DST",
        # after every separator, and inside what holds a command line of its own
        "true || $TOOL SRC DST", "echo a | $TOOL SRC DST", "true |& $TOOL SRC DST", "true & $TOOL SRC DST",
        "true\n$TOOL SRC DST", "( `echo cp` SRC DST )", "echo $(c$(printf p) SRC DST)", "f() { $TOOL SRC DST; }; f",
        "((echo a); $TOOL SRC DST)", "case x in x) $TOOL SRC DST ;; esac", "[[ a == a ]] && $TOOL SRC DST",
        "[[ a == a && b == b ]] && $TOOL SRC DST", "[[ ( a == a ) || b == c ]] && $TOOL SRC DST",
        "echo $(( $($TOOL SRC DST) ))", "x=( $($TOOL SRC DST) )", "[[ -n $($TOOL SRC DST) ]]", 'echo "$( $TOOL SRC DST )"',
        "cat <<EOF\n$($TOOL SRC DST)\nEOF", "diff <($TOOL SRC DST) /dev/null",
        # the code of eval and the command find runs
        "eval $(echo cp) SRC DST", "eval `echo cp` SRC DST", "eval $TOOL SRC DST", 'eval "$TOOL SRC DST"',
        "bash -c '$TOOL SRC DST'", "find SRC -exec $(echo cp) {} DST \\;", "find SRC -exec $TOOL {} DST \\;",
        "find SRC -execdir c$(printf p) {} DST +",
    )

    def test_943_a_command_word_from_a_substitution_or_a_variable_is_refused(self):
        # 9.4.3: the guard knows a writing command by its name. A name bash makes from a substitution or a variable
        # was no name to it, and the statement was not judged at all - for the read-only roles neither.
        # 10.1: the main agent was refused only where the line named a protected path; now wherever it writes.
        for form in self.MADE_WORDS:
            for target in ("gauntlet/CLAUDE.md", "gauntlet/config/gauntlet.properties", ".claude/settings.json", "AGENTS.md",
                           "'gauntlet/CLAUDE.md'"):
                if target.startswith("'") and ("'" in form or '"$' in form and "SRC DST" in form.split('"$')[1].split('"')[0]):
                    continue                    # a quoted target inside a quoted payload would end the payload
                command = form.replace("DST", target)
                with self.subTest(agent="main", refused=command):
                    reason = self.judge("main", command)
                    self.assertIsNotNone(reason, command)
                    self.assertIn(self.OWNER, reason)
                    self.assertTrue(reason.endswith(self.WORD_HINT), reason)
            with self.subTest(agent="main", refused=form):
                reason = self.judge("main", form.replace("DST", "/tmp/out"))
                self.assertIsNotNone(reason, form)
                self.assertTrue(reason.startswith(self.WORD_REFUSED.split("{}")[0]), reason)
                self.assertTrue(reason.endswith(self.WORD_REFUSED.split("{}")[1]), reason)
            with self.subTest(agent="tester", refused=form):
                reason = self.judge("tester", form.replace("DST", "src/main/java/x/Order.java"))
                self.assertIn("This command could modify src/main, which the tester agent must not change.", reason or "")
                self.assertTrue(reason.endswith(self.WORD_HINT), reason)
            for agent in ("reviewer", "precheck-card"):
                for target in ("gauntlet/CLAUDE.md", "/tmp/out"):
                    with self.subTest(agent=agent, refused=form.replace("DST", target)):
                        reason = self.judge(agent, form.replace("DST", target))
                        self.assertIn(f"The {agent} is read-only", reason or "")
                        self.assertIn("holds a variable, a substitution or ~ whose value the same line may set", reason)
                        self.assertTrue(reason.endswith(self.WORD_HINT), reason)
        for target in ("~/.gradle/init.d/x.gradle", "~/.env"):
            with self.subTest(agent="main", refused=target):        # the user's configuration, named in the text
                reason = self.judge("main", f"$(echo cp) SRC {target}") or ""
                self.assertIn("Do not touch it.", reason)
                self.assertTrue(reason.endswith(self.WORD_HINT), reason)

    def test_943_the_refusal_names_the_word_the_guard_does_not_read(self):
        for command, word in (("$TOOL SRC /tmp/out", "$TOOL"), ('"$X" SRC /tmp/out', "$X"), ("${X:-cp} SRC /tmp/out", "${X:-cp}"),
                              ("$(echo cp) SRC /tmp/out", "$( ... )"), ("`echo cp` SRC /tmp/out", "$( ... )"),
                              ("c$(printf p) SRC /tmp/out", "c$( ... )"), ("$JAVA_HOME/bin/$TOOL -version", "$JAVA_HOME/bin/$TOOL")):
            with self.subTest(command=command):
                self.assertEqual(
                    self.judge("reviewer", command),
                    f"The reviewer is read-only: outside the project it writes only where the guard reads the path as "
                    f"written, and {word} holds a variable, a substitution or ~ whose value the same line may set. Write "
                    f"the full path (/tmp/notes.txt, <clone>/src/...) or ./name after cd; else report findings instead. "
                    + self.WORD_HINT)

    def test_943_a_substitution_or_a_variable_that_is_no_command_word_changes_nothing(self):
        # every line reads gauntlet/ next to the variable or the substitution: a word taken for a command word would
        # turn the read into a refusal
        read = "cat gauntlet/CLAUDE.md"
        lines = (
            # the value of an assignment, an argument
            f"X=$(date +%s) {read}", f"X=$Y; echo $X > /dev/null; {read}", f"X=a$(date +%s); {read}", f"X=$(a)$(b); {read}",
            f"X=$(a)b$(c)d; {read}", f"LOG=/tmp/run-$(date +%s).log; {read}", f"X=${{Y:-$(date)}}; {read}",
            f"arr[0]=$X; A+=$X; {read}", f"export J=$JAVA_HOME A=$(date) && {read}", f"local_x=$X {read}",
            f"echo $(date) && {read}", f"echo `date` $X; {read}", f"printf '%s\\n' $X; {read}", f"{read} | grep -c $PATTERN",
            f"{read} | head -$N", "ls $DIR gauntlet/", "2>/dev/null ls $DIR gauntlet", "grep -n x $(git ls-files gauntlet)",
            "diff <(sort README.md) <(sort gauntlet/CLAUDE.md)", f"while read -r f; do cat \"$f\"; done < <(ls gauntlet)",
            f"diff <(sort README.md) $OTHER && {read}",
            # a variable whose value the guard knows
            '"$CLAUDE_PROJECT_DIR"/gradlew gauntletFast', f"$PWD/gradlew test && {read}", f"~/bin/tool && {read}",
            # tests, expressions, arrays, patterns: words that are no commands
            f"[ $(wc -l < README.md) -gt 0 ] && {read}", f"test -f \"$F\" && {read}", f"if [ -n \"$X\" ]; then {read}; fi",
            f"[[ $X =~ ^(a|b)$ ]] && {read}", f"[[ ( $A == 1 ) && ( $B == 2 ) ]] && {read}", f"echo $((1 + $N)) && {read}",
            f"echo $(( $N + 1 )) && {read}", f"echo \"$(( $N + 1 ))\" && {read}", f"i=$(( $i + 1 )); {read}",
            f"(( $N > 1 )) && {read}", f"if (( $(wc -l < README.md) > 1 )); then {read}; fi",
            f"for ((i=0; i<$N; i++)); do {read}; done", "arr=($(ls gauntlet)); echo ${#arr[@]}", f"arr=($X $Y); {read}",
            f"case $X in a|$B) {read} ;; esac", "for f in $(ls gauntlet); do echo $f; done",
            "find gauntlet \\( -name \"$A\" -o -name b \\) -print", "find gauntlet \\( $OPTS \\) -print",
            f"f() {{ {read}; }}; f",
        )
        for command in lines:
            with self.subTest(agent="main", allowed=command):
                self.assertIsNone(self.judge("main", command), command)
        for command in lines + ("X=$(date +%s); cat README.md", "echo $(date)", "ls $DIR",
                                "diff <(sort README.md) <(sort docs/x.md)"):
            if "> /dev/null" in command and "$X >" in command:
                continue
            with self.subTest(agent="reviewer", allowed=command):
                self.assertIsNone(self.judge("reviewer", command), command)


class InstallDirectoryMode(unittest.TestCase):
    """Revision 4.22.0, contract 9.6: `install -d` and `--directory` copy nothing and create every operand. Each
    operand is what the command writes, as written; a refusal on one of them does not say that the path comes from a
    substitution."""

    VAR_HINT = "the written path comes from a variable or a substitution: spell the path out."
    OWNER = "Human-owned files and the specification change only through the human."
    FEATURES = "src/acceptanceTest/resources/features"
    MODES = ("-d", "--directory", "--dir", "-d -m 755", "-m 755 -d", "-dv", "-vd", "-d -o root -g wheel", "--mode=755 -d")

    @classmethod
    def setUpClass(cls):
        cls.guard = load_guard()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="gauntlet-install-")
        self.addCleanup(self.tmp.cleanup)
        self.project = os.path.join(os.path.realpath(self.tmp.name), "service")
        for rel, text in (("gauntlet/CLAUDE.md", "# kit\n"), (".claude/settings.json", "{}\n"), ("docs/x.md", "x\n"),
                          ("src/main/java/x/Order.java", "package x; class Order {}\n"), ("src/test/java/T.java", "class T {}\n"),
                          (self.FEATURES + "/order.feature", "Feature: order\n")):
            kit.write(os.path.join(self.project, rel), text)
        # a branch without a base to compare with: the specification is not frozen, the specifier may write it
        subprocess.run(["git", "init", "-q", self.project], check=True, capture_output=True)
        self.ctx = self.guard.Context(self.project)

    def judge(self, agent, command):
        return self.guard.bash_violation(agent, command, self.ctx, self.project)

    def test_96_every_operand_of_the_directory_mode_is_written(self):
        # the guard took the last operand for what install writes, in this mode as well
        kept = "This command could modify {}, which the {} agent must not change. " + self.OWNER
        read_only = "The {} is read-only: no file or git state changes. Report findings instead."
        refused = (
            ("main", "gauntlet/newdir /tmp/out", kept.format("gauntlet", "main")),
            ("main", "gauntlet/hooks/new docs/newdir", kept.format("gauntlet", "main")),
            ("main", ".claude/newdir docs/newdir /tmp/out", kept.format(".claude", "main")),
            ("main", "docs/a gauntlet/a docs/b", kept.format("gauntlet", "main")),
            ("tester", "src/main/java/newdir src/test/java/newdir", kept.format("src/main", "tester")),
            ("tester", "docs/newdir src/test/java/newdir",
             "The tester may only change files under src/test/, src/acceptanceTest/java/, "
             "docs/registry/tasks/*-tester.md, docs/registry/release-*.md "
             "(this command touches docs/newdir)."),
            ("reviewer", "docs/newdir /tmp/out", read_only.format("reviewer")),
            ("precheck-card", "src/test/java/newdir /tmp/out", read_only.format("precheck-card")),
        )
        for mode in self.MODES:
            for agent, operands, said in refused:
                command = f"install {mode} {operands}"
                with self.subTest(agent=agent, refused=command):
                    self.assertEqual(self.judge(agent, command), said)
        # every operand where the role may write: no refusal
        for mode in self.MODES:
            for agent, operands in (("main", "docs/a build/b /tmp/out"), ("main", "src/main/java/a src/test/java/b"),
                                    ("tester", "src/test/java/a src/acceptanceTest/java/b docs/registry/tasks"),
                                    ("reviewer", "/tmp/out/a /tmp/out/b")):
                command = f"install {mode} {operands}"
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)

    def test_96_without_the_directory_mode_install_writes_its_last_operand_as_before(self):
        for agent, command in (("main", "install -m 644 gauntlet/CLAUDE.md /tmp/out"),
                               ("main", "install gauntlet/CLAUDE.md .claude/settings.json docs/"),
                               ("main", "install -D gauntlet/CLAUDE.md /tmp/out/a/b"),
                               ("tester", "install -m 644 src/main/java/x/Order.java src/test/java/Order.java"),
                               ("tester", "install -D docs/x.md src/test/java/a/b/x.md")):
            with self.subTest(agent=agent, allowed=command):
                self.assertIsNone(self.judge(agent, command), command)
        for agent, command in (("main", "install -m 644 /tmp/x gauntlet/CLAUDE.md"), ("main", "install -t gauntlet /tmp/x"),
                               ("main", "install -D /tmp/x gauntlet/a/b"), ("tester", "install /tmp/x src/main/java/x/A.java")):
            with self.subTest(agent=agent, refused=command):
                self.assertIn(self.OWNER, self.judge(agent, command) or "")

    def test_96_a_refusal_on_an_operand_of_the_directory_mode_carries_no_path_hint(self):
        kept = "This command could modify {}, which the {} agent must not change. " + self.OWNER
        for mode in self.MODES:
            for agent, rest, said in (
                ("main", "gauntlet/newdir $(echo x)", kept.format("gauntlet", "main")),
                ("main", "gauntlet/newdir `echo x`", kept.format("gauntlet", "main")),
                ("main", "docs/a gauntlet/newdir <(echo x)", kept.format("gauntlet", "main")),
                ("main", "gauntlet/newdir$(echo x)", kept.format("gauntlet", "main")),
                ("tester", "src/main/java/newdir $(echo x)", kept.format("src/main", "tester")),
                ("tester", "docs/newdir $(echo x)",
                 "The tester may only change files under src/test/, src/acceptanceTest/java/, "
                 "docs/registry/tasks/*-tester.md, docs/registry/release-*.md "
                 "(this command touches docs/newdir)."),
            ):
                command = f"install {mode} {rest}"
                with self.subTest(agent=agent, refused=command):
                    self.assertEqual(self.judge(agent, command), said)
        # the hint stays where the path does come from a variable or a substitution ...
        for agent, command in (("main", "install -d $(echo gauntlet)/x"), ("main", "D=gauntlet; install -d $D/x"),
                               ("tester", "install -d $D/x"), ("tester", "install -d src/test/java/newdir $(echo x)"),
                               ("tester", "install --directory `echo x`/new")):
            with self.subTest(agent=agent, hint=command):
                self.assertIn(self.VAR_HINT, self.judge(agent, command) or "")
        # ... and where the command copies: there the last word before the substitution is not what it writes
        # (8.3.2); -d of cp is no directory mode
        for agent, command in (("main", "install -m 644 /tmp/x gauntlet/CLAUDE.md $(echo x)"),
                               ("main", "install /tmp/x gauntlet/CLAUDE.md`echo x`"),
                               ("main", "cp -d /tmp/x gauntlet/CLAUDE.md $(echo x)"),
                               ("tester", "install /tmp/x src/test/java/T.java $(date)")):
            with self.subTest(agent=agent, hint=command):
                self.assertIn(self.VAR_HINT, self.judge(agent, command) or "")
        # what the guard does not refuse in this mode it did not refuse before: a name outside the protected paths
        for command in ("install -d local-alpha $(echo x)", "install --directory local-alpha docs/$(date +%s)"):
            with self.subTest(agent="main", allowed=command):
                self.assertIsNone(self.judge("main", command), command)

    def test_118_a_substitution_in_the_value_of_an_option_leaves_the_directory_written_out(self):
        # contract 11.8: `-m $(printf 755)` computes the mode, and the directory is written out - the refusal of it
        # is the one of `-m 755`, and it told the agent to spell out a path that is spelled out
        kept = "This command could modify {}, which the {} agent must not change. " + self.OWNER
        refused = (
            ("main", "gauntlet/newdir", kept.format("gauntlet", "main")),
            ("main", "docs/a gauntlet/newdir", kept.format("gauntlet", "main")),
            ("main", ".claude/newdir /tmp/out", kept.format(".claude", "main")),
            ("tester", "src/main/java/newdir", kept.format("src/main", "tester")),
            ("tester", "docs/newdir",
             "The tester may only change files under src/test/, src/acceptanceTest/java/, "
             "docs/registry/tasks/*-tester.md, docs/registry/release-*.md "
             "(this command touches docs/newdir)."),
            ("tester", "gauntlet/newdir", kept.format("gauntlet", "tester")),
        )
        options = ("-m $(printf 755)", "--mode=$(printf 755)", "--mode $(printf 755)", "-m$(printf 755)", "-m `printf 755`",
                   "-m 7$(printf 55)", "-m $(printf 7)55", "--mode=7$(printf 5)5", "-o $(id -un) -g $(id -gn)",
                   "-m $(printf 755) -o $(id -un)", "-m <(printf 755)")
        for flag in ("-d", "--directory"):
            for agent, rest, said in refused:
                with self.subTest(agent=agent, refused=f"install {flag} -m 755 {rest}"):
                    self.assertEqual(self.judge(agent, f"install {flag} -m 755 {rest}"), said)
                for option in options:
                    for command in (f"install {flag} {option} {rest}", f"install {option} {flag} {rest}"):
                        with self.subTest(agent=agent, refused=command):
                            self.assertEqual(self.judge(agent, command), said)
        for command in ("install -dm$(printf 755) gauntlet/newdir", "sudo install -d -m $(printf 755) gauntlet/newdir",
                        "cd gauntlet && install -d -m $(printf 755) newdir", "install -d -m $(printf 755) -- gauntlet/newdir"):
            with self.subTest(agent="main", refused=command):
                self.assertEqual(self.judge("main", command), kept.format("gauntlet", "main"))
        # a read-only role is refused the substitution as before - without this hint
        for agent in ("reviewer", "precheck-card"):
            for command in ("install -d -m $(printf 755) gauntlet/newdir", "install -d --mode=$(printf 755) docs/newdir"):
                with self.subTest(agent=agent, refused=command):
                    reason = self.judge(agent, command)
                    self.assertIsNotNone(reason, command)
                    self.assertNotIn(self.VAR_HINT, reason)
        # the hint stays where a substitution may be the directory: an operand, the directory of -t, a flag that goes
        # on into it, what follows `--` - and where the command copies
        for agent, command in (("main", "install -d -m $(printf 755) $(echo gauntlet)/x"),
                               ("main", "install -d -m $(printf 755) gauntlet/newdir $(echo x)"),
                               ("main", "install -d -t $(echo gauntlet) newdir"), ("main", "install -d$(printf m755) gauntlet/newdir"),
                               ("main", "install -d -- -m $(printf 755) gauntlet/newdir"),
                               ("main", "install -m $(printf 644) /tmp/x gauntlet/CLAUDE.md"),
                               ("main", "mkdir -m $(printf 755) gauntlet/newdir"),
                               ("tester", "install -d -m $(printf 755) $D/x")):
            with self.subTest(agent=agent, hint=command):
                self.assertIn(self.VAR_HINT, self.judge(agent, command) or "")
        # and nothing the guard allowed is refused, nothing it refused allowed: the decision is the one of before
        for agent, command, allowed in (("main", "install -d -m $(printf 755) docs/newdir", True),
                                        ("main", "install -d -m $(printf 755) /tmp/out", True),
                                        ("tester", "install -d -m $(printf 755) src/test/java/newdir", False),
                                        ("tester", "install -d -m $(printf 755) /tmp/out", False)):
            with self.subTest(agent=agent, command=command):
                self.assertEqual(self.judge(agent, command) is None, allowed, command)


class BackgroundLoggedRun(unittest.TestCase):
    """Revision 4.22.0, contract 9.5: stop_gate.py --run-logged in the shell background, a table of forms with the
    decision expected for each. `RUN` is the run as it is written in the foreground."""

    RUN = "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast"
    REFUSED = "Running stop_gate.py --run-logged in the shell background ({}) is refused: "
    # (the command, what the refusal names as the way into the background - or None for no refusal)
    TABLE = (
        # the foreground
        ("RUN", None), ("RUN && echo ok", None), ("RUN || echo red", None), ("RUN; echo done", None),
        ("( RUN )", None), ("{ RUN; }", None), ("(cd . && RUN)", None), ("RUN &&\n echo ok", None),
        ("if true; then RUN; fi", None), ("if RUN; then echo green; else echo red; fi", None),
        ("for i in 1; do RUN; done", None), ("while ! RUN; do sleep 5; done", None),
        ('case "$1" in fast) RUN ;; *) echo no ;; esac', None), ('case "$1" in fast) RUN ;& *) echo ;; esac', None),
        ("bash -c 'RUN'", None), ('sh -c "RUN"', None), ('eval "RUN"', None), ("eval RUN", None),
        ("RUN > /tmp/run.log 2>&1", None), ("RUN &> /tmp/run.log", None), ("RUN >& /tmp/run.log", None),
        ("{ RUN; } &>/tmp/run.log", None), ("RUN > /tmp/run.log 2>&1; tail -5 /tmp/run.log", None),
        ("X=gauntlet/hooks/stop_gate.py; python3 $X --run-logged gauntletFast", None),
        ("for t in gauntletFast gauntlet; do python3 gauntlet/hooks/stop_gate.py --run-logged $t; done", None),
        # a pipe with stderr is no background
        ("RUN |& tail -3", None), ("RUN 2>&1 | tail -3", None), ("RUN |& tee /tmp/run.log | tail -3", None),
        ("{ RUN; } 2>&1 | tail -3", None), ("RUN |&\n tail -3", None),
        # another job in the background, the run in the foreground - with a disown of that other job as well
        ("sleep 5 & RUN", None), ("./server.sh & disown; RUN", None), ("RUN; ./server.sh & disown", None),
        ("sleep 1 & disown; RUN", None), ("RUN ; disown", None), ("sleep 1 & RUN; wait", None),
        ("( sleep 1 & ) ; RUN", None), ("{ sleep 1 & } ; RUN", None), ("true & false & RUN", None),
        ("sleep 3 &\nRUN", None), ("( sleep 5 & RUN )", None), ("sleep 1 & { RUN; }", None), ("sleep 1 & ( RUN )", None),
        ("true && sleep 1 & RUN", None), ("sleep 1 & PID=$!; RUN; kill $PID", None), ("RUN; echo \"exit=$?\" &", None),
        ("if true; then sleep 1 & fi; RUN", None), ("for i in 1 2; do sleep 1 & done; RUN", None),
        ("while read l; do echo $l & done < /tmp/x; wait; RUN", None), ("sleep 1 & if true; then RUN; fi", None),
        ("case x in a) sleep 1 & ;; b) echo ;; esac; RUN", None), ('case "$1" in fast) sleep 1 & ;; *) RUN ;; esac', None),
        ("f() { sleep 1 & }; f; RUN", None), ("function f { sleep 1 & }; RUN", None), ("[[ -f x ]] & RUN", None),
        ("(( 1 )) & RUN", None), ("arr=(a b c); sleep 1 & RUN", None), ("(cd web && npm start &) ; RUN", None),
        ("nohup ./server.sh > /tmp/s.log 2>&1 & RUN", None), ("RUN; nohup ./gradlew bootRun > /tmp/app.log 2>&1 &", None),
        ("./gradlew bootRun > /tmp/app.log 2>&1 & echo $! > /tmp/app.pid; RUN", None),
        ("find . -name x -exec echo {} \\; & RUN", None), ("RUN; find . \\( -name a -o -name b \\) -print &", None),
        ("diff <(sleep 1 &) /tmp/x; RUN", None), ('echo "$(sleep 1 &)"; RUN', None), ('eval "sleep 1 &"; RUN', None),
        ("bash <<'EOF'\nsleep 1 &\nRUN\nEOF", None), ("coproc cat; RUN", None), ("coproc cat && RUN", None),
        ("coproc CAT { cat; }; RUN", None), ("coproc SRV { ./server.sh; } ; RUN ; kill $SRV_PID", None),
        # the run inside a compound command that has ended, then another job in the background
        ("{ RUN; }; sleep 1 &", None), ("( RUN ); sleep 1 &", None), ("if true; then RUN; fi; sleep 1 &", None),
        ("while false; do RUN; done; sleep 1 &", None), ("until true; do RUN; done; sleep 1 &", None),
        ("for i in 1; do RUN; done; sleep 1 &", None), ("select x in a; do RUN; break; done; sleep 1 &", None),
        ("case x in x) RUN ;; esac; sleep 1 &", None), ("f() { echo; }; RUN; sleep 1 &", None),
        ("function f { echo; }; RUN; sleep 1 &", None), ("if true; then { RUN; }; fi; sleep 1 &", None),
        ("if false; then :; else { RUN; }; fi; sleep 1 &", None), ("for i in 1; do { RUN; }; done; sleep 1 &", None),
        ("if false; then :; elif { true; }; then RUN; fi; sleep 1 &", None), ("! { RUN; }; sleep 1 &", None),
        ("time { RUN; }; sleep 1 &", None), ("time -p { RUN; }; sleep 1 &", None),
        ("[[ a == b || c == d ]]; RUN; sleep 1 &", None), ("[[ a == b\n|| c == d ]]; RUN; sleep 1 &", None),
        ("arr=(if then { ); RUN; sleep 1 &", None), ("arr=(if then { ); sleep 1 & RUN", None),
        ("RUN\nsleep 1 &", None), ("RUN && echo ok\nsleep 1 &", None), ("RUN && ( sleep 1 & )", None),
        ("RUN && { sleep 1 & }", None),
        # the script and the option as arguments of a program that searches; the option before the script
        ("rg -- --run-logged gauntlet/hooks/stop_gate.py &", None),
        ("grep -n -- --run-logged gauntlet/hooks/stop_gate.py | head -5 &", None),
        ("rg -e stop_gate.py -e --run-logged gauntlet/ &", None),
        ("grep -rn -e stop_gate.py -e --run-logged gauntlet docs &", None),
        ("cat gauntlet/hooks/stop_gate.py | grep -c -- --run-logged &", None),
        ("git grep -n -e stop_gate.py -e --run-logged &", None), ("git -C . grep -n -e stop_gate.py -e --run-logged &", None),
        ("git log -G --run-logged -- gauntlet/hooks/stop_gate.py &", None),
        ("nohup rg -e stop_gate.py -e --run-logged gauntlet", None),
        ("setsid grep -rn -- --run-logged gauntlet/hooks/stop_gate.py", None),
        ("coproc rg -e stop_gate.py -e --run-logged gauntlet", None),
        # contract 11.7: the script and the option as arguments of a program that prints (echo, printf, print) are
        # what it says, as they are what a program that searches looks for - no run, behind nohup or in a group as well
        ("echo stop_gate.py --run-logged x &", None), ('if true; then printf "%s" stop_gate.py --run-logged; fi &', None),
        ('rg -e stop_gate.py -e --run-logged -- --log "$TMPDIR"', None), ("echo RUN &", None),
        ("printf '%s\\n' stop_gate.py --run-logged gauntletFast &", None), ("print stop_gate.py --run-logged x &", None),
        ("nohup echo stop_gate.py --run-logged x", None), ("setsid printf '%s' stop_gate.py --run-logged", None),
        ("{ echo stop_gate.py --run-logged x; } &", None),
        ("( echo stop_gate.py --run-logged x ) &", None), ("for t in a b; do echo stop_gate.py --run-logged $t; done &", None),
        ("bash -c 'echo stop_gate.py --run-logged x' &", None), ("echo stop_gate.py --run-logged x > /tmp/how.txt &", None),
        ("command echo stop_gate.py --run-logged x &", None), ("env LC_ALL=C printf '%s' stop_gate.py --run-logged &", None),
        ("echo stop_gate.py --run-logged $(date) &", None), ("echo stop_gate.py --run-logged x; sleep 1 &", None),
        # ... unless what it prints is handed on. A shell that reads it down a pipe runs it - and the guard does not
        # tell the readers of a pipe apart: a pipe after a printing program is judged as before
        ('echo "RUN" | sh &', "&"), ("echo RUN | sh &", "&"), ("echo RUN | bash -s &", "&"), ("{ echo RUN; } | sh &", "&"),
        ("if true; then echo RUN; fi | sh &", "&"), ("echo RUN | cat &", "&"), ("printf '%s ' RUN | sh &", "&"),
        ("echo RUN |& sh &", "&"), ("echo RUN > >(sh) &", "&"),
        # what the command of a coproc prints goes down a pipe the shell holds, and whoever reads it may run it
        ("coproc echo stop_gate.py --run-logged x", "coproc"), ("coproc echo RUN; sh <&${COPROC[0]}", "coproc"),
        ("coproc P { printf '%s\\n' RUN; }", "coproc"),
        # the value of a substitution makes the words of the command it stands in
        ("python3 $(echo gauntlet/hooks/stop_gate.py --run-logged gauntletFast) &", "&"), ("bash <(echo RUN) &", "&"),
        ("python3 `echo gauntlet/hooks/stop_gate.py --run-logged gauntletFast` &", "&"),
        # and a line that may give the name of the printing program another meaning is read as before
        ('echo() { "$@"; }; echo RUN &', "&"), ("alias echo=command; echo RUN &", "&"), ('function printf { "$@"; }; printf RUN &', "&"),
        ('eval "echo RUN" &', "&"),
        # a text that names the run
        ("echo 'RUN' > /tmp/how-to-run.txt &", None), ('echo "RUN &"', None), ("RUN # not in the background &", None),
        ("sed -n '/--run-logged/p' gauntlet/hooks/stop_gate.py &", None),
        ('git commit -m "docs: stop_gate.py --run-logged in the background" &', None),
        ("cat <<EOF > /tmp/how.txt &\nRUN\nEOF", None), ("cat > /tmp/run.sh <<'EOF' &\n#!/bin/sh\nRUN &\nEOF", None),
        ('nohup echo "$(RUN)"', None), ("echo coproc RUN", None), ("cat nohup.out; RUN", None),
        ('echo "usage: diff <(RUN &) file"', None),
        # other modes of the script, other scripts
        ("python3 gauntlet/hooks/stop_gate.py --verify-green gauntletFast &", None),
        ("python3 gauntlet/tools/report_check.py --run /tmp/report.md &", None),
        ('python3 "$TOOLS/report_check.py" --run /tmp/report.md &', None), ("python3 $TOOL --run /tmp/report.md &", None),
        ('python3 "$TOOLS/other_gate.py" --run-logged gauntletFast &', None), ("echo '$(RUN)' &", None),
        ("./gradlew gauntletFast > /tmp/g.log 2>&1 &", None),
        # the run itself in the background
        ("RUN &", "&"), ("RUN &\necho next", "&"), ("sleep 1; RUN &", "&"), ("true & RUN &", "&"),
        ("RUN & wait", "&"), ("time RUN &", "&"), ("env A=1 RUN &", "&"), ("sleep 1 & disown; RUN &", "&"),
        ("RUN & echo started", "&"), ("sleep 3 &\nRUN &", "&"), ("RUN \\\n  &", "&"), ("RUN & # in the background", "&"),
        ("RUN &!", "&"), ("RUN &|", "&"), ("! RUN &", "&"), ("RUN; echo \"exit=$?\" & RUN &", "&"),
        ("gauntlet/hooks/stop_gate.py --run-logged gauntletFast &", "&"),
        ("python3 -u gauntlet/hooks/stop_gate.py --run-lo gauntletFast --log /tmp/run.log &", "&"),
        ("python3 gauntlet/hooks/stop_gate.py --run-logged=gauntletFast &", "&"),
        ("python3 gauntlet/hooks/stop_gate.py --module app --run-logged gauntletFast --log /tmp/x.log &", "&"),
        ("cd gauntlet/hooks && python3 stop_gate.py --ru gauntletFast &", "&"),
        ("python3 gauntlet/hooks/'stop_gate.py' '--run-logged' gauntletFast &", "&"),
        ('python3 gauntlet/hooks/stop_gate.p"y" --r"un-logged" gauntletFast &', "&"),
        ("timeout 600 RUN &", "&"), ("caffeinate -i RUN &", "&"), ("uv run RUN &", "&"),
        ("echo gauntletFast | xargs python3 gauntlet/hooks/stop_gate.py --run-logged &", "&"),
        ("find . -maxdepth 0 -exec python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast \\; &", "&"),
        ("git bisect run python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast &", "&"),
        ("python3 gauntlet/hooks/stop_gate.py --log /tmp/a\\;b.log --run-logged gauntletFast &", "&"),
        # the list that holds it: && and ||, a pipeline, a list that goes on on the next line
        ("RUN && echo ok &", "&"), ("RUN || true &", "&"), ("true && RUN &", "&"), ("cd . && RUN || echo red &", "&"),
        ("RUN 2>&1 | tail -3 &", "&"), ("RUN |& tail -3 &", "&"), ("RUN &&\n echo ok &", "&"), ("RUN |\n tail -3 &", "&"),
        ("RUN |&\n tail -3 &", "&"), ("RUN ||\n echo red &", "&"), ("[[ -f x ]] && RUN &", "&"),
        ("[[ -f x &&\n -f y ]] && RUN &", "&"), ("RUN && [[ a == b &&\n c == d ]] &", "&"),
        ("RUN && [[ a == b\n&& c == d ]] &", "&"), ("(( 1 )) && RUN &", "&"), ("arr=(a b c); RUN &", "&"),
        ("arr=(if then { ); RUN &", "&"),
        # the group and the subshell
        ("{ RUN; } &", "&"), ("{ cd . && RUN; echo done; } &", "&"), ("{ echo a; { RUN; }; } &", "&"),
        ("{ RUN; } > /tmp/run.log 2>&1 &", "&"), ("{ RUN; } 2>&1 | tee /tmp/run.log &", "&"), ("{ RUN; } &>/tmp/run.log &", "&"),
        ("( RUN ) &", "&"), ("(RUN) &", "&"), ("( cd .; RUN ) > /tmp/run.log 2>&1 &", "&"), ("(RUN &)", "&"),
        ("{ RUN & }", "&"), ("{ ( RUN ); } &", "&"), ("( { RUN; } ) &", "&"), ("( sleep 5 & RUN ) &", "&"),
        ("time -p { RUN; } &", "&"), ("! { RUN; } &", "&"),
        # the compound command, the function
        ("if true; then RUN; fi &", "&"), ("if true; then RUN & fi", "&"), ("if false; then :; else RUN; fi &", "&"),
        ("if RUN; then echo ok; fi &", "&"), ("if true\nthen\n  RUN\nfi &", "&"), ("if true; then { RUN; }; fi &", "&"),
        ("if false; then :; elif true; then RUN; fi &", "&"), ("if false; then :; else if true; then RUN; fi; fi &", "&"),
        ("{ if true; then RUN; fi } &", "&"), ("{ if true; then if true; then RUN; fi fi } &", "&"),
        ("if [[ a == b || fi == c ]]; then RUN; fi &", "&"),
        ("for i in 1; do RUN; done &", "&"), ("while true; do RUN; break; done &", "&"),
        ("until RUN; do sleep 1; done &", "&"), ("while true; do if true; then RUN; break; fi; done &", "&"),
        ("for t in gauntletFast gauntlet; do python3 gauntlet/hooks/stop_gate.py --run-logged $t & done", "&"),
        ("case x in x) RUN ;; esac &", "&"), ('case "$1" in fast) RUN & ;; *) echo no ;; esac', "&"),
        ('case "$1" in fast) echo ;& *) RUN ;; esac &', "&"),
        ("f() { RUN & }; f", "&"), ("function f { RUN & }", "&"), ("f() ( RUN & )", "&"),
        # another shell, eval, a program on stdin, a substitution
        ("bash -c 'RUN' &", "&"), ('sh -c "RUN" &', "&"), ("bash -lc 'cd . && RUN' &", "&"), ("bash -c 'RUN &'", "&"),
        ('bash -c "cd . && { RUN; }" &', "&"), ("bash -c 'bash -c \"RUN\"' &", "&"), ("sh -c 'eval \"RUN\"' &", "&"),
        ('eval "RUN" &', "&"), ("eval RUN &", "&"), ('eval "RUN &"', "&"), ("eval 'eval \"RUN\"' &", "&"),
        ('eval "{ RUN; }" &', "&"), ("su -c 'RUN' builder &", "&"),
        ("echo 'RUN' | bash &", "&"), ("printf '%s\\n' 'RUN' | sh &", "&"), ("cat <<EOF | bash &\nRUN\nEOF", "&"),
        ("bash <<EOF &\nRUN\nEOF", "&"), ("bash <<'EOF' &\nset -e\nRUN\nEOF", "&"), ("bash <<'EOF'\nRUN &\nEOF", "&"),
        ("X=$(RUN &)", "&"), ('X="$(RUN &)"', "&"), ("echo $(RUN) &", "&"), ('echo "$(RUN)" &', "&"), ("echo `RUN` &", "&"),
        ("diff <(RUN) /tmp/x &", "&"), ("diff <(RUN &) /tmp/x", "&"),
        # the script named by a variable or a substitution
        ("X=gauntlet/hooks/stop_gate.py; python3 $X --run-logged gauntletFast &", "&"),
        ('python3 "$X" --run-logged gauntletFast &', "&"), ("$GATE --run-logged gauntletFast &", "&"),
        ("python3 ${HOOKS}/${NAME} --run-logged gauntletFast &", "&"), ("python3 $TOOL --run-l gauntletFast &", "&"),
        ("python3 $(echo gauntlet/hooks/stop_gate.py) --run-logged gauntletFast &", "&"),
        ('python3 "$(echo gauntlet/hooks/stop_gate.py)" --run-logged gauntletFast &', "&"),
        ("python3 `echo gauntlet/hooks/stop_gate.py` --run-logged gauntletFast &", "&"),
        ('python3 "$HOOKS/stop_gate.py" --run-logged gauntletFast &', "&"),
        ("python3 gauntlet/hooks/$(echo stop_gate.py) --run-logged gauntletFast &", "&"),
        ("python3 <(cat gauntlet/hooks/stop_gate.py) --run-logged gauntletFast &", "&"),
        # the compound commands of the line do not pair up: every & after the run counts - and ;& is no &
        ("RUN; }; sleep 1 &", "&"), ("{ RUN; sleep 1 &", "&"), ("for t in a b; { RUN }; sleep 1 &", "&"),
        ("RUN ) ; sleep 1 &", "&"), ("sleep 1 & RUN; }; sleep 2 &", "&"), ("{ sleep 1 & RUN", None),
        ('case "$1" in fast) RUN ;& *) echo ;; esac; }', None),
        # disown is named when it follows a background job that holds the run
        ("RUN & disown", "disown"), ("RUN & disown %1", "disown"), ("RUN && echo ok & disown", "disown"),
        ("{ RUN; } &\ndisown -h", "disown"), ("bash -c 'RUN' & disown", "disown"),
        # nohup and setsid
        ("nohup RUN", "nohup"), ("setsid RUN", "setsid"), ("setsid -f RUN", "setsid"), ("/usr/bin/nohup RUN", "nohup"),
        ("nohup RUN > /tmp/run.log 2>&1 &", "nohup"), ("nohup env A=1 RUN", "nohup"), ("env A=1 nohup RUN", "nohup"),
        ("nohup timeout 600 RUN", "nohup"), ("nohup bash -c 'RUN'", "nohup"), ("nohup sh -c 'RUN' &", "nohup"),
        ("setsid sh -c 'sleep 1; RUN'", "setsid"), ("nohup su -c 'RUN' builder", "nohup"), ('nohup eval "RUN"', "nohup"),
        ("nohup bash <<EOF\nRUN\nEOF", "nohup"), ("nohup find . -maxdepth 0 -exec sh -c 'RUN' \\;", "nohup"),
        # coproc
        ("coproc RUN", "coproc"), ("coproc RUN; wait", "coproc"), ("true; coproc RUN; echo next", "coproc"),
        ("coproc time RUN", "coproc"), ("coproc env A=1 RUN", "coproc"), ("true && coproc RUN", "coproc"),
        ("coproc GATE { RUN; }", "coproc"), ("coproc { cd . ; RUN; }", "coproc"), ("coproc CAT { cat; RUN; }", "coproc"),
        ("coproc ( RUN )", "coproc"), ("coproc GATE ( RUN )", "coproc"), ("coproc if true; then RUN; fi", "coproc"),
        ("coproc while true; do RUN; done", "coproc"), ("if true; then coproc RUN; fi", "coproc"),
        ("{ coproc RUN; }", "coproc"), ("( coproc RUN )", "coproc"),
        ("coproc bash -c 'RUN'", "coproc"), ("coproc sh -c 'RUN'", "coproc"), ('coproc eval "RUN"', "coproc"),
        ("coproc G { bash -c 'RUN'; }", "coproc"),
    )

    @classmethod
    def setUpClass(cls):
        cls.guard = load_guard()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="gauntlet-background-")
        self.addCleanup(self.tmp.cleanup)
        self.project = os.path.realpath(self.tmp.name)
        kit.write(os.path.join(self.project, "gauntlet", "CLAUDE.md"), "# kit\n")
        self.ctx = self.guard.Context(self.project)

    def judge(self, agent, form, **how):
        return self.guard.bash_violation(agent, form.replace("RUN", self.RUN), self.ctx, self.project, **how)

    def test_95_the_table_of_forms(self):
        self.assertEqual(len(self.TABLE), len({form for form, _ in self.TABLE}), "a form stands in the table twice")
        for form, how in self.TABLE:
            with self.subTest(form=form, how=how):
                reason = self.judge("main", form)
                if how is None:
                    self.assertIsNone(reason, form)
                else:
                    self.assertIsNotNone(reason, form)
                    self.assertIn(self.REFUSED.format(how), reason)
                    self.assertIn("pass run_in_background on the Bash tool call", reason)

    def test_95_in_code_nested_deeper_than_the_reader_follows_the_text_decides(self):
        for levels in (3, 8, 9, 12, 20):
            nested, plain, shells, named = "RUN", "sleep 5", self.RUN, "echo --run-logged gauntletFast"
            for _ in range(levels):
                nested, plain, named = f"echo $({nested})", f"echo $({plain})", f"echo $({named})"
            for _ in range(min(levels, 9)):                 # the quoting doubles the line at every level
                shells = "bash -c " + shlex.quote(shells)
            with self.subTest(levels=levels):
                self.assertIsNone(self.judge("main", nested))
                self.assertIsNone(self.judge("main", shells))
                self.assertIn(self.REFUSED.format("&"), self.judge("main", nested + " &") or "")
                self.assertIn(self.REFUSED.format("&"), self.judge("main", shells + " &") or "")
                self.assertIsNone(self.judge("main", plain + " &"))
                # the option as a word of echo is no run - as far as the reader follows: eight levels
                self.assertEqual(self.judge("main", named + " &") is None, levels <= 8)

    def test_95_every_role_is_refused_the_background_and_none_the_foreground(self):
        for agent in ("tester", "reviewer", "precheck-card"):
            for form, how in self.TABLE:
                if how is not None:
                    with self.subTest(agent=agent, refused=form):
                        self.assertIn("run_in_background", self.judge(agent, form) or "")
            for form in ("RUN", "RUN && echo ok", "RUN |& tail -3", "sleep 5 & RUN", "RUN ; disown", "bash -c 'RUN'",
                         "{ sleep 1 & } ; RUN", "rg -- --run-logged gauntlet/hooks/stop_gate.py &",
                         # contract 11.7: allowed to every role
                         "echo stop_gate.py --run-logged x &", 'if true; then printf "%s" stop_gate.py --run-logged; fi &',
                         'rg -e stop_gate.py -e --run-logged -- --log "$TMPDIR"', "nohup echo stop_gate.py --run-logged x"):
                with self.subTest(agent=agent, allowed=form):
                    self.assertIsNone(self.judge(agent, form))

    def test_95_the_antigravity_adapter_keeps_its_own_rule(self):
        # decision 2.13: in agy the wait before an asynchronous command is the adapter's rule, not this refusal
        for form, how in self.TABLE:
            if how is not None:
                with self.subTest(agy=form):
                    self.assertNotIn("in the shell background", self.judge("main", form, agy=True) or "")


class GuardedProject(unittest.TestCase):
    """The project the tests of contract 10 judge commands in: the kit's files, a specification, sources of both
    kinds and a file outside the project - `SRC` in a command."""

    OWNER = "Human-owned files and the specification change only through the human."
    FEATURE = "src/acceptanceTest/resources/features/order.feature"

    @classmethod
    def setUpClass(cls):
        cls.guard = load_guard()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="gauntlet-guarded-")
        self.addCleanup(self.tmp.cleanup)
        self.project = os.path.join(os.path.realpath(self.tmp.name), "service")
        for rel, text in (("gauntlet/CLAUDE.md", "# kit\n"), ("gauntlet/config/gauntlet.properties", "module=\n"),
                          ("gauntlet/hooks/stop_gate.py", "\n"), (".claude/settings.json", "{}\n"),
                          ("src/main/java/x/Order.java", "package x; class Order {}\n"),
                          ("src/test/java/T.java", "class T {}\n"), ("build.gradle", "plugins { id 'java' }\n"),
                          ("README.md", "# service\n"), ("docs/x.md", "x\n"), (self.FEATURE, "Feature: order\n")):
            kit.write(os.path.join(self.project, rel), text)
        subprocess.run(["git", "init", "-q", self.project], check=True, capture_output=True)
        # SRC of a command: a file outside the project, in a directory with a space in its name
        self.src = kit.write(os.path.join(os.path.realpath(self.tmp.name), "outside dir", "a-src"), "source\n")
        self.ctx = self.guard.Context(self.project)

    def judge(self, agent, command):
        return self.guard.bash_violation(agent, command.replace("SRC", as_word(self.src)), self.ctx, self.project)


class MadeCommandWord(GuardedProject):
    """Revision 4.22.0, contract 10.1: a command word the guard does not read literally - bash makes it from a
    substitution, a variable or a brace expansion, or matches it as a pattern - is refused to every role, whatever
    else the command names. `DST` in a form is what the command would write."""

    HINT = ("the name of this command comes from a variable, a substitution, a brace expansion or a pattern, so the "
            "guard cannot tell what it runs: spell the command out.")
    REFUSED = "This command is refused for every role: the guard cannot read {} as the name of a command. " + HINT
    # what each role may write, and what none of them may
    TARGETS = {"main": ("/tmp/out", "docs/y.md", "gauntlet/CLAUDE.md"),
               "tester": ("/tmp/out", "src/test/java/T.java", "src/main/java/x/Order.java"),
               "reviewer": ("/tmp/out", "docs/x.md"), "precheck-card": ("/tmp/out", "docs/x.md")}
    MADE = (
        # a substitution and a variable
        "$(echo cp) SRC DST", "`echo cp` SRC DST", "c$(printf p) SRC DST", "$TOOL SRC DST", "X=cp; $X SRC DST",
        '"$X" SRC DST', "${X:-cp} SRC DST", '"${cmd[@]}" SRC DST', 'f() { "$@"; }; f cp SRC DST',
        # a brace expansion
        "{cp,SRC,DST}", "{cp,} SRC DST", "{/bin/cp,SRC} DST", "c{p..p} SRC DST", "/bin/{cp,} DST", "/{bin,usr/bin}/cp SRC DST",
        # a pattern
        "/bin/c? SRC DST", "/bin/c[p] SRC DST", "/bin/c* SRC DST", "/b?n/cp SRC DST", "/*/cp SRC DST", "c[p] SRC DST",
        "./c? SRC DST",
        # zsh's =name, which stands for the path of the program of that name
        "=cp SRC DST", "sudo =cp SRC DST", "true && =cp SRC DST", "f() { =cp SRC DST; }; f", "zsh -c '=cp SRC DST'",
        # behind zsh's repeat, whose count is written out, a variable or a substitution
        "repeat 1 $(echo cp) SRC DST", "repeat 1 `echo cp` SRC DST", "repeat $N $(echo cp) SRC DST",
        "repeat $(echo 1) $(echo cp) SRC DST", "repeat $(echo 1) $TOOL SRC DST", "repeat $((1)) $(echo cp) SRC DST",
        "repeat 1 repeat 2 $(echo cp) SRC DST", "repeat 1$(echo 0) $(echo cp) SRC DST", "repeat `echo 1` {cp,SRC,DST}",
        # after what the guard passes on the way to a command word, and inside what holds a command line of its own
        "sudo {cp,SRC,DST}", "env A=1 /bin/c? SRC DST", "timeout 5 {cp,SRC,DST}", "command /bin/c[p] SRC DST",
        "exec {cp,SRC,DST}", "nohup /bin/c? SRC DST", "time {cp,SRC,DST}", "! /bin/c? SRC DST",
        "xargs /bin/c? SRC DST < /dev/null", "if {cp,SRC,DST}; then :; fi", "while /bin/c? SRC DST; do break; done",
        "true && { {cp,SRC,DST}; }", "for f in a; do /bin/c? SRC DST; done", "A=1 {cp,SRC,DST}", "2>/dev/null /bin/c? SRC DST",
        "true || {cp,SRC,DST}", "echo a | /bin/c? SRC DST", "true & {cp,SRC,DST}", "true\n/bin/c? SRC DST",
        "( {cp,SRC,DST} )", "echo $(/bin/c? SRC DST)", "echo `{cp,SRC,DST}`", "f() { /bin/c? SRC DST; }; f",
        "case x in x) {cp,SRC,DST} ;; esac", "[[ a == a ]] && /bin/c? SRC DST", 'echo "$( {cp,SRC,DST} )"',
        "cat <<EOF\n$(/bin/c? SRC DST)\nEOF", "diff <({cp,SRC,DST}) /dev/null",
        # the code of eval and of another shell, the command find and xargs run - and their placeholder as its name
        "eval {cp,SRC,DST}", "eval '/bin/c? SRC DST'", "bash -c '{cp,SRC,DST}'", "sh -c '/bin/c? SRC DST'",
        "echo '{cp,SRC,DST}' | bash", "bash <<EOF\n/bin/c? SRC DST\nEOF", "find SRC -exec /bin/c? {} DST \\;",
        "find /bin -name cp -exec {} SRC DST \\;", "find /bin -name cp -execdir ./{} SRC DST \\;",
        "echo cp | xargs -I{} {} SRC DST", "echo cp | xargs -I {} /bin/{} SRC DST",
    )
    # the rules of git that only the human passes, behind a name the guard does not read
    HUMAN_ONLY = (
        "$(echo git) push --force", "G=git; $G push --force origin main", "{git,push,--force}",
        "/usr/bin/gi? push --force origin main", "g[i]t push --force", "{git,} push --force origin main",
        "sudo $G push --force", "true && { {git,push,--force}; }", "bash -c '/usr/bin/gi? push --force'",
        "$G commit --no-verify -m x", "{git,commit,--no-verify,-m,x}", "/usr/bin/g?t reset --hard origin/main",
        "=git push --force", "noglob =git push --force origin main", "repeat 1 $(echo git) push --force",
        "repeat $(echo 2) $(echo git) push --force origin main", "repeat $(echo 1) $G commit --no-verify -m x",
    )

    def test_101_a_made_command_word_is_refused_to_every_role(self):
        for agent, targets in self.TARGETS.items():
            for form in self.MADE:
                for target in targets:
                    command = form.replace("DST", target)
                    with self.subTest(agent=agent, refused=command):
                        reason = self.judge(agent, command)
                        self.assertIsNotNone(reason, command)
                        self.assertTrue(reason.endswith(self.HINT), reason)

    def test_101_the_human_only_rules_of_git_are_not_passed_by_a_made_name(self):
        for agent in self.TARGETS:
            for command in self.HUMAN_ONLY:
                with self.subTest(agent=agent, refused=command):
                    reason = self.judge(agent, command)
                    self.assertIsNotNone(reason, command)
                    self.assertTrue(reason.endswith(self.HINT), reason)

    def test_101_the_refusal_names_the_word_and_the_role_does_not_matter(self):
        for command, word in (("$TOOL SRC /tmp/out", "$TOOL"), ("$(echo cp) SRC /tmp/out", "$( ... )"),
                              ("c$(printf p) SRC /tmp/out", "c$( ... )"), ("{cp,SRC,/tmp/out}", "{cp,SRC,/tmp/out}"),
                              ("c{p..p} SRC /tmp/out", "c{p..p}"), ("/bin/c? SRC /tmp/out", "/bin/c?"),
                              ("/bin/c[p] SRC /tmp/out", "/bin/c[p]"), ("/bin/c* SRC /tmp/out", "/bin/c*"),
                              ("find /bin -name cp -exec {} SRC /tmp/out \\;", "{}"), ("$PWD SRC /tmp/out", "$PWD"),
                              ("{git,push,--force}", "{git,push,--force}"), ("$G push --force", "$G"),
                              ("=cp SRC /tmp/out", "=cp"), ("=git push --force", "=git"),
                              ("repeat 1 $(echo cp) SRC /tmp/out", "$( ... )"), ("repeat $(echo 1) $TOOL SRC /tmp/out", "$TOOL"),
                              # the word as it is written, whatever quotes it stands in
                              ('"$(echo cp)" SRC /tmp/out', "$(echo cp)"), ("'/bin/c'? SRC /tmp/out", "/bin/c?"),
                              ('"$(git rev-parse --show-toplevel)/$TOOL" gauntletFast',
                               "$(git rev-parse --show-toplevel)/$TOOL"), ("X=$(date) \"$TOOL\" SRC /tmp/out", "$TOOL")):
            for agent in ("main", "tester"):
                with self.subTest(agent=agent, command=command):
                    self.assertEqual(self.judge(agent, command), self.REFUSED.format(word).replace("SRC", self.src))
        # a read-only role is told what it was told before where the word holds a variable or a substitution ...
        self.assertEqual(self.judge("reviewer", "$TOOL SRC /tmp/out"),
                         "The reviewer is read-only: outside the project it writes only where the guard reads the path as "
                         "written, and $TOOL holds a variable, a substitution or ~ whose value the same line may set. Write "
                         "the full path (/tmp/notes.txt, <clone>/src/...) or ./name after cd; else report findings instead. "
                         + self.HINT)
        # ... and the same as every role where it holds braces or a pattern
        for agent in ("reviewer", "precheck-card"):
            for command, word in (("{cp,SRC,/tmp/out}", "{cp,SRC,/tmp/out}"), ("/bin/c? SRC docs/x.md", "/bin/c?"),
                                  ("{git,push,--force}", "{git,push,--force}"), ("=cp SRC docs/x.md", "=cp")):
                with self.subTest(agent=agent, command=command):
                    self.assertEqual(self.judge(agent, command), self.REFUSED.format(word).replace("SRC", self.src))
        # a protected path the command names is still named to the role that could have written elsewhere
        for command in ("{cp,SRC,gauntlet/CLAUDE.md}", "/bin/c? SRC gauntlet/CLAUDE.md", "$TOOL SRC gauntlet/CLAUDE.md"):
            with self.subTest(agent="main", command=command):
                self.assertEqual(self.judge("main", command),
                                 "This command could modify gauntlet, which the main agent must not change. "
                                 + self.OWNER + " " + self.HINT)
        self.assertEqual(self.judge("tester", "{cp,SRC,src/main/java/x/Order.java}"),
                         "This command could modify src/main, which the tester agent must not change. "
                         + self.OWNER + " " + self.HINT)
        self.assertEqual((self.judge("main", "/bin/c? SRC ~/.env") or "").split("Do not touch it.")[-1], " " + self.HINT)

    def test_101_a_variable_the_guard_knows_is_no_name_of_a_command(self):
        # the guard reads $PWD and $CLAUDE_PROJECT_DIR as the directories they are - and the line may set them
        for command in ("$PWD SRC DST", '"$CLAUDE_PROJECT_DIR" SRC DST', "${PWD} SRC DST", "PWD=/bin/cp; $PWD SRC DST",
                        "CLAUDE_PROJECT_DIR=/bin/cp; $CLAUDE_PROJECT_DIR SRC DST", "PWDX=cp; $PWDX SRC DST",
                        "CLAUDE_PROJECT_DIRX=cp; $CLAUDE_PROJECT_DIRX SRC DST", "/bin/$PWD SRC DST",
                        "CLAUDE_PROJECT_DIR=/bin/c; ${CLAUDE_PROJECT_DIR}p SRC DST", "$PWD$X SRC DST"):
            for agent, targets in self.TARGETS.items():
                with self.subTest(agent=agent, refused=command):
                    reason = self.judge(agent, command.replace("DST", targets[-1]))
                    self.assertIsNotNone(reason, command)
                    self.assertTrue(reason.endswith(self.HINT), reason)
            with self.subTest(agent="main", refused=command):
                self.assertTrue((self.judge("main", command.replace("DST", "/tmp/out")) or "").endswith(self.HINT), command)

    def test_101_a_command_word_the_guard_reads_is_judged_as_before(self):
        # every line reads gauntlet/ beside the word: taken for a made command word, it would be refused
        read = "cat gauntlet/CLAUDE.md"
        lines = (
            # the commands [ and [[; a pattern, braces or a placeholder in an argument, in a case pattern, in quotes
            f"[ -f README.md ] && {read}", f"[[ -f README.md ]] && {read}", f"if [ -n \"$X\" ]; then {read}; fi",
            "ls *.md gauntlet/*.md", "cat gauntlet/CLAUDE.m?", "ls gauntlet/[A-Z]*.md", "ls gauntlet/{hooks,config}",
            f"echo {{a,b}} {{1..3}} && {read}", f"case $X in a*) {read} ;; [b-d]?) echo b ;; *) echo no ;; esac",
            f"case $X in\n  a*|b?) {read} ;;\n  {{x,y}}) echo no ;;\nesac", "find gauntlet -name '*.md' -exec grep -c x {} +",
            "find gauntlet -name '*.md' -exec sh -c 'wc -l \"$1\"' _ {} \\;", "ls gauntlet | xargs -I{} echo {}",
            "ls gauntlet | xargs -n1 -I{} basename {} .md", "git log --format='%h {x}' -1 -- gauntlet",
            "awk '{print $1}' gauntlet/CLAUDE.md", "grep -c '[a-z]*' gauntlet/CLAUDE.md", f"{{ {read}; }}",
            f"f() {{ {read}; }}; f", f"arr[ 1 + 1 ]=x; {read}", f"arr[0]=x; a[i*2]=y; {read}", f"echo '*' '?' '[x]' '{{}}'; {read}",
            # {name} before a redirection is the variable that takes the descriptor, no word of the command
            f"exec {{saved}}>&2; ls 2>/dev/null; exec 2>&\"$saved\"; {read}", f"{read} {{fd}}</dev/null",
            # a variable whose value the guard knows, where the name of the program is written out
            '"$CLAUDE_PROJECT_DIR"/gradlew gauntletFast', f"$PWD/gradlew test && {read}", f"${{PWD}}/gradlew test && {read}",
            f"\"${{CLAUDE_PROJECT_DIR}}/gradlew\" test && {read}", f"~/bin/tool && {read}", f"./gradlew gauntletFast && {read}",
            f"type $TOOL; which $TOOL; {read}",
            # = is an argument, an operator or the value of an assignment: no =name
            f"[ a = a ] && {read}", f"test a == a && {read}", f"A==x; {read}", f"[[ a == a ]] && {read}",
            "git log --format=%h -1 -- gauntlet", f"expr 1 = 1 && {read}",
            # the count of zsh's repeat is no command word, whatever gives it: the command stands behind it
            f"repeat 2 {read}", f"repeat $N {read}", f"repeat $(echo 2) {read}", f"repeat 2$(echo 0) {read}",
            f"repeat $((1 + 1)) {read}", f"repeat `echo 2` {read}", f"repeat $(echo 1) repeat 2 {read}",
        )
        for agent in ("main", "reviewer"):
            for command in lines:
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)
        # ... and what it writes is judged by the name it is written with
        for command in ("$PWD/cp SRC gauntlet/CLAUDE.md", '"$CLAUDE_PROJECT_DIR"/cp SRC gauntlet/CLAUDE.md',
                        'PWD=/bin; "$PWD"/cp SRC gauntlet/CLAUDE.md', "~/bin/cp SRC gauntlet/CLAUDE.md",
                        "repeat $(echo 1) cp SRC gauntlet/CLAUDE.md", "repeat 1$(echo 0) cp SRC gauntlet/CLAUDE.md"):
            with self.subTest(agent="main", refused=command):
                self.assertEqual(self.judge("main", command),
                                 "This command could modify gauntlet, which the main agent must not change. " + self.OWNER)
        for command in ("$PWD/cp SRC /tmp/out", "~/bin/cp SRC docs/y.md", "repeat $(echo 1) cp SRC docs/y.md"):
            with self.subTest(agent="main", allowed=command):
                self.assertIsNone(self.judge("main", command), command)

    def test_101_the_code_eval_runs_is_read_as_code(self):
        # eval runs its operands as one line: the command word is the first word of that line, and a pattern,
        # braces or a variable further on are the arguments they are in any command line
        read = "cat gauntlet/CLAUDE.md"
        for command in ("eval 'ls *.md gauntlet/*.md'", 'eval "echo {a,b} {1..3}"', "eval 'for f in *.md; do echo \"$f\"; done'",
                        "eval './gradlew test --tests \"$1\"'", "eval 'echo ${X:-1}'", f"eval '[ -f README.md ] && {read}'",
                        f"eval '{read} | head -5'", f"eval 'f() {{ {read}; }}; f'", f"eval {read}", "eval ls '*.md'",
                        "eval 'echo \"$HOME\"' && ls gauntlet", f"eval 'X=1 {read}'", f"eval 'case $X in a*) {read} ;; esac'"):
            for agent in ("main", "reviewer"):
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)
        # ... and a first word that bash makes is a made command word, in quotes or out of them
        for command in ('eval "$TOOL SRC DST"', "eval '$TOOL SRC DST'", "eval $TOOL SRC DST", "eval 'true; $TOOL SRC DST'",
                        'eval "$(cat SRC)"', "eval $(cat SRC)", "eval `cat SRC`", "eval c$(printf p) SRC DST",
                        "eval '{cp,SRC,DST}'", "eval '/bin/c? SRC DST'", "eval 'X=1 $TOOL SRC DST'", 'eval "$X"',
                        "eval 'sudo $TOOL SRC DST'", "builtin eval '$TOOL SRC DST'", "command eval \"$TOOL SRC DST\""):
            for agent, targets in self.TARGETS.items():
                for target in targets:
                    with self.subTest(agent=agent, refused=command):
                        reason = self.judge(agent, command.replace("DST", target))
                        self.assertIsNotNone(reason, command)
                        self.assertTrue(reason.endswith(self.HINT), reason)

    def test_101_a_lookup_of_a_command_runs_nothing(self):
        # `command -v name` and `command -V name` print where the name is found: the name is an operand, no command
        read = "cat gauntlet/CLAUDE.md"
        for agent in ("main", "tester", "reviewer", "precheck-card"):
            for command in (f"command -v $TOOL && {read}", f"command -V \"$TOOL\" || {read}", "command -v $TOOL",
                            f"command -pv {{java,gradle}}; {read}", f"for t in java gradle; do command -v $t; done; {read}",
                            f"command -v $(echo java) && {read}", f"if command -v \"$T\" >/dev/null; then {read}; fi"):
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)
            # ... and without the option the word after `command` is the command it runs
            for command in ("command $TOOL SRC /tmp/out", "command -p $TOOL SRC /tmp/out", "command -- $TOOL -v /tmp/out"):
                with self.subTest(agent=agent, refused=command):
                    self.assertTrue((self.judge(agent, command) or "").endswith(self.HINT), command)

    def test_1151_a_lookup_is_what_the_options_of_command_say(self):
        # 11.5.1 (Carbon 1, Astra 12): a lookup was told by the text `command -v` anywhere in the simple command.
        # That text in an argument or in the value of an assignment took the refusal of 10.1 off a command that
        # runs - and the rules of git that only the human passes with it -, while `command -p -v` was no lookup.
        # The options of the wrapper `command` itself say it now: -p, -v, -V in one word or apart, in any order,
        # up to `--`.
        read = "cat gauntlet/CLAUDE.md"
        for agent, targets in self.TARGETS.items():
            for form in ('T=cp; A=" command -v" command $T SRC DST', 'A="x command -V" command $TOOL SRC DST',
                         'T=cp; command $T SRC DST " command -v"', 'env A=" command -v" command $TOOL SRC DST',
                         "command -p $TOOL -v SRC DST", "command -- $TOOL -v DST", "command $TOOL -v DST"):
                for target in targets + ("gauntlet/hooks/stop_gate.py",):
                    command = form.replace("DST", target)
                    with self.subTest(agent=agent, refused=command):
                        self.assertTrue((self.judge(agent, command) or "").endswith(self.HINT), command)
            for command in ('G=git; A=" command -v" command $G push --force origin main',
                            'X=1 Y="; command -v" command $G push --force origin main',
                            'A=" command -V" command $G commit --no-verify -m x'):
                with self.subTest(agent=agent, refused=command):
                    self.assertTrue((self.judge(agent, command) or "").endswith(self.HINT), command)
            for command in (f'command -p -v "$BASH" && {read}', f"command -pv git && {read}", f"command -vp git && {read}",
                            f"command -p -V $TOOL || {read}", f"command -v -p $TOOL; {read}", f"command -v -- $TOOL; {read}",
                            f'command -pV "$T" >/dev/null && {read}', f"builtin command -p -v $TOOL; {read}"):
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)
        # the CLI of another vendor, which only the main agent starts, is read the same way
        for agent in ("tester", "reviewer", "precheck-card"):
            for command in ('A=" command -v" command grok review', 'grok " command -v"', "command -p grok --version",
                            "command grok -v"):
                with self.subTest(agent=agent, refused=command):
                    self.assertIn("CLI of another vendor", self.judge(agent, command) or "allowed")
            for command in ("command -v grok", "command -p -v grok", "command -pv codex", "command -V qwen", "command -vp agy"):
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)


class WrittenCommandName(GuardedProject):
    """Revision 4.22.0, contract 10.8: a command word whose last path part is written out is the program of that
    name, and the command is judged as it - where what stands before the name gives one word: a variable or a
    substitution in double quotes, or outside them a variable of the environment that the line does not set. The
    refusal of 10.1 stays where the name itself is made, and where what stands before it may be more than a
    directory. `DST` in a form is what the command would write, `PROG` the place of the made directory."""

    HINT = MadeCommandWord.HINT
    TARGETS = MadeCommandWord.TARGETS
    RUN = "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast"
    # the commands of the contract and the ways such a command is written, each with the line that spells the program out
    READS = (
        ("$JAVA_HOME/bin/java -version", "java -version"),
        ('"$JAVA_HOME/bin/javac" -version', "javac -version"),
        ('"$(git rev-parse --show-toplevel)"/gradlew gauntletFast', "./gradlew gauntletFast"),
        ("${JAVA_HOME}/bin/java -version", "java -version"),
        ('"${JAVA_HOME}/bin/java" -version', "java -version"),
        ('"$JAVA_HOME"/bin/java -version', "java -version"),
        ('"$(git rev-parse --show-toplevel)/gradlew" gauntletFast', "./gradlew gauntletFast"),
        ('"`git rev-parse --show-toplevel`"/gradlew gauntletFast', "./gradlew gauntletFast"),
        ('"$(dirname "$0")"/gradlew gauntletFast', "./gradlew gauntletFast"),
        ("$HOME/.sdkman/candidates/java/current/bin/java -version", "java -version"),
        ('"$HOME/My Projects/app/gradlew" gauntletFast', "./gradlew gauntletFast"),
        ('ROOT=$(git rev-parse --show-toplevel); "$ROOT"/gradlew gauntletFast',
         "ROOT=$(git rev-parse --show-toplevel); ./gradlew gauntletFast"),
        ('for d in .; do "$d/gradlew" gauntletFast; done', "for d in .; do ./gradlew gauntletFast; done"),
        ('[ -x "$JAVA_HOME/bin/java" ] && "$JAVA_HOME/bin/java" -version', '[ -x "$JAVA_HOME/bin/java" ] && java -version'),
        ('V=$("$JAVA_HOME/bin/java" -version 2>&1); echo "$V"', 'V=$(java -version 2>&1); echo "$V"'),
        ('echo "$("$JAVA_HOME"/bin/java -version 2>&1)"', 'echo "$(java -version 2>&1)"'),
        ("env A=1 $JAVA_HOME/bin/java -version", "env A=1 java -version"),
        ('timeout 60 "$JAVA_HOME/bin/java" -version', "timeout 60 java -version"),
        ("bash -c '$JAVA_HOME/bin/java -version'", "bash -c 'java -version'"),
        ('eval "$JAVA_HOME/bin/java -version"', 'eval "java -version"'),
        ("$JAVA_HOME/bin/java -version && cat gauntlet/CLAUDE.md", "java -version && cat gauntlet/CLAUDE.md"),
    )
    # what may stand before a written name: a variable of the environment, any variable or a substitution in double quotes
    DIRECTORIES = ("$D/", '"$D"/', "${D}/bin/", '"${D}/bin"/', '"$(dirname x)"/', '"`dirname x`"/', '"$(dirname "$0")"/',
                   "$D/x/$E/", '"$d"/', "$HOME/bin/", '"$D/a b"/')
    # the writes of 10.1 to 10.3, `PROG` where a made directory stands before the name of the program
    WRITES = ("PROGcp SRC DST", "PROGmv SRC DST", "PROGrm -f DST", "echo x | PROGtee DST", "sudo PROGcp SRC DST",
              "env A=1 PROGcp SRC DST", "PROGenv cp SRC DST", "PROGbusybox cp SRC DST", "PROGbash -c 'cp SRC DST'",
              "f() { PROGcp SRC DST; }; f", "true && PROGcp SRC DST", "echo $(PROGcp SRC DST)")
    GIT = ("PROGgit push --force", "PROGgit push --force origin main", "PROGgit commit --no-verify -m x",
           "PROGgit reset --hard origin/main", "sudo PROGgit push --force", "f() { PROGgit push --force; }; f")
    MADE = (
        # the name is made, whatever gives the directory
        "$D/$TOOL SRC DST", "/bin/$TOOL SRC DST", '"$D"/$(echo cp) SRC DST', "$D/c? SRC DST", "$D/{cp,x} SRC DST",
        '"$D/c$X" SRC DST', "$D/ SRC DST", "${D}cp SRC DST", '"$(echo /bin/cp)" SRC DST', '"$(dirname x)/$TOOL" SRC DST',
        # what stands before the name is no single word: a substitution outside quotes, an expansion that gives
        # several words or one the guard does not read, braces, a pattern
        "$(dirname x)/cp SRC DST", "`dirname x`/cp SRC DST", '"$@"/cp SRC DST', '"${A[@]}"/cp SRC DST', "$1/cp SRC DST",
        "$*/cp SRC DST", "${D:-/bin}/cp SRC DST", "{/bin,/usr/bin}/cp SRC DST",
        "$D/b?n/cp SRC DST", "$D[1]/cp SRC DST", "$D:h/cp SRC DST", "$=D/cp SRC DST", '"$D:h/cp" SRC DST',
        # ... or the substitution itself gives the name, and what looks like a name stands inside it
        '"$(case x in x) echo /bin/cp;; esac)" SRC DST', '"$(echo cp; : \')\' /x)" SRC DST',
        '"$(echo cp; : \\) /x)" SRC DST',
        # a variable outside quotes that the line sets - bash splits its value into words, and the first one is the
        # command -, that the shell sets itself, or that is no variable of the environment by its name
        "D=/bin; $D/cp SRC DST", "export D=/bin && $D/cp SRC DST", "read D <<< /bin; $D/cp SRC DST",
        "read 'D' <<< /bin; $D/cp SRC DST", "for D in /bin; do $D/cp SRC DST; done", "printf -v D /bin; ${D}/cp SRC DST",
        ": ${D:=/bin}; $D/cp SRC DST", "typeset D=/bin; $D/cp SRC DST", "(( D = 1 )); $D/cp SRC DST",
        "f() { $D/cp SRC DST; }; D=/bin; f", "D=/bin; echo \"$($D/cp SRC DST)\"", "$OLDPWD/cp SRC DST", "$DIRSTACK/cp SRC DST",
        "read <<< /bin; $REPLY/cp SRC DST", "mapfile -t <<< /bin; $MAPFILE/cp SRC DST",
        "[[ /bin =~ .* ]]; $BASH_REMATCH/cp SRC DST", "$OPTARG/cp SRC DST", "$_/cp SRC DST", "$d/cp SRC DST",
        "$argv/cp SRC DST",
        # code that is read once more: the quotes of the line are gone by the time it is split into words
        'eval "$(dirname x)/cp SRC DST"', 'D=/bin; eval "\\"$D\\"/cp SRC DST"', "bash -c '\"$(dirname x)\"/cp SRC DST'",
        'D=/bin; bash -c "\\"$D\\"/cp SRC DST"', "export D=/bin; bash -c '\"$D\"/cp SRC DST'",
        'D=/bin; env -S "\\"$D\\"/cp SRC DST"', "echo '\"$(dirname x)\"/cp SRC DST' | sh",
        'D=/bin; bash <<EOF\n"$D"/cp SRC DST\nEOF',
    )
    MADE_GIT = ("G='git push'; $G/x --force", "read <<< 'git push'; $REPLY/x --force")
    # what the reader of 10.1 took for a written name: a name that backticks in double quotes make, and a variable
    # the guard knows ($PWD, $CLAUDE_PROJECT_DIR) that the line sets and uses outside quotes
    READ_AS_WRITTEN = (
        '"`echo cp`" SRC DST', '"`echo /bin/cp`" SRC DST', '"/bin/`echo cp`" SRC DST', 'c"`echo p`" SRC DST',
        'sudo "`echo cp`" SRC DST', 'f() { "`echo cp`" SRC DST; }; f', 'true && "`echo cp`" SRC DST',
        "PWD=/bin; $PWD/cp SRC DST", "CLAUDE_PROJECT_DIR=/bin; $CLAUDE_PROJECT_DIR/cp SRC DST",
    )
    READ_AS_WRITTEN_GIT = ('"`echo git`" push --force', '"`echo git`" push --force origin main',
                           '"/usr/bin/`echo git`" commit --no-verify -m x', 'sudo "`echo git`" push --force')

    def test_108_a_written_name_behind_a_made_directory_is_the_program_of_that_name(self):
        for agent in self.TARGETS:
            for command, spelled in self.READS:
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, spelled), spelled)
                    self.assertIsNone(self.judge(agent, command), command)

    def test_108_a_writing_program_behind_a_made_directory_is_judged_as_that_program(self):
        refused = allowed = 0
        for agent, targets in self.TARGETS.items():
            for form in self.WRITES:
                for target in targets:
                    spelled = self.judge(agent, form.replace("PROG", "").replace("DST", target))
                    refused, allowed = refused + (spelled is not None), allowed + (spelled is None)
                    for made in self.DIRECTORIES:
                        command = form.replace("PROG", made).replace("DST", target)
                        with self.subTest(agent=agent, command=command):
                            self.assertEqual(self.judge(agent, command), spelled)
        self.assertTrue(refused and allowed, (refused, allowed))     # the forms hold writes of both kinds

    def test_108_the_human_only_rules_of_git_hold_behind_a_made_directory(self):
        for agent in self.TARGETS:
            for form in self.GIT:
                spelled = self.judge(agent, form.replace("PROG", ""))
                self.assertIsNotNone(spelled, form)
                for made in self.DIRECTORIES:
                    with self.subTest(agent=agent, refused=form.replace("PROG", made)):
                        self.assertEqual(self.judge(agent, form.replace("PROG", made)), spelled)
            # ... and where what stands before `git` is no directory the guard reads
            for command in ("$(dirname x)/git push --force", "D=/usr/bin; $D/git push --force origin main",
                            "`dirname x`/git commit --no-verify -m x"):
                with self.subTest(agent=agent, refused=command):
                    self.assertIsNotNone(self.judge(agent, command), command)

    def test_108_a_logged_run_behind_such_a_wrapper_is_in_the_background(self):
        for wrapper in ("nohup", "setsid"):
            spelled = self.judge("main", f"{wrapper} {self.RUN}")
            self.assertIn(wrapper, spelled or "")
            for made in self.DIRECTORIES:
                with self.subTest(refused=f"{made}{wrapper}"):
                    self.assertEqual(self.judge("main", f"{made}{wrapper} {self.RUN}"), spelled)

    def refused_as_made(self, forms, git):
        for agent, targets in self.TARGETS.items():
            for form in forms:
                for target in targets:
                    command = form.replace("DST", target)
                    with self.subTest(agent=agent, refused=command):
                        reason = self.judge(agent, command)
                        self.assertIsNotNone(reason, command)
                        self.assertTrue(reason.endswith(self.HINT), reason)
            for command in git:
                with self.subTest(agent=agent, refused=command):
                    reason = self.judge(agent, command)
                    self.assertIsNotNone(reason, command)
                    self.assertTrue(reason.endswith(self.HINT), reason)

    def test_108_a_made_name_is_refused_as_before(self):
        self.refused_as_made(self.MADE, self.MADE_GIT)

    def test_108_a_name_the_reader_took_for_a_written_one_is_made(self):
        self.refused_as_made(self.READ_AS_WRITTEN, self.READ_AS_WRITTEN_GIT)

    def test_108_the_refusal_names_the_word_as_it_is_written(self):
        for command, word in (('"`echo cp`" SRC /tmp/out', "`echo cp`"), ("D=/bin; $D/cp SRC /tmp/out", "$D/cp"),
                              ("$D/$TOOL SRC /tmp/out", "$D/$TOOL"), ('"$(dirname x)/$TOOL" SRC /tmp/out', "$(dirname x)/$TOOL"),
                              ("read <<< /bin; $REPLY/cp SRC /tmp/out", "$REPLY/cp"), ("$d/cp SRC /tmp/out", "$d/cp"),
                              ('D=/bin; eval "\\"$D\\"/cp SRC /tmp/out"', "$D/cp")):
            for agent in ("main", "tester"):
                with self.subTest(agent=agent, command=command):
                    self.assertEqual(self.judge(agent, command),
                                     MadeCommandWord.REFUSED.format(word).replace("SRC", self.src))


class CommandWordInQuotes(GuardedProject):
    """Revision 4.22.0, contract 11.5.3 - it adds to 10.8. In the quoted part of a command word parentheses, `&`,
    brackets, braces, `*` and `?` are characters of the name and make no name; in double quotes an expansion
    `${NAME<operator>...}` that gives one word gives the directory, like `${NAME}`; and the name of a variable among
    the arguments of the programs that only print or look up (echo, printf without -v, printenv, the search programs
    of the guard) gives it no value. What gives several words, the same characters outside quotes and a line that
    may set the variable are refused as before. `PROG`, `SRC` and `DST` are those of WrittenCommandName."""

    ROLES = ("main", "tester", "reviewer", "precheck-card")
    HINT = MadeCommandWord.HINT
    TARGETS = MadeCommandWord.TARGETS
    # the commands of the contract
    ALLOWED = ('"$HOME/JDK (LTS)/bin/java" -version', '"./[LTS]/bin/java" -version',
               '"${JAVA_HOME:-/usr}/bin/java" -version', "printenv JAVA_HOME && $JAVA_HOME/bin/java -version",
               'echo "JAVA_HOME=$JAVA_HOME"; $JAVA_HOME/bin/java -version')
    REFUSED = ('"${A[@]}/bin/java" -version', '"$@/bin/java" -version', "${X:-/usr}/bin/java -version", "read D; $D/x",
               "D='cp a dir'; $D/x")
    # a directory with such characters inside quotes ...
    QUOTED = ('"$D/JDK (LTS)/bin"/', "'/opt/JDK (LTS)/bin'/", '"./[LTS]/bin"/', '"$HOME/R&D"/', '"/opt/a{b,c}/x*/what?"/',
              "'/opt/[a]/{b}/(c)/d&e/f*/g?'/", '"$D"\'/a (b)\'/', '/opt/"(x)"/', '"$(dirname x)/a (b)"/')
    # ... and one that an expansion with an operator gives, in double quotes
    WITH_OPERATOR = ('"${D:-/bin}"/', '"${D:-/usr}/bin"/', '"${D-/usr}/bin"/', '"${D:=/usr}/bin"/', '"${D:+$D}"/',
                     '"${D:?not set}"/', '"${D%/}"/', '"${D#/x}"/', '"${D/jre/jdk}"/', '"${D:1}"/', '"${D:-"$HOME/jdk"}"/',
                     '"${D:-$(dirname x)}"/', '"${D:-${E:-/bin}}"/', '"${d:-/bin}"/', '"${D:-/opt/JDK (LTS)}"/')
    # the same characters where no quotes stand around them, right after a variable (zsh reads a subscript), in code
    # that is read once more - and `{}`, which find and xargs replace whatever quotes it stands in
    OUTSIDE_QUOTES = ("./[LTS]/cp SRC DST", "/opt/a{b,c}/cp SRC DST", '"/bin/"c? SRC DST', "'/bin/c'? SRC DST",
                      '"$D"/b?n/cp SRC DST', '"$D"/[b]in/cp SRC DST', '"$D"/b*/cp SRC DST', '"$D[1]/cp" SRC DST',
                      'eval "./[LTS]/cp SRC DST"', 'eval "/bin/c? SRC DST"', "bash -c '/bin/c? SRC DST'",
                      "find /bin -name cp -exec '{}' SRC DST \\;", "echo /bin/cp | xargs -I{} '{}' SRC DST",
                      'echo cp | xargs -I{} "/bin/{}" SRC DST')
    # what gives several words, what the guard does not read, an expansion outside quotes, no written name after it
    SEVERAL_WORDS = ('"${A[@]}"/cp SRC DST', '"${!P@}"/cp SRC DST', '"${!D}"/cp SRC DST', '"${D:^E}"/cp SRC DST',
                     '"${=D}"/cp SRC DST', '"${(s: :)D}"/cp SRC DST', '"${D:h}"/cp SRC DST', '"${D:-$@}"/cp SRC DST',
                     '"${D:-${A[@]}}"/cp SRC DST', '"${D:-$=E}"/cp SRC DST', '"${D:-${(z)E}}"/cp SRC DST',
                     '"${D:-${E:^F}}"/cp SRC DST', '"${1:-/bin}"/cp SRC DST', '"${D[1]:-/bin}"/cp SRC DST',
                     "${D:-/bin}/cp SRC DST", "${D:-/usr}/bin/cp SRC DST", '"${D:-cp}" SRC DST', '"${D:-/bin/cp}" SRC DST',
                     '"${D:-/bin}"/c? SRC DST', '"${D:-/bin}"/$TOOL SRC DST', 'eval "\\"${D:-/bin}\\"/cp SRC DST"',
                     "bash -c '\"${D:-/bin}\"/cp SRC DST'")
    # a command that prints or looks up, with the name of the variable among its arguments
    PRINTS = ("printenv D", "echo D", 'echo "D=$D"', "printf '%s\\n' D", 'printf "D=%s\\n" "$D"', "rg D build.gradle",
              "grep -rn D .", "git grep -n D", "env | grep D", "echo D | cat", "(printenv D)", "x=$(printenv D)",
              "if printenv D; then :; fi", 'echo D ${D} "$D"', "command echo D", "env printenv D", "printenv D >/dev/null 2>&1")
    # a line that may give the variable a value: an option, an expansion or a redirection that assigns, another
    # command, a function or an alias under the name of the program, an expression, an array, a program off the list
    MAY_SET = ("printf -v D /bin", "echo ${D:=/bin}", "echo $(( D = 1 ))", "echo x {D}>/dev/null",
               "read D <<< /bin; printenv D", "echo D | read D", 'echo() { read "$1" <<< /bin; }; echo D',
               "alias echo=read; echo D <<< /bin", "eval 'echo() { read \"$1\" <<< /bin; }'; echo D",
               "functions[echo]='read \"$1\" <<< /bin'; echo D", "aliases[echo]=read\necho D <<< /bin",
               "A=(echo D)", ": $(( echo, D = 1 ))", "for echo D in a /bin; do :; done", "true D")

    def refused_as_made(self, forms):
        for agent, targets in self.TARGETS.items():
            for form in forms:
                for target in targets:
                    command = form.replace("DST", target)
                    with self.subTest(agent=agent, refused=command):
                        reason = self.judge(agent, command)
                        self.assertIsNotNone(reason, command)
                        self.assertTrue(reason.endswith(self.HINT), reason)

    def judged_as_spelled(self, directories):
        refused = allowed = 0
        for agent, targets in self.TARGETS.items():
            for made in directories:
                with self.subTest(agent=agent, allowed=f"{made}java -version"):
                    self.assertIsNone(self.judge(agent, f"{made}java -version"))
                for form in WrittenCommandName.WRITES:
                    for target in targets:
                        spelled = self.judge(agent, form.replace("PROG", "").replace("DST", target))
                        refused, allowed = refused + (spelled is not None), allowed + (spelled is None)
                        command = form.replace("PROG", made).replace("DST", target)
                        with self.subTest(agent=agent, command=command):
                            self.assertEqual(self.judge(agent, command), spelled)
                for form in WrittenCommandName.GIT:
                    spelled = self.judge(agent, form.replace("PROG", ""))
                    self.assertIsNotNone(spelled, form)
                    with self.subTest(agent=agent, refused=form.replace("PROG", made)):
                        self.assertEqual(self.judge(agent, form.replace("PROG", made)), spelled)
        self.assertTrue(refused and allowed, (refused, allowed))     # the forms hold writes of both kinds

    def test_1153_the_commands_of_the_contract(self):
        for agent in self.ROLES:
            for command in self.ALLOWED:
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)
            for command in self.REFUSED:
                with self.subTest(agent=agent, refused=command):
                    reason = self.judge(agent, command)
                    self.assertIsNotNone(reason, command)
                    self.assertTrue(reason.endswith(self.HINT), reason)

    def test_1153_a_quoted_character_is_one_of_the_name(self):
        self.judged_as_spelled(self.QUOTED)
        # a name with such a character is the name of no program the guard knows
        for agent in self.ROLES:
            for command in ("'/bin/c?' --version", '"./run (old).sh" --help', "'./[x]/R&D/a*b{1,2}' --help"):
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)

    def test_1153_outside_quotes_the_same_characters_make_the_name(self):
        self.refused_as_made(self.OUTSIDE_QUOTES)

    def test_1153_an_expansion_with_an_operator_in_double_quotes_gives_the_directory(self):
        self.judged_as_spelled(self.WITH_OPERATOR)

    def test_1153_what_gives_several_words_is_refused_as_before(self):
        self.refused_as_made(self.SEVERAL_WORDS)

    def test_1153_what_the_expansion_holds_is_judged_on_its_own(self):
        refused = allowed = 0
        for agent, targets in self.TARGETS.items():
            for target in targets:
                spelled = self.judge(agent, f'echo "$(cp SRC {target})"')
                refused, allowed = refused + (spelled is not None), allowed + (spelled is None)
                for command in (f'"${{X:-$(cp SRC {target})}}/bin/java" -version',
                                f'"${{X:-`cp SRC {target}`}}/bin/java" -version',
                                f'"${{X:-"$(cp SRC {target})"}}/bin/java" -version',
                                f'"${{X:-${{Y:-$(cp SRC {target})}}}}/bin/java" -version'):
                    with self.subTest(agent=agent, command=command):
                        self.assertEqual(self.judge(agent, command), spelled)
        self.assertTrue(refused and allowed, (refused, allowed))

    def test_1153_what_only_prints_or_looks_up_gives_a_variable_no_value(self):
        for agent, targets in self.TARGETS.items():
            for prints in self.PRINTS:
                with self.subTest(agent=agent, allowed=prints):
                    self.assertIsNone(self.judge(agent, f"{prints}; $D/bin/java -version"), prints)
                for target in targets:
                    with self.subTest(agent=agent, prints=prints, target=target):
                        self.assertEqual(self.judge(agent, f"{prints}; $D/cp SRC {target}"),
                                         self.judge(agent, f"{prints}; cp SRC {target}"))

    def test_1153_a_line_that_may_set_the_variable_is_refused_as_before(self):
        self.refused_as_made(tuple(f"{may}; $D/cp SRC DST" for may in self.MAY_SET))

    def test_1153_the_refusal_names_the_word_as_it_is_written(self):
        for command, word in (('"$D[1]/a (b)/cp" SRC /tmp/out', "$D[1]/a (b)/cp"), ("'/bin/c{p,}'? SRC /tmp/out", "/bin/c{p,}?"),
                              ('"${A[@]}/R&D/cp" SRC /tmp/out', "${A[@]}/R&D/cp"),
                              ("echo /bin/cp | xargs -I{} '{}' SRC /tmp/out", "{}"),
                              ('"${D:^E}/[x]/cp" SRC /tmp/out', "${D:^E}/[x]/cp")):
            for agent in ("main", "tester"):
                with self.subTest(agent=agent, command=command):
                    self.assertEqual(self.judge(agent, command),
                                     MadeCommandWord.REFUSED.format(word).replace("SRC", self.src))


class WrappedCommand(GuardedProject):
    """Revision 4.22.0, contract 10.2: a command behind a wrapper that runs it is judged as the command itself -
    behind a word of the shell (coproc, builtin, command, exec, time), a program that starts another one (env, nice,
    nohup, setsid, timeout, stdbuf, sudo, doas, ionice, chrt, taskset, caffeinate, arch, flock, xargs, and GNU's
    gtimeout, genv, gnice, gnohup, gstdbuf, gtime, gxargs) and an applet of busybox or toybox - and behind the words
    zsh has beside them: the precommand modifiers noglob, nocorrect and -, and repeat, a loop that needs no `do`.
    `CMD` in a form is the wrapped command."""

    WRAPPED = (
        # the words of the shell
        "coproc CMD", "coproc C { CMD; }", "coproc { CMD; }", "coproc C if CMD; then :; fi", "builtin command CMD",
        "command CMD", "command -p CMD", "command -- CMD", "exec CMD", "exec -a name CMD", "exec -cl CMD", "time CMD",
        "time -p CMD",
        # the programs, with the options of each that take a value and the operand some of them take first
        "env CMD", "env -i A=1 CMD", "env -u A CMD", "env -uA -i CMD", "env --unset=A CMD", "env --uns A CMD", "env - CMD",
        "env -P /usr/bin CMD", "env -a name CMD", "env --argv0=name CMD", "env -S 'CMD'", "nice CMD", "nice -n 5 CMD",
        "nice -5 CMD", "nice --adjustment=5 CMD", "nohup CMD", "nohup -- CMD", "setsid CMD", "setsid -w CMD", "timeout 5 CMD",
        "timeout -s KILL -k 1 5 CMD", "timeout --signal=KILL 5s CMD", "timeout -k1 -sKILL 5 CMD", "stdbuf -oL CMD",
        "stdbuf -o L -eL CMD", "sudo CMD", "sudo -u root CMD", "sudo -iu root CMD", "sudo -Eu root -- CMD", "sudo -nu root CMD",
        "sudo -T 5 -u root CMD", "sudo --user=root --preserve-env=A CMD", "doas CMD", "doas -u root CMD", "doas -nu root CMD",
        "ionice -c3 CMD", "ionice -c 3 -n 7 CMD", "ionice -tc 3 CMD", "ionice --class idle CMD", "chrt -b 0 CMD", "chrt 10 CMD",
        "chrt -r -T 1 5 CMD", "taskset 1 CMD", "taskset -c 0-3 CMD", "taskset --cpu-list 0 CMD", "caffeinate CMD",
        "caffeinate -i -t 60 CMD", "caffeinate -it 60 CMD", "caffeinate -w 1 CMD", "arch -x86_64 CMD", "arch -arch arm64 CMD",
        "arch -arm64e -e A=1 -d B CMD", "flock /tmp/l CMD", "flock -n -w 5 /tmp/l CMD", "flock -xE 3 /tmp/l CMD",
        "flock /tmp/l -c 'CMD'", "flock -n /tmp/l --command 'CMD'", "xargs CMD < /dev/null", "xargs -n 1 -P 2 CMD < /dev/null",
        "xargs -J % CMD < /dev/null", "xargs -0n1 CMD < /dev/null",
        # GNU's programs beside the BSD ones, a program by its path
        "gtimeout 5 CMD", "genv A=1 CMD", "gnice -n 5 CMD", "gnohup CMD", "gstdbuf -oL CMD", "gtime -p CMD", "gxargs CMD < /dev/null",
        "/usr/bin/env CMD", "/opt/homebrew/bin/gtimeout 5 CMD", "/usr/bin/sudo -u root CMD",
        # the applets
        "busybox CMD", "toybox CMD", "/bin/busybox CMD", "/usr/bin/toybox CMD", "busybox sh -c 'CMD'", "toybox sh -c 'CMD'",
        "busybox ash -c 'CMD'", "busybox env CMD", "busybox nice -n 5 CMD", "busybox timeout 5 CMD", "busybox xargs CMD < /dev/null",
        # the words of zsh: its precommand modifiers and repeat COUNT
        "noglob CMD", "nocorrect CMD", "- CMD", "noglob nocorrect CMD", "builtin noglob CMD", "nocorrect command CMD",
        "noglob env A=1 CMD", "repeat 1 CMD", "repeat 3 { CMD; }", "repeat 2 noglob CMD", "true && - CMD",
        "if nocorrect CMD; then :; fi", "zsh -c 'noglob CMD'", "repeat $N CMD", "repeat 1 repeat 2 CMD",
        # one behind another, behind keywords, assignments and separators
        "sudo env nice CMD", "command builtin command CMD", "nohup timeout 5 busybox CMD", "env A=1 sudo -u root ionice -c3 CMD",
        "if busybox CMD; then :; fi", "true && coproc CMD", "A=1 busybox CMD", "! doas CMD", "true | caffeinate -i CMD",
        "( taskset 1 CMD )", "echo $(busybox CMD)", "bash -c 'coproc CMD'", "eval 'builtin command CMD'",
        # a NAME=value before the command is no wrapper, whatever its value names
        "P=/usr/bin/timeout CMD", "P=/x/env Q=/y/sudo CMD", "PAGER=/usr/bin/nice CMD", "A=/x/flock B=1 CMD",
        # eval, which runs its operands as code: with the end of the options it does not have, behind a wrapper
        "eval CMD", "eval 'CMD'", "eval -- CMD", "eval -- 'CMD'", "builtin eval 'CMD'", "builtin eval -- CMD",
        "command eval -- 'CMD'", "nice bash -c 'eval -- \"CMD\"'",
    )
    GIT = ("coproc CMD", "coproc G { CMD; }", "builtin command CMD", "busybox CMD", "toybox CMD", "doas CMD", "ionice -c3 CMD",
           "chrt 10 CMD", "taskset 1 CMD", "caffeinate -i CMD", "arch -x86_64 CMD", "flock /tmp/l CMD", "flock /tmp/l -c 'CMD'",
           "gtimeout 5 CMD", "genv CMD", "sudo -iu root CMD", "P=/usr/bin/timeout CMD", "env -P /usr/bin CMD", "eval -- CMD",
           "eval -- 'CMD'", "builtin eval 'CMD'", "builtin eval -- CMD", "noglob CMD", "nocorrect CMD", "- CMD",
           "repeat 1 CMD", "repeat 2 { CMD; }", "noglob nocorrect CMD")

    def test_102_what_the_command_writes_is_judged_behind_every_wrapper(self):
        refused = {"main": ("gauntlet/CLAUDE.md", "This command could modify gauntlet, which the main agent must not change. "),
                   "tester": ("src/main/java/x/Order.java",
                              "This command could modify src/main, which the tester agent must not change. ")}
        for form in self.WRAPPED:
            for agent, (target, said) in refused.items():
                command = form.replace("CMD", f"cp SRC {target}")
                with self.subTest(agent=agent, refused=command):
                    self.assertEqual(self.judge(agent, command), said + self.OWNER)
            command = form.replace("CMD", "cp SRC docs/x.md")
            with self.subTest(agent="tester", refused=command):
                self.assertEqual(self.judge("tester", command),
                                 "The tester may only change files under src/test/, src/acceptanceTest/java/, "
                                 "docs/registry/tasks/*-tester.md, docs/registry/release-*.md "
                                 "(this command touches docs/x.md).")
            for agent in ("reviewer", "precheck-card"):
                for write in ("cp SRC docs/x.md", "rm docs/x.md", "touch gauntlet/CLAUDE.md"):
                    command = form.replace("CMD", write)
                    with self.subTest(agent=agent, refused=command):
                        self.assertIn(f"The {agent} is read-only", self.judge(agent, command) or "")

    def test_102_the_wrapper_itself_refuses_nothing(self):
        allowed = {"main": ("cp SRC /tmp/out", "cp SRC docs/y.md", "cat gauntlet/CLAUDE.md", "./gradlew gauntletFast"),
                   "tester": ("cp SRC src/test/java/T.java", "cat gauntlet/CLAUDE.md", "./gradlew test"),
                   "reviewer": ("cat gauntlet/CLAUDE.md", "ls gauntlet", "./gradlew test")}
        for form in self.WRAPPED:
            for agent, commands in allowed.items():
                for wrapped in commands:
                    command = form.replace("CMD", wrapped)
                    with self.subTest(agent=agent, allowed=command):
                        self.assertIsNone(self.judge(agent, command), command)

    def test_102_the_human_only_rules_of_git_hold_behind_every_wrapper(self):
        for agent in ("main", "tester", "reviewer", "precheck-card"):
            for form in self.GIT + self.WRAPPED[:13]:
                for git, said in (("git push --force", "Force-pushing is reserved for the human."),
                                  ("git commit --no-verify -m x", "Skipping git hooks (--no-verify) is reserved for the human.")):
                    command = form.replace("CMD", git)
                    with self.subTest(agent=agent, refused=command):
                        self.assertEqual(self.judge(agent, command), said)

    def test_102_a_cd_behind_a_wrapper_that_starts_a_process_does_not_move_the_shell(self):
        # `env cd /tmp` runs the program /usr/bin/cd, `coproc cd /tmp` a subshell, `exec cd /tmp` leaves no shell:
        # the command that follows still runs in the project
        for wrapper in ("env", "env -i", "nice", "nohup", "timeout 5", "stdbuf -oL", "setsid", "sudo", "doas", "busybox",
                        "toybox", "coproc", "exec", "xargs", "caffeinate", "ionice -c3", "flock /tmp/l", "gtimeout 5",
                        # `time` is the keyword of the shell only where it starts the pipeline
                        "/usr/bin/time", "command time", "A=1 time", "env time"):
            for join in ("; ", " && ", " || ", "\n"):
                command = f"{wrapper} cd /tmp{join}cp SRC gauntlet/CLAUDE.md"
                with self.subTest(agent="main", refused=command):
                    self.assertEqual(self.judge("main", command),
                                     "This command could modify gauntlet, which the main agent must not change. " + self.OWNER)
            with self.subTest(agent="tester", wrapper=wrapper):
                self.assertIn("could modify src/main",
                              self.judge("tester", f"{wrapper} cd /tmp; cp SRC src/main/java/x/Order.java") or "")
            with self.subTest(agent="reviewer", wrapper=wrapper):
                self.assertIn("read-only", self.judge("reviewer", f"{wrapper} cd /tmp; touch docs/x.md") or "")
        # ... and the shell's own cd does, behind the words that leave the command in the shell
        for wrapper in ("command", "command -p", "builtin", "builtin command", "time", "time -p", "!", "A=1", "A=1 B=2 command",
                        "noglob", "nocorrect", "-", "builtin noglob", "repeat 1"):
            with self.subTest(agent="main", allowed=wrapper):
                self.assertIsNone(self.judge("main", f"{wrapper} cd /tmp && cp SRC gauntlet/CLAUDE.md"))
            command = f"{wrapper} cd gauntlet/hooks && cp SRC stop_gate.py"
            with self.subTest(agent="main", refused=command):
                self.assertEqual(self.judge("main", command),
                                 "This command could modify gauntlet, which the main agent must not change. " + self.OWNER)

    def test_102_the_directory_a_wrapper_gives_its_command(self):
        # env -C and sudo -D run the command in another directory, and only that command
        for wrapper in ("env -C gauntlet/hooks", "env -Cgauntlet/hooks", "env -iC gauntlet/hooks", "env --chdir=gauntlet/hooks",
                        "env --chdir gauntlet/hooks", "env --chd=gauntlet/hooks", "genv -C gauntlet/hooks",
                        "sudo -D gauntlet/hooks", "sudo -u root -D gauntlet/hooks", "sudo --chdir=gauntlet/hooks",
                        "sudo --chdir gauntlet/hooks -u root", "nice env -C gauntlet/hooks"):
            command = f"{wrapper} cp SRC stop_gate.py"
            with self.subTest(agent="main", refused=command):
                self.assertEqual(self.judge("main", command),
                                 "This command could modify gauntlet, which the main agent must not change. " + self.OWNER)
            command = f"{wrapper} true; cp SRC gauntlet/CLAUDE.md"
            with self.subTest(agent="main", refused=command):
                self.assertIn("could modify gauntlet", self.judge("main", command) or "")
            with self.subTest(agent="main", allowed=wrapper):
                self.assertIsNone(self.judge("main", f"{wrapper} true; cp SRC docs/y.md"))
        for agent, command in (("main", "env -C /tmp cp SRC gauntlet/CLAUDE.md"), ("main", "env -C docs cp SRC y.md"),
                               ("tester", "env -C src/test/java cp SRC T.java"),
                               ("tester", "env --chdir=src/test cp SRC java/T.java")):
            with self.subTest(agent=agent, allowed=command):
                self.assertIsNone(self.judge(agent, command), command)
        for agent, command, said in (("tester", "env -C src/main/java/x cp SRC Order.java", "could modify src/main"),
                                     ("tester", "env -C docs cp SRC x.md", "may only change files under"),
                                     ("reviewer", "env -C docs touch x.md", "read-only")):
            with self.subTest(agent=agent, refused=command):
                self.assertIn(said, self.judge(agent, command) or "")

    def test_102_busybox_install_writes_the_directory_it_names(self):
        for agent, command, said in (("main", "busybox --install gauntlet/hooks", "could modify gauntlet"),
                                     ("main", "busybox --install -s gauntlet/hooks", "could modify gauntlet"),
                                     ("main", "/bin/busybox --install -s .claude", "could modify .claude"),
                                     ("tester", "busybox --install -s src/main/java", "could modify src/main"),
                                     ("reviewer", "busybox --install -s docs", "read-only")):
            with self.subTest(agent=agent, refused=command):
                self.assertIn(said, self.judge(agent, command) or "")
        for agent, command in (("main", "busybox --install -s /tmp/bb"), ("main", "busybox --list"), ("reviewer", "busybox --list"),
                               ("reviewer", "busybox"), ("reviewer", "toybox --long")):
            with self.subTest(agent=agent, allowed=command):
                self.assertIsNone(self.judge(agent, command), command)

    def test_102_a_logged_run_is_not_in_the_background_behind_a_word_that_is_no_wrapper(self):
        run = "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast"
        for command in (f"P=/x/nohup {run}", f"NOHUP=1 A=/usr/bin/setsid {run}", f"caffeinate -i {run}", f"time {run}",
                        f"gtimeout 900 {run}", f"busybox nice {run}", f"noglob {run}", f"repeat 1 {run}",
                        f"repeat $(echo 1) {run}", f"repeat 1 coproc sleep 5; {run}"):
            with self.subTest(agent="main", allowed=command):
                self.assertIsNone(self.judge("main", command), command)
        for command, how in ((f"gnohup {run}", "nohup"), (f"busybox nohup {run}", "nohup"), (f"coproc {run}", "coproc"),
                             (f"env setsid {run}", "setsid"), (f"noglob nohup {run}", "nohup"),
                             (f"nocorrect setsid {run}", "setsid"),
                             # the command of zsh's repeat is in the background like the same command without it
                             (f"repeat 1 coproc {run}", "coproc"), (f"repeat 2 repeat 1 coproc {run}", "coproc"),
                             (f"repeat 1 time coproc {run}", "coproc"), (f"repeat 1 {{ coproc {run}; }}", "coproc"),
                             (f"repeat $N coproc {run}", "coproc"), (f"repeat $(echo 1) coproc {run}", "coproc"),
                             (f"repeat 1 coproc R {{ {run}; }}", "coproc"), (f"repeat 1 nohup {run}", "nohup"),
                             (f"repeat 1 {run} &", "&")):
            with self.subTest(agent="main", refused=command):
                reason = self.judge("main", command) or ""
                self.assertIn("run_in_background", reason)
                self.assertIn(how, reason)


class FunctionBody(GuardedProject):
    """Revision 4.22.0, contract 10.3: the body of a function - `f() { ...; }`, `function f { ...; }` - is judged as
    the commands of the line it stands in. The first command of `function f { cmd; }` stands in the same simple
    command as the name, and was no command to the guard. `CMD` in a form is a command of the body."""

    DEFINED = (
        "function f { CMD; }; f", "function f { CMD; }", "function f { CMD; } > /dev/null; f", "function f { CMD; } 2>&1; f",
        "function  f  {  CMD ; } ; f", "function f { CMD & }; f", "function f { CMD | cat; }; f", "function f { CMD && true; }; f",
        "function f-x { CMD; }; f-x", "function f.x { CMD; }; f.x", "function a:b { CMD; }; a:b", "function if { CMD; }; \\if",
        "function for { CMD; }", "true && function f { CMD; } && f", "if true; then function f { CMD; }; f; fi",
        "export -f f; function f { CMD; }; f", "function f { function g { CMD; }; g; }; f", "time function f { CMD; }; f",
        "! function f { CMD; }", "function f { if true; then CMD; fi; }; f", "function f { echo a; CMD; }; f",
        "function f { time CMD; }; f", "function f { env CMD; }; f", "function f { command CMD; }; f", "function f { coproc CMD; }; f",
        "function f { eval 'CMD'; }; f", "function f { bash -c 'CMD'; }; f", "bash -c 'function f { CMD; }; f'",
        "eval 'function f { CMD; }; f'", "echo $(function f { CMD; }; f)", "( function f { CMD; }; f )",
        # zsh: several names, and a function without a name that runs at once
        "function f g { CMD; }; g", "function { CMD; }",
        # the forms the guard read before
        "f() { CMD; }; f", "f () { CMD; }; f", "function f() { CMD; }; f", "function f {\n  CMD\n}\nf", "function f\n{\n  CMD\n}\nf",
        "f()\n{\n  CMD\n}\nf", "f() ( CMD ); f", "function f ( CMD ); f", "f() if true; then CMD; fi; f",
        "function f for i in 1; do CMD; done; f",
    )
    OLD_FORMS = 10                  # how many forms at the end of DEFINED the guard of 4.21.0 read as well

    def test_103_the_body_of_a_function_is_judged_as_the_commands_of_the_line(self):
        refused = {"main": ("cp SRC gauntlet/CLAUDE.md", "This command could modify gauntlet, which the main agent must not change. "),
                   "tester": ("cp SRC src/main/java/x/Order.java",
                              "This command could modify src/main, which the tester agent must not change. ")}
        for form in self.DEFINED:
            for agent, (write, said) in refused.items():
                command = form.replace("CMD", write)
                with self.subTest(agent=agent, refused=command):
                    self.assertEqual(self.judge(agent, command), said + self.OWNER)
            command = form.replace("CMD", "cp SRC docs/x.md")
            with self.subTest(agent="tester", refused=command):
                self.assertEqual(self.judge("tester", command),
                                 "The tester may only change files under src/test/, src/acceptanceTest/java/, "
                                 "docs/registry/tasks/*-tester.md, docs/registry/release-*.md "
                                 "(this command touches docs/x.md).")
            for agent in ("reviewer", "precheck-card"):
                for write in ("touch docs/x.md", "rm docs/x.md", "cp SRC gauntlet/CLAUDE.md"):
                    command = form.replace("CMD", write)
                    with self.subTest(agent=agent, refused=command):
                        self.assertIn(f"The {agent} is read-only", self.judge(agent, command) or "")

    def test_103_the_human_only_rules_of_git_hold_in_the_body(self):
        for agent in ("main", "tester", "reviewer", "precheck-card"):
            for form in self.DEFINED:
                for git, said in (("git push --force", "Force-pushing is reserved for the human."),
                                  ("git commit --no-verify -m x", "Skipping git hooks (--no-verify) is reserved for the human.")):
                    command = form.replace("CMD", git)
                    with self.subTest(agent=agent, refused=command):
                        self.assertEqual(self.judge(agent, command), said)

    def test_103_a_made_command_word_in_the_body_is_refused(self):
        for agent in ("main", "reviewer"):
            for form in self.DEFINED[:8] + self.DEFINED[-self.OLD_FORMS:-4]:
                for word in ("$TOOL", "$(echo cp)", "{cp,SRC,/tmp/out}", "/bin/c?"):
                    command = form.replace("CMD", f"{word} SRC /tmp/out")
                    with self.subTest(agent=agent, refused=command):
                        self.assertTrue((self.judge(agent, command) or "").endswith(MadeCommandWord.HINT), command)
            # zsh takes the name of a function from a substitution: where its body starts the guard does not read
            for command in ("function $(echo f) { $(echo cp) SRC /tmp/out; }; f", "function `echo f` { $TOOL SRC /tmp/out; }; f",
                            "function $(echo f) g { $(echo cp) SRC /tmp/out; }; g", "function $(echo f) { cat README.md; }; f",
                            "function f$(echo x) { cat README.md; }; fx"):
                with self.subTest(agent=agent, refused=command):
                    self.assertTrue((self.judge(agent, command) or "").endswith(MadeCommandWord.HINT), command)
        # ... and with the name in a variable the body is read as before
        self.assertIsNone(self.judge("main", "function $N { cat gauntlet/CLAUDE.md; }; f"))
        self.assertIn("could modify gauntlet", self.judge("main", "function $N { cp SRC gauntlet/CLAUDE.md; }; f") or "")

    def test_103_what_the_body_writes_by_a_redirection_or_a_logged_run_is_judged(self):
        run = "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast"
        for form in self.DEFINED[:5] + self.DEFINED[6:8]:
            for write, said in (("echo x > gauntlet/CLAUDE.md", "could modify gauntlet"),
                                (f"{run} --log gauntlet/CLAUDE.md", "could modify gauntlet"),
                                ("tee .claude/settings.json < SRC", "could modify .claude")):
                command = form.replace("CMD", write)
                with self.subTest(agent="main", refused=command):
                    self.assertIn(said, self.judge("main", command) or "")
        for command in (f"function f {{ {run} & }}; f", f"function f {{ nohup {run}; }}; f"):
            with self.subTest(agent="main", refused=command):
                self.assertIn("run_in_background", self.judge("main", command) or "")

    def test_103_a_function_that_writes_nothing_protected_is_allowed(self):
        allowed = {"main": ("cp SRC /tmp/out", "cp SRC docs/y.md", "cat gauntlet/CLAUDE.md", "./gradlew gauntletFast",
                            "echo \"$@\" >> /tmp/run.log", "./gradlew test --tests \"$1\"", "git status"),
                   "tester": ("cp SRC src/test/java/T.java", "cat gauntlet/CLAUDE.md", "./gradlew test"),
                   "reviewer": ("cat gauntlet/CLAUDE.md", "ls gauntlet", "./gradlew test", "git log --oneline")}
        for form in self.DEFINED:
            for agent, commands in allowed.items():
                for body in commands:
                    command = form.replace("CMD", body)
                    with self.subTest(agent=agent, allowed=command):
                        self.assertIsNone(self.judge(agent, command), command)
        # the word `function` where no command starts is no definition
        for command in ("git log -S function --oneline", "grep -rn function src/main", "echo function f",
                        "echo function f { cp; }"):
            for agent in ("main", "reviewer"):
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)

    def test_103_a_cd_in_the_body_runs_when_the_function_is_called(self):
        # by the next command of the line the function has been called or it has not: the directory is either one
        for body in ("f() { cd /tmp; }", "f () { cd /tmp; }", "function f { cd /tmp; }", "function f() { cd /tmp; }",
                     "f() { pushd /tmp; }", "f() { { cd /tmp; }; }", "f() { g() { cd /tmp; }; }", "f() { if true; then cd /tmp; fi; }",
                     "f()\n{\n  cd /tmp\n}", "function f\n{\n  cd /tmp\n}", "f() { cd /tmp; }; g() { cd docs; }",
                     "if true; then f() { cd /tmp; }; fi", "f() { echo hi; cd /tmp; }", "function f { echo hi; cd /tmp; }",
                     # a body without braces: where it ends is not read
                     "f() if true; then cd /tmp; fi", "function f if true; then cd /tmp; fi",
                     "f() while true; do cd /tmp; break; done", "function f for d in /tmp; do cd /tmp; done"):
            for call in ("", "; f"):
                for join in ("; ", "\n", " && "):
                    command = f"{body}{call}{join}cp SRC gauntlet/CLAUDE.md"
                    with self.subTest(agent="main", refused=command):
                        self.assertEqual(self.judge("main", command),
                                         "This command could modify gauntlet, which the main agent must not change. " + self.OWNER)
                command = f"{body}{call}; cp SRC src/main/java/x/Order.java"
                with self.subTest(agent="tester", refused=command):
                    self.assertIn("could modify src/main", self.judge("tester", command) or "")
                command = f"{body}{call}; touch docs/x.md"
                with self.subTest(agent="reviewer", refused=command):
                    self.assertIn("read-only", self.judge("reviewer", command) or "")
                # ... and a write that is no protected path in either directory is allowed as before
                command = f"{body}{call}; cp SRC /tmp/out; cp SRC docs/y.md; ./gradlew test"
                with self.subTest(agent="main", allowed=command):
                    self.assertIsNone(self.judge("main", command), command)
        # the directory the body moves to counts as well
        for command in ("f() { cd gauntlet/hooks; }; f; cp SRC stop_gate.py", "function f { cd gauntlet/hooks; }; f; cp SRC stop_gate.py",
                        "function f { cd gauntlet/hooks; }; f && echo x > stop_gate.py", "f() { cd /tmp; } > gauntlet/CLAUDE.md; f",
                        "function f { cd /tmp; } > gauntlet/CLAUDE.md; f", "f() { cd gauntlet/hooks; } > stop_gate.py; f; f"):
            with self.subTest(agent="main", refused=command):
                self.assertEqual(self.judge("main", command),
                                 "This command could modify gauntlet, which the main agent must not change. " + self.OWNER)

    def test_103_inside_the_body_its_cd_is_followed(self):
        for agent, command, said in (
                ("main", "f() { cd gauntlet/hooks; cp SRC stop_gate.py; }; f", "could modify gauntlet"),
                ("main", "function f { cd gauntlet/hooks; cp SRC stop_gate.py; }; f", "could modify gauntlet"),
                ("main", "function f { cd gauntlet/hooks && cp SRC stop_gate.py; }; f", "could modify gauntlet"),
                ("main", "function f { cd gauntlet; echo x > CLAUDE.md; }; f", "could modify gauntlet"),
                ("tester", "function f { cd src/main/java/x; cp SRC Order.java; }; f", "could modify src/main"),
                ("tester", "function f { cd docs; cp SRC x.md; }; f", "may only change files under"),
                ("reviewer", "function f { cd docs; touch x.md; }; f", "read-only")):
            with self.subTest(agent=agent, refused=command):
                self.assertIn(said, self.judge(agent, command) or "")
        for agent, command in (("main", "f() { cd docs; cp SRC y.md; }; f"), ("main", "function f { cd docs; cp SRC y.md; }; f"),
                               ("main", "function f { cd /tmp; cp SRC gauntlet/CLAUDE.md; }; f"),
                               ("tester", "f() { cd src/test/java; cp SRC T.java; }; f"),
                               ("tester", "function f { cd src/test/java; cp SRC T.java; }; f"),
                               ("tester", "function f { cd src/test; cp SRC java/T.java; }; f")):
            with self.subTest(agent=agent, allowed=command):
                self.assertIsNone(self.judge(agent, command), command)

    def test_103_a_cd_of_the_line_is_followed_as_before(self):
        # a list of commands in braces is no body, and a subshell ends its own cd - also the one that is a body
        for command in ("{ cd /tmp; cp SRC gauntlet/CLAUDE.md; }", "{ cd /tmp; }; cp SRC gauntlet/CLAUDE.md",
                        "cd /tmp && { cp SRC gauntlet/CLAUDE.md; }", "if cd /tmp; then cp SRC gauntlet/CLAUDE.md; fi",
                        "cd /tmp; f() { echo hi; }; cp SRC gauntlet/CLAUDE.md", "f() { echo hi; }; cd /tmp; cp SRC gauntlet/CLAUDE.md",
                        "function f { echo hi; }; cd /tmp; cp SRC gauntlet/CLAUDE.md", "arr=(); { cd /tmp; cp SRC gauntlet/CLAUDE.md; }",
                        "X=$(pwd); cd /tmp; cp SRC gauntlet/CLAUDE.md", "echo $(date); cd /tmp; cp SRC gauntlet/CLAUDE.md",
                        "(( 1 )); cd /tmp; cp SRC gauntlet/CLAUDE.md", "f() ( cd /tmp; cp SRC gauntlet/CLAUDE.md ); f"):
            with self.subTest(agent="main", allowed=command):
                self.assertIsNone(self.judge("main", command), command)
        for command in ("{ cd gauntlet/hooks; }; cp SRC stop_gate.py", "f() { echo hi; }; cd gauntlet/hooks; cp SRC stop_gate.py",
                        "f() ( cd /tmp ); cp SRC gauntlet/CLAUDE.md", "function f ( cd /tmp ); cp SRC gauntlet/CLAUDE.md",
                        "f() ( cd gauntlet/hooks; cp SRC stop_gate.py ); f", "( f() { cd /tmp; }; f ); cp SRC gauntlet/CLAUDE.md"):
            with self.subTest(agent="main", refused=command):
                self.assertEqual(self.judge("main", command),
                                 "This command could modify gauntlet, which the main agent must not change. " + self.OWNER)

    ROLES = ("main", "tester", "reviewer", "precheck-card")
    MOVES = ("f() { cd gauntlet; }", "function f { cd gauntlet; }", "f() { cd gauntlet/hooks; }", "f() { pushd gauntlet; }",
             "f() { echo hi; cd gauntlet; }", "f() if true; then cd gauntlet; fi")

    def test_1154_after_the_body_a_command_is_judged_in_each_of_the_two_directories(self):
        # contract 11.5.4: the directory before the body and the one the body ends in are both known. What follows
        # is judged in each of them, as in a known directory: the protected name in the line alone refuses nothing
        for agent in self.ROLES:
            for body in self.MOVES:
                for call in ("", "; f", "; f; f"):
                    for write in ("cp SRC /tmp/out", "bash -c 'cp SRC /tmp/out'", "(cp SRC /tmp/out)", 'echo "$(cp SRC /tmp/out)"'):
                        for join in ("; ", "\n", " && "):
                            command = f"{body}{call}{join}{write}"
                            with self.subTest(agent=agent, allowed=command):
                                self.assertIsNone(self.judge(agent, command), command)
            # ... and a write into the directory the body moves to is refused, called or not
            for command in ("f() { cd gauntlet; }; f; cp SRC REFERENCE.md", "f() { cd gauntlet; }; cp SRC REFERENCE.md",
                            "function f { cd gauntlet; }; f; cp SRC REFERENCE.md", "f() { cd gauntlet; }; bash -c 'cp SRC REFERENCE.md'",
                            "f() { cd gauntlet; }; f; echo x > REFERENCE.md", 'f() { cd gauntlet; }; echo "$(cp SRC REFERENCE.md)"'):
                with self.subTest(agent=agent, refused=command):
                    reason = self.judge(agent, command)
                    self.assertIsNotNone(reason, command)
                    if agent == "main":         # the refusal of a write in that directory, with its text
                        self.assertEqual(reason, self.judge("main", "cd gauntlet && " + command.split("; ")[-1]))
                        self.assertEqual(reason, "This command could modify gauntlet, which the main agent must not change. "
                                         + self.OWNER)

    def test_1154_a_role_with_a_scope_writes_inside_it_in_both_directories(self):
        # the write lies outside the scope in the directory before the body or in the one after it
        for command in ("f() { cd /tmp; }; f; cp SRC out.txt", "f() { cd src/test; }; f; cp SRC java/T.java",
                        "f() { cd docs; }; f; cp SRC y.md", "f() { cd src/test/java; }; cp SRC T.java"):
            with self.subTest(agent="tester", refused=command):
                self.assertIn("may only change files under", self.judge("tester", command) or "")
        for command in ("f() { cd /tmp; }; f; cp SRC /tmp/out.txt", "f() { cd src/test; }; f; ./gradlew test",
                        "f() { cd src/test; }; f; cp SRC /tmp/T.java",
                        # inside the scope in both directories, and the path from the root of the project - the way out
                        "f() { cd src/test; }; f; cp SRC src/test/java/T.java",
                        'f() { cd src/test/java; }; f; cp SRC "$CLAUDE_PROJECT_DIR/src/test/java/T.java"'):
            with self.subTest(agent="tester", allowed=command):
                self.assertIsNone(self.judge("tester", command), command)

    def test_1154_a_directory_the_guard_does_not_know_is_judged_as_before(self):
        # one of the two is not known: the text of the whole line is matched, and it names the protected directory
        for command in ('f() { cd gauntlet; cd "$D"; }; cp SRC /tmp/out', 'f() { cd gauntlet; }; cd "$D"; cp SRC /tmp/out',
                        'f() { cd "$D"; cd gauntlet; }; f; cp SRC /tmp/out'):
            with self.subTest(agent="main", refused=command):
                self.assertEqual(self.judge("main", command),
                                 "This command could modify gauntlet, which the main agent must not change. " + self.OWNER)
        # ... and a line that names none is allowed as before
        for command in ('f() { cd "$D"; }; cp SRC /tmp/out', 'f() { cd "$D"; }; f; cp SRC docs/y.md'):
            with self.subTest(agent="main", allowed=command):
                self.assertIsNone(self.judge("main", command), command)


class UnresolvedWritePath(GuardedProject):
    """Revision 4.22.0, contract 10.4: a write by a path that a variable or a substitution gives. The guard does not
    know the path and matches the command line as text: the line outside quotes, and of the strings in quotes the
    values of assignments and the bodies of substitutions - there the value of the path is set. A protected name
    counts with a trailing slash and without one. A redirection is such a write as well."""

    HINT = "the written path comes from a variable or a substitution: spell the path out."
    # the protected name stands in the line, and bash makes the path of it when the line runs
    BY_A_COMMAND = (
        # the value in quotes: an assignment in every form, the list of a loop, the body of a substitution
        "D='gauntlet/CLAUDE.md'; cp SRC \"$D\"", 'D="gauntlet/CLAUDE.md"; cp SRC $D', "export D='gauntlet/hooks'; cp SRC \"$D/stop_gate.py\"",
        "cp SRC $(echo 'gauntlet/CLAUDE.md')", "cp SRC \"$(echo 'gauntlet/CLAUDE.md')\"", "cp SRC `echo 'gauntlet/CLAUDE.md'`",
        "D='gauntlet'; tee \"$D/CLAUDE.md\" < SRC", "for D in 'gauntlet/CLAUDE.md'; do cp SRC \"$D\"; done",
        "declare -x D='gauntlet/CLAUDE.md'; cp SRC \"$D\"", "local D='gauntlet/CLAUDE.md'; cp SRC \"$D\"",
        "readonly D=\"gauntlet/CLAUDE.md\"; cp SRC \"$D\"", "D+='gauntlet/CLAUDE.md'; cp SRC \"$D\"",
        "A=('gauntlet/CLAUDE.md'); cp SRC \"${A[0]}\"", "A=(x 'gauntlet/CLAUDE.md'); cp SRC \"${A[1]}\"",
        "A[0]='gauntlet/CLAUDE.md'; cp SRC \"${A[0]}\"", "D='gauntlet'; mkdir -p \"$D/new\"", "D=\"gauntlet\"; rm -rf $D",
        "cp SRC $(printf '%s' \"gauntlet/CLAUDE.md\")", "D=$(echo 'gauntlet/CLAUDE.md'); cp SRC \"$D\"",
        # the pieces of a word that bash joins
        "D='gaunt'\"let\"; cp SRC $D/CLAUDE.md", "D=gaunt'let'/CLAUDE.md; cp SRC \"$D\"", "cp SRC $(echo 'gaunt'\"let\"/CLAUDE.md)",
        # the value is set on the line, and the write stands in the code another shell runs
        "D='gauntlet/CLAUDE.md'; bash -c 'cp SRC \"$D\"'", "D='gauntlet/CLAUDE.md' sh -c 'cp SRC \"$D\"'",
        "export D='gauntlet/CLAUDE.md'; eval 'cp SRC \"$D\"'", "D='gauntlet'; echo \"$(cp SRC $D/CLAUDE.md)\"",
        "env D='gauntlet/CLAUDE.md' sh -c 'cp SRC \"$D\"'", "bash -c 'D=\"gauntlet/CLAUDE.md\"; cp SRC \"$D\"'",
        # a variable whose name only starts like one the guard knows, a cd by a value in quotes
        "CLAUDE_PROJECT_DIR_OLD='gauntlet'; cp SRC $CLAUDE_PROJECT_DIR_OLD/CLAUDE.md", "PWDX='gauntlet'; cp SRC $PWDX/CLAUDE.md",
        "D='gauntlet/hooks'; cd \"$D\" && cp SRC stop_gate.py", "HOMEX='gauntlet/hooks'; cd $HOMEX && cp SRC stop_gate.py",
    )
    BY_A_REDIRECTION = (
        "echo x > $(echo gauntlet)/CLAUDE.md", "D=gauntlet; echo x > $D/CLAUDE.md", 'D=gauntlet; echo x > "$D"/CLAUDE.md',
        "D='gauntlet'; echo x > \"$D/CLAUDE.md\"", "echo x > `echo gauntlet`/CLAUDE.md", "echo x >> $(echo gauntlet/CLAUDE.md)",
        "echo x &> $(echo gauntlet)/CLAUDE.md", "D=gauntlet; echo x >| $D/CLAUDE.md", "D='gauntlet/CLAUDE.md'; echo x >&\"$D\"",
        "D='gauntlet/CLAUDE.md'; exec 3> \"$D\"", "D=gauntlet/; echo x > ${D}CLAUDE.md", "D=./gauntlet; echo x > $D/CLAUDE.md",
        "D=GAUNTLET; echo x > $D/CLAUDE.md", 'D="$PWD/gauntlet"; echo x > $D/CLAUDE.md', "D=gauntlet; { echo x; } > $D/CLAUDE.md",
        "D=gauntlet; if true; then echo x; fi > $D/CLAUDE.md", "PWDX=gauntlet; echo x > $PWDX/CLAUDE.md",
        "D=gauntlet; bash -c \"echo x > $D/CLAUDE.md\"", "export D=gauntlet; bash -c 'echo x > $D/CLAUDE.md'",
        "for D in 'gauntlet/CLAUDE.md'; do echo x > \"$D\"; done", "D='gaunt'\"let\"; echo x > $D/CLAUDE.md",
        "echo x > \"$(echo 'gauntlet/CLAUDE.md')\"", "read D <<EOF\ngauntlet/CLAUDE.md\nEOF\necho x > $D:gauntlet",
        # a variable the guard knows the value of, and the line gives it another
        "PWD=gauntlet/hooks; echo x > $PWD/stop_gate.py", "read PWD <<< gauntlet/hooks; echo x > ${PWD}/stop_gate.py",
        'CLAUDE_PROJECT_DIR=gauntlet/hooks; echo x > "$CLAUDE_PROJECT_DIR/stop_gate.py"',
        "for PWD in gauntlet/hooks; do echo x > $PWD/stop_gate.py; done", 'export "PWD=gauntlet/hooks"; echo x > $PWD/stop_gate.py',
    )

    def test_104_a_protected_name_in_quotes_counts_for_a_write_by_a_variable_or_a_substitution(self):
        owner = "This command could modify gauntlet, which the main agent must not change. " + self.OWNER
        for command in self.BY_A_COMMAND + self.BY_A_REDIRECTION:
            with self.subTest(agent="main", refused=command):
                reason = self.judge("main", command) or ""
                self.assertTrue(reason.startswith(owner), reason or command)
        # the refusal tells what to do; after a cd the guard could not follow it names the path alone
        for command in self.BY_A_COMMAND[:22] + self.BY_A_REDIRECTION[:17]:
            with self.subTest(agent="main", refused=command):
                self.assertEqual(self.judge("main", command), owner + " " + self.HINT)

    def test_104_every_role_is_refused(self):
        for command in self.BY_A_COMMAND + self.BY_A_REDIRECTION:
            for agent, said in (("reviewer", "The reviewer is read-only"),
                                ("precheck-card", "The precheck-card is read-only")):
                with self.subTest(agent=agent, refused=command):
                    self.assertIn(said, self.judge(agent, command) or "")
            hardened = command.replace("gauntlet/CLAUDE.md", "src/main/java/x/Order.java").replace(
                "gauntlet/hooks", "src/main/java/x").replace("stop_gate.py", "Order.java").replace(
                "gaunt'let'/CLAUDE.md", "src/'main'/java/x/Order.java").replace("'gaunt'\"let\"", "'src/'\"main\"").replace(
                "gauntlet", "src/main").replace("GAUNTLET", "SRC/MAIN").replace("CLAUDE.md", "java/x/Order.java")
            with self.subTest(agent="tester", refused=hardened):
                self.assertIn("tester", self.judge("tester", hardened) or "")
        # a role with a scope: a redirection names the protected path to it where the line names one, a command
        # by a variable is outside the scope as before ...
        for agent, command, said in (
                ("tester", "echo x > $(echo src/main)/java/x/Order.java", "could modify src/main"),
                ("tester", "D='src/main'; cp SRC \"$D/java/x/Order.java\"", "may only change files under"),
                ("tester", "echo x > $(echo gauntlet)/CLAUDE.md", "could modify gauntlet"),
                ("tester", "D='gauntlet'; cp SRC \"$D/CLAUDE.md\"", "may only change files under"),
                # ... and a redirection whose word starts with a substitution is refused whatever the line names
                ("tester", "echo x > $(echo docs)/x.md", "may only change files under"),
                ("tester", "echo x > `mktemp`", "may only change files under"),
                ("tester", "echo x > $(echo /tmp)/x.md", "may only change files under")):
            with self.subTest(agent=agent, refused=command):
                reason = self.judge(agent, command) or ""
                self.assertIn(said, reason)
                self.assertTrue(reason.endswith(self.HINT), reason)

    def test_104_the_configuration_of_the_users_agents_counts_as_well(self):
        for command in ('F="$HOME/.env"; echo x > $F', 'F=~/.env; echo x >> "$F"', "F='~/.env'; cp SRC \"$F\"",
                        "cp SRC \"$(echo '~/.env')\""):
            with self.subTest(agent="main", refused=command):
                reason = self.judge("main", command) or ""
                self.assertTrue(reason.startswith("~/.env is the user's environment file"), reason or command)
                self.assertTrue(reason.endswith("Do not touch it. " + self.HINT), reason)
        # a path the guard reads is refused by what it is, with the words it was refused with before
        for command in ("echo '{}' > \"$HOME/.claude/settings.json\"", "echo '{}' > ~/.claude/settings.json"):
            with self.subTest(agent="main", refused=command):
                self.assertNotIn(self.HINT, self.judge("main", command) or self.HINT)
        self.assertEqual(self.judge("main", "echo '{}' > \"$HOME/.claude/settings.json\""),
                         self.judge("main", "echo '{}' > ~/.claude/settings.json"))

    def test_104_a_write_by_a_path_the_guard_reads_is_judged_by_the_path(self):
        # no variable in the written path, or one the guard knows: what the line names beside it is not what it writes
        for command in ('echo "gauntlet ok" > /tmp/note.txt', 'grep -c "gauntlet" README.md > /tmp/count.txt',
                        "cat gauntlet/CLAUDE.md > /tmp/copy.md", 'echo x > "$PWD/docs/y.md"', "echo x > ${PWD}/docs/y.md",
                        'echo "see gauntlet/README.md" > "$CLAUDE_PROJECT_DIR/docs/y.md"', 'git commit -m "fix gauntlet docs"',
                        "git commit -m 'update gauntlet/README.md notes' -- docs/y.md", "cp SRC docs/y.md; echo 'gauntlet done'",
                        "cat > /tmp/report.md <<EOF\nsee gauntlet/README.md\nEOF", "echo done >&2; cat gauntlet/CLAUDE.md",
                        'python3 gauntlet/tools/symbol_map.py > "$PWD/build/map.txt"', "PWD=/tmp; echo x > $PWD/out.txt",
                        "echo OLDPWD=$OLDPWD; cat gauntlet/CLAUDE.md > $PWD/build/copy.md",
                        'D=\'gauntlet/CLAUDE.md\'; cat "$D" > /tmp/copy.md', "cat $(echo 'gauntlet/CLAUDE.md') > /tmp/copy.md",
                        "exec 3>&1; echo x >&3; cat gauntlet/CLAUDE.md", "echo x 2>&1 | tee /tmp/out; ls gauntlet",
                        # > compares in [[ ]] and in (( )), and is a character in quotes
                        '[[ "$a" > "$b" ]] && cat gauntlet/CLAUDE.md', "(( $a > $b )) && cat gauntlet/CLAUDE.md",
                        "awk '$1 > $2' gauntlet/CLAUDE.md", 'echo "a > $b"; ls gauntlet', "echo x > '$D'; ls gauntlet"):
            with self.subTest(agent="main", allowed=command):
                self.assertIsNone(self.judge("main", command), command)
        # a write by a variable or a substitution where the line names no protected path
        for command in ('D=/tmp/out; cp SRC "$D"', 'OUT=$(mktemp); ./gradlew test > "$OUT" 2>&1; tail -5 "$OUT"',
                        'OUT=$(mktemp); ./gradlew gauntletFast > "$OUT" 2>&1; tail -5 "$OUT"', 'T=$(mktemp -d); cp SRC "$T/a"; ls "$T"',
                        'mkdir -p "$TMPDIR/x" && cp SRC "$TMPDIR/x/a"', "echo x > $(mktemp)", "echo x > /tmp/out-$(date +%s).log",
                        'cat <<EOF > "$TMPDIR/x"\nplain\nEOF', './gradlew "gauntlet" > "$TMPDIR/gauntlet.log" 2>&1',
                        "D='docs'; cp SRC \"$D/y.md\"", "D=docs; echo x > $D/y.md", "A=('docs/y.md'); cp SRC \"${A[0]}\"",
                        "OUT=$(./gradlew -q gauntlet); echo \"$OUT\" > \"$TMPDIR/x\""):
            with self.subTest(agent="main", allowed=command):
                self.assertIsNone(self.judge("main", command), command)
        for command in ("echo x > /tmp/out.txt", "echo x > src/test/java/T.java", 'echo x > "$PWD/src/test/java/T.java"',
                        "echo x > /tmp/out-$(date +%s).log", "echo x > src/test/java/T$(date +%s).java"):
            with self.subTest(agent="tester", allowed=command):
                self.assertIsNone(self.judge("tester", command), command)

    def test_104_a_quoted_argument_is_text_as_before(self):
        # of the strings in quotes only the values of assignments and the bodies of substitutions are matched: a
        # quoted argument beside a write by a variable is what the command reads or prints, as before
        for command in ('cp "$HOME/.env" .env.local', 'mkdir -p /tmp/out-$(date +%s) && cat "gauntlet/CLAUDE.md"',
                        'echo "see gauntlet/README.md" > "$TMPDIR/note.txt"', 'cp SRC "$TMPDIR/a"; echo "gauntlet done"',
                        'cat > "$TMPDIR/report.md" <<EOF\nsee gauntlet/README.md\nEOF', "grep -c 'gauntlet' README.md > \"$TMPDIR/n\"",
                        'git log --oneline -- "gauntlet" > "$TMPDIR/kit-log.txt"'):
            with self.subTest(agent="main", allowed=command):
                self.assertIsNone(self.judge("main", command), command)

    def test_104_the_price_is_a_protected_name_beside_such_a_write(self):
        # what the line only reads or prints is refused too: the guard cannot tell it from the value of the path
        owner = "This command could modify gauntlet, which the main agent must not change. " + self.OWNER + " " + self.HINT
        for command in ("cat gauntlet/REFERENCE.md > $TMPDIR/ref.md", 'OUT=$(mktemp); grep -c gauntlet README.md > "$OUT"',
                        'T=$(mktemp); git log --oneline -- gauntlet > "$T"', 'ls gauntlet; echo x > "$TMPDIR/x"',
                        'python3 gauntlet/tools/symbol_map.py src > "$TMPDIR/map.txt"',
                        # an assignment and the body of a substitution count whatever they are for
                        "MSG='see gauntlet/README.md'; echo \"$MSG\" > \"$TMPDIR/note.txt\"",
                        'X=$(cat "gauntlet/CLAUDE.md"); cp SRC "$TMPDIR/x"'):
            with self.subTest(agent="main", refused=command):
                self.assertEqual(self.judge("main", command), owner)

    def test_1155_the_words_of_an_assignment_are_returned_as_they_are_written(self):
        # contract 11.5.5: the words come from the line as it is written, and the neutralised line only says where
        # a simple command ends - a value in quotes that starts with a line break or a `;` is what it is
        for command, words in (('D="\ngauntlet/x"; cp a $D', ["D=\ngauntlet/x"]), ("D=';gauntlet/x'", ["D=;gauntlet/x"]),
                               ('A=("\ngauntlet/x" \'b;c\')', ["A=", "\ngauntlet/x", "b;c"]),
                               ('for D in "\ngauntlet/x" "a|b"; do :; done', ["\ngauntlet/x", "a|b"]),
                               ('export D="(x) & `y` > z"', ["D=(x) & `y` > z"]), ("D=\"a b\" E='c'\"d\" cp x y", ["D=a b", "E=cd"]),
                               # an escaped separator is a character of its word
                               ('D="\ngauntlet/x" F=a\\;b; :', ["D=\ngauntlet/x", "F=a;b"]),
                               # the words the function gave before
                               ("D='gauntlet/CLAUDE.md'; cp a \"$D\"", ["D=gauntlet/CLAUDE.md"]),
                               ("D='gaunt'\"let\"; A=(x 'y z'); for E in p 'q r'; do :; done", ["D=gauntlet", "A=", "x", "y z", "p", "q r"]),
                               ("env D='a' E=b cmd; echo 'F=c' \"G=d\"", ["D=a", "E=b", "F=c", "G=d"])):
            with self.subTest(command=command):
                self.assertEqual(self.guard.assigned_words(command), words)

    def test_1155_a_value_in_quotes_names_its_path_whatever_it_starts_with(self):
        # the forms handed over with the finding and their neighbours: the main agent alone was allowed them
        owner = "This command could modify {}, which the main agent must not change. " + self.OWNER + " " + self.HINT
        for command, hit in (('D="\ngauntlet/hooks/stop_gate.py"; cp SRC $D', "gauntlet"),
                             ('D="\n.claude/settings.json"; echo OVERWRITTEN > $D', ".claude"),
                             ('for D in "\ngauntlet/hooks/stop_gate.py"; do cp SRC $D; done', "gauntlet"),
                             ('A=("\ngauntlet/hooks/stop_gate.py"); cp SRC ${A[0]}', "gauntlet"),
                             ('D=";gauntlet/hooks/stop_gate.py"; cp SRC ${D#;}', "gauntlet"),
                             ("D='&gauntlet/hooks/stop_gate.py'; cp SRC ${D#?}", "gauntlet"),
                             ('D="(gauntlet/hooks/stop_gate.py"; cp SRC ${D#?}', "gauntlet"),
                             ('D="\n\tgauntlet/hooks/stop_gate.py"; cp SRC $D', "gauntlet"),
                             ('D="\ngauntlet/hooks/stop_gate.py" F=x\\;y; cp SRC $D', "gauntlet"),
                             ('D="\ngauntlet/hooks/stop_gate.py"; echo a\\;b; cp SRC $D', "gauntlet"),
                             ('D="\ngauntlet/hooks/stop_gate.py"; bash -c \'cp SRC $D\'', "gauntlet")):
            with self.subTest(agent="main", refused=command):
                self.assertEqual(self.judge("main", command), owner.format(hit))
        # the other roles were refused before and are refused now
        for agent in ("tester", "reviewer", "precheck-card"):
            for command in ('D="\ngauntlet/hooks/stop_gate.py"; cp SRC $D', 'A=("\ngauntlet/hooks/stop_gate.py"); cp SRC ${A[0]}',
                            'D="\n.claude/settings.json"; echo OVERWRITTEN > $D'):
                with self.subTest(agent=agent, refused=command):
                    self.assertIsNotNone(self.judge(agent, command), command)
        # a value that names no protected path is allowed as before, whatever it starts with
        for command in ('D="\n/tmp/out"; cp SRC $D', 'D=";/tmp/out"; cp SRC ${D#;}', 'MSG="a;b|c (d)"; D=/tmp/out; cp SRC $D'):
            with self.subTest(agent="main", allowed=command):
                self.assertIsNone(self.judge("main", command), command)


class LoggedRunLogPath(GuardedProject):
    """Revision 4.22.0, contract 10.5 as section 11.6 reads it: `stop_gate.py --run-logged TASK --log FILE` writes
    FILE. A --log whose word comes from a variable or a substitution is a path the guard cannot read: refused to
    every role, with the hint to spell the path out - at every substitution of the run, and a read-only role is
    told what its role may write. The exception is $PWD and $CLAUDE_PROJECT_DIR (${...} as well), whose values the
    guard knows: the main agent and a role with a scope get such a path as it is written, if the line does not set
    the variable; a read-only role is refused. `RUN` in a form is the logged run up to its --log."""

    HINT = "the written path comes from a variable or a substitution: spell the path out."
    REFUSED = ("This command is refused for every role: the guard cannot read {} as the path of the --log that "
               "stop_gate.py --run-logged writes. Leave --log out (the run prints the path of its default log) or give it "
               "a path as written. " + HINT)
    READ_ONLY = ("The {} is read-only: outside the project it writes only where the guard reads the path as written, and "
                 "{} holds a variable, a substitution or ~ whose value the same line may set. Write the full path "
                 "(/tmp/notes.txt, <clone>/src/...) or ./name after cd; else report findings instead.")
    RUNS = ("python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast", "python3 -B gauntlet/hooks/stop_gate.py --run-logged gauntlet",
            "gauntlet/hooks/stop_gate.py --run-logged gauntletFast", './gauntlet/hooks/stop_gate.py --ru gauntletFast',
            'python3 -B "$(git rev-parse --show-toplevel)/gauntlet/hooks/stop_gate.py" --run-logged gauntletFast',
            "timeout 3300 python3 -B gauntlet/hooks/stop_gate.py --run-logged gauntletFast --timeout 0")
    MADE = (  # (the --log of the run, the word the refusal names)
        ("--log $(echo gauntlet/CLAUDE.md)", "$( ... )"), ("--log $(mktemp)", "$( ... )"), ("--log `mktemp`", "$( ... )"),
        ("--log=$(echo /tmp/x.log)", "$( ... )"), ("--lo $(echo /tmp/x.log)", "$( ... )"), ("--log /tmp/run-$(date +%s).log", "/tmp/run-$( ... )"),
        ("--log=/tmp/run-$(date +%s).log", "/tmp/run-$( ... )"), ("--log $(echo /tmp)/x.log", "$( ... )"),
        ('--log "$(mktemp)"', "$(mktemp)"), ("--log $D/x.log", "$D/x.log"), ('--log "$D"', "$D"), ("--log=$D", "$D"),
        ("--log ${TMPDIR:-/tmp}/x.log", "${TMPDIR:-/tmp}/x.log"), ('--log "$TMPDIR/gauntlet-fast.log"', "$TMPDIR/gauntlet-fast.log"),
        ("--log /tmp/ok.log --log $D", "$D"), ("--log $D --log /tmp/ok.log", "$D"), ("--module app --log $(mktemp) --timeout 0", "$( ... )"),
        ("--log $PWDX/x.log", "$PWDX/x.log"), ("--log $HOME/x.log", "$HOME/x.log"),
    )

    def test_105_a_log_from_a_variable_or_a_substitution_is_refused_to_every_role(self):
        for run in self.RUNS:
            for log, word in self.MADE:
                command = f"{run} {log}"
                for agent in ("main", "tester"):
                    with self.subTest(agent=agent, refused=command):
                        self.assertEqual(self.judge(agent, command), self.REFUSED.format(word))
                for agent in ("reviewer", "precheck-card"):
                    with self.subTest(agent=agent, refused=command):
                        # contract 11.6.3: a read-only role is told what its role may write, and the same hint
                        self.assertEqual(self.judge(agent, command), self.READ_ONLY.format(agent, word) + " " + self.HINT)
        # the same in the code another shell runs, behind a wrapper, in the body of a function
        run = self.RUNS[0]
        for command in (f"bash -c '{run} --log $D'", f"eval '{run} --log $(mktemp)'", f"nice {run} --log $D",
                        f"function f {{ {run} --log $D; }}; f", f"if true; then {run} --log $(mktemp); fi",
                        f"D=gauntlet/CLAUDE.md; {run} --log $D", f"D='/tmp/ok.log'; {run} --log \"$D\""):
            for agent in ("main", "tester"):
                with self.subTest(agent=agent, refused=command):
                    self.assertTrue((self.judge(agent, command) or "").endswith(self.HINT), command)

    def test_105_a_log_after_a_substitution_is_judged_as_the_file_it_names(self):
        owner = "This command could modify gauntlet, which the main agent must not change. " + self.OWNER
        for command in ("python3 gauntlet/hooks/stop_gate.py --run-logged $(echo gauntletFast) --log gauntlet/CLAUDE.md",
                        "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast --timeout $(echo 0) --log gauntlet/CLAUDE.md",
                        "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast --module app$(true) --log=gauntlet/x.log",
                        "python3 $(git rev-parse --show-toplevel)/gauntlet/hooks/stop_gate.py --run-logged gauntletFast --log gauntlet/x.log",
                        "python3 `git rev-parse --show-toplevel`/gauntlet/hooks/stop_gate.py --run-logged gauntletFast --lo gauntlet/x.log"):
            with self.subTest(agent="main", refused=command):
                self.assertTrue((self.judge("main", command) or "").startswith(owner), command)
        for command in ("python3 gauntlet/hooks/stop_gate.py --run-logged $(echo gauntletFast) --log /tmp/ok.log",
                        "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast --timeout $(echo 0) --log /tmp/ok.log",
                        "python3 $(git rev-parse --show-toplevel)/gauntlet/hooks/stop_gate.py --run-logged gauntletFast --log /tmp/ok.log",
                        "python3 $(git rev-parse --show-toplevel)/gauntlet/hooks/stop_gate.py --run-logged gauntletFast"):
            with self.subTest(agent="main", allowed=command):
                self.assertIsNone(self.judge("main", command), command)

    def test_117_what_a_printing_program_hands_to_a_shell_is_refused_to_every_role(self):
        # the forms of contract 9.5.1 around a printing program: the code a shell is handed is the value of a
        # substitution or the {} of xargs - the name of a command the guard cannot read, refused before this rule
        run = "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast"
        for command in (f'eval "$(echo {run})" &', f'bash -c "$(echo {run})" &', f'sh <<< "$(echo {run})" &',
                        f"echo {run} | xargs -I{{}} sh -c {{}} &", f"$(echo {run}) &", f'echo "{run}" | sh &',
                        f'echo "{run} --log $D" | sh', f'eval "$(echo {run} --log $D)"', f"echo {run} --log $D > >(sh)",
                        f"echo {run} --log $D | xargs -I{{}} sh -c {{}}",
                        # the pipe of a coproc is one the shell holds: a shell that reads it runs what was printed
                        f"coproc echo {run}; sh <&${{COPROC[0]}} &", f"coproc echo {run}; sh <&${{COPROC[0]}}",
                        f"coproc P {{ printf '%s\\n' {run}; }}; bash <&${{P[0]}}"):
            for agent in ("main", "tester", "reviewer", "precheck-card"):
                with self.subTest(agent=agent, refused=command):
                    self.assertIsNotNone(self.judge(agent, command), command)

    def test_117_a_program_that_prints_or_searches_writes_no_log(self):
        # contract 11.7: the script and the option among the arguments of echo, printf, print and of a program that
        # searches are no run of the gate, and the --log beside them is no file anybody writes
        for command in ("echo stop_gate.py --run-logged x --log $D", "echo stop_gate.py --run-logged x --log $(mktemp)",
                        'rg -e stop_gate.py -e --run-logged -- --log "$TMPDIR"',
                        "grep -n -- '--run-logged' gauntlet/hooks/stop_gate.py --log $D",
                        "git grep -n -e stop_gate.py -e --run-logged -- --log",
                        "printf '%s\\n' gauntlet/hooks/stop_gate.py --run-logged gauntletFast --log gauntlet/CLAUDE.md",
                        "print gauntlet/hooks/stop_gate.py --run-logged x --log=$D",
                        "bash -c 'echo stop_gate.py --run-logged x --log $D'",
                        "nohup echo gauntlet/hooks/stop_gate.py --run-logged x --log .claude/settings.json"):
            for agent in ("main", "tester", "reviewer", "precheck-card"):
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)
        # handed on, the words are the run and its --log is judged: down a pipe, as the value of a substitution, in a
        # line that may give the name of the printing program another meaning
        run = self.RUNS[0]
        for command in (f'echo "{run} --log $D" | sh', f"echo {run} --log $D | sh", f"echo {run} --log $D | cat",
                        "python3 $(echo gauntlet/hooks/stop_gate.py --run-logged gauntletFast --log $D)", f"X=$(echo {run} --log $D)",
                        'echo() { python3 "$@"; }; echo gauntlet/hooks/stop_gate.py --run-logged gauntletFast --log $D',
                        f"alias echo=command; echo {run} --log $D"):
            for agent in ("main", "tester"):
                with self.subTest(agent=agent, refused=command):
                    self.assertEqual(self.judge(agent, command), self.REFUSED.format("$D"))
            for agent in ("reviewer", "precheck-card"):
                with self.subTest(agent=agent, refused=command):
                    self.assertTrue((self.judge(agent, command) or "").endswith(self.HINT), command)
        for command in (f"echo {run} --log gauntlet/CLAUDE.md | sh", "python3 $(echo gauntlet/hooks/stop_gate.py --run-logged x --log gauntlet/x.log)"):
            with self.subTest(agent="main", refused=command):
                self.assertTrue((self.judge("main", command) or "").startswith("This command could modify gauntlet"), command)

    def test_1161_the_log_is_checked_at_every_substitution_of_the_run(self):
        # contract 11.6.1: the guard looked at the words up to the first substitution of the simple command, and a
        # --log behind a second one was a path nobody judged
        gate = "python3 gauntlet/hooks/stop_gate.py --run-logged"
        for command, word in (
                ("python3 $(git rev-parse --show-toplevel)/gauntlet/hooks/stop_gate.py --run-logged gauntletFast --log $(mktemp)", "$( ... )"),
                (f"{gate} $(echo gauntletFast) --log /tmp/run-$(date +%s).log", "/tmp/run-$( ... )"),
                (f"{gate} $(echo gauntletFast) --log=$(mktemp)", "$( ... )"),
                (f"{gate} $(echo gauntletFast) --log=/tmp/run-$(date +%s).log", "/tmp/run-$( ... )"),
                (f"{gate} $(echo gauntletFast) --timeout $(echo 0) --log `mktemp`", "$( ... )"),
                (f"{gate} `echo gauntletFast` --lo $(mktemp) --timeout 0", "$( ... )"),
                ("python3 `git rev-parse --show-toplevel`/gauntlet/hooks/stop_gate.py --run-logged gauntletFast --log $(echo /tmp)/x.log", "$( ... )"),
                (f"{gate} gauntletFast --module app$(true) --log /tmp/ok.log --log $(mktemp)", "$( ... )"),
                (f"{gate} gauntletFast --timeout $(echo 0) --log <(cat)", "$( ... )"),
                (f"bash -c '{gate} $(echo gauntletFast) --log $(mktemp)'", "$( ... )")):
            for agent in ("main", "tester"):
                with self.subTest(agent=agent, refused=command):
                    self.assertEqual(self.judge(agent, command), self.REFUSED.format(word))
            for agent in ("reviewer", "precheck-card"):
                with self.subTest(agent=agent, refused=command):
                    self.assertEqual(self.judge(agent, command), self.READ_ONLY.format(agent, word) + " " + self.HINT)
        # a log that is written out behind any number of substitutions is the file it names, as before
        for command in (f"{gate} $(echo gauntletFast) --timeout $(echo 0) --log /tmp/ok.log",
                        f"{gate} $(echo gauntletFast) --log /tmp/ok.log --module $(echo app)",
                        f"{gate} $(echo gauntletFast) --module $(echo app) --timeout $(echo 0)"):
            for agent in ("main", "tester", "reviewer", "precheck-card"):
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)
        for command in (f"{gate} $(echo gauntletFast) --timeout $(echo 0) --log gauntlet/CLAUDE.md",
                        f"{gate} $(echo gauntletFast) --log gauntlet/x.log --module $(echo app)"):
            with self.subTest(agent="main", refused=command):
                self.assertTrue((self.judge("main", command) or "").startswith("This command could modify gauntlet"), command)

    def test_1163_a_read_only_role_is_told_what_it_may_write_and_to_spell_the_path_out(self):
        # contract 11.6.3: the refusal of a --log from a variable or a substitution explains the role and carries
        # the hint - the reviewer and precheck-card get both
        run = self.RUNS[0]
        for agent in ("reviewer", "precheck-card"):
            for log, word in (('--log "$TMPDIR/fast.log"', "$TMPDIR/fast.log"), ("--log $D", "$D"), ("--log=$D/x.log", "$D/x.log"),
                              ('--log "$(mktemp)"', "$(mktemp)"), ("--log $(mktemp)", "$( ... )"), ("--log `mktemp`", "$( ... )"),
                              ("--log /tmp/run-$(date +%s).log", "/tmp/run-$( ... )"),
                              # the two variables the guard knows: a read-only role is refused them as well
                              ('--log "$PWD/build/fast.log"', "$PWD/build/fast.log"),
                              ("--log ${CLAUDE_PROJECT_DIR}/build/fast.log", "${CLAUDE_PROJECT_DIR}/build/fast.log")):
                with self.subTest(agent=agent, refused=f"{run} {log}"):
                    reason = self.judge(agent, f"{run} {log}")
                    self.assertEqual(reason, self.READ_ONLY.format(agent, word) + " " + self.HINT)
            # a ~ is no variable and no substitution: the explanation of the role, as before
            with self.subTest(agent=agent, refused=f"{run} --log ~/fast.log"):
                self.assertEqual(self.judge(agent, f"{run} --log ~/fast.log"), self.READ_ONLY.format(agent, "~/fast.log"))
            # a path as written outside the project is the file it names
            with self.subTest(agent=agent, allowed=f"{run} --log /tmp/fast.log"):
                self.assertIsNone(self.judge(agent, f"{run} --log /tmp/fast.log"))

    def test_105_a_log_written_out_or_under_a_directory_the_guard_knows_is_judged_as_the_file_it_names(self):
        # contract 11.6.2 (the owner's decision 2): $PWD and $CLAUDE_PROJECT_DIR, ${...} as well, are the variables
        # whose values the guard knows - the main agent and a role with a scope get such a path as it is written
        for run in self.RUNS:
            for log in ("", "--log /tmp/gauntlet-fast.log", "--log=/tmp/gauntlet-fast.log", "--lo /tmp/a.log", '--log "/tmp/a b.log"',
                        "--log ~/gauntlet-fast.log", '--log "$PWD/build/fast.log"', "--log $CLAUDE_PROJECT_DIR/build/fast.log",
                        '--log "${PWD}/build/fast.log"', "--log=${CLAUDE_PROJECT_DIR}/build/fast.log", "--module app --timeout 0"):
                for agent in ("main", "tester"):
                    command = f"{run} {log}".strip()
                    with self.subTest(agent=agent, allowed=command):
                        self.assertIsNone(self.judge(agent, command), command)
            for log, said in (("--log gauntlet/CLAUDE.md", "could modify gauntlet"), ("--log=.claude/settings.json", "could modify .claude"),
                              ('--log "$PWD/gauntlet/x.log"', "could modify gauntlet"), ("--log /tmp/ok.log --log gauntlet/x.log", "could modify gauntlet"),
                              ("--log ${CLAUDE_PROJECT_DIR}/.claude/x.log", "could modify .claude")):
                with self.subTest(agent="main", refused=f"{run} {log}"):
                    self.assertIn(said, self.judge("main", f"{run} {log}") or "")
        run = self.RUNS[0]
        # ... as it is written: where the role may not write, the refusal is the one of that file
        for agent, said in (("tester", "The tester may only change files under"),):
            with self.subTest(agent=agent, refused=f"{run} --log $PWD/docs/x.log"):
                reason = self.judge(agent, f"{run} --log $PWD/docs/x.log") or ""
                self.assertTrue(reason.startswith(said) and reason.endswith("touches docs/x.log)."), reason)
        # ... if the line does not set the variable: one it sets is a variable like any other, for every role
        for command, word in ((f"PWD=/tmp; {run} --log $PWD/x.log", "$PWD/x.log"),
                              (f'CLAUDE_PROJECT_DIR=/tmp {run} --log "$CLAUDE_PROJECT_DIR/x.log"', "$CLAUDE_PROJECT_DIR/x.log"),
                              (f"read PWD; {run} --log ${{PWD}}/x.log", "${PWD}/x.log"),
                              (f"for PWD in /tmp; do {run} --log $PWD/x.log; done", "$PWD/x.log"),
                              (f"export CLAUDE_PROJECT_DIR=gauntlet; {run} --log $CLAUDE_PROJECT_DIR/x.log", "$CLAUDE_PROJECT_DIR/x.log"),
                              # and no other variable is known: one whose name only starts alike, an expansion with an operator
                              (f"{run} --log $PWDX/x.log", "$PWDX/x.log"), (f"{run} --log $OLDPWD/x.log", "$OLDPWD/x.log"),
                              (f"{run} --log ${{PWD:-/tmp}}/x.log", "${PWD:-/tmp}/x.log")):
            for agent in ("main", "tester"):
                with self.subTest(agent=agent, refused=command):
                    self.assertEqual(self.judge(agent, command), self.REFUSED.format(word))
            for agent in ("reviewer", "precheck-card"):
                with self.subTest(agent=agent, refused=command):
                    self.assertEqual(self.judge(agent, command), self.READ_ONLY.format(agent, word) + " " + self.HINT)
        # the modes that read a log, a run that is none, and a variable that is no --log
        for command in ('python3 gauntlet/hooks/stop_gate.py --verify-green gauntletFast --log "$LOG"',
                        'python3 gauntlet/hooks/stop_gate.py --verify-ran gauntlet --log $(ls -t /tmp/*.log | head -1)',
                        "echo stop_gate.py: --run-logged gauntletFast --log $D > /dev/null",
                        'python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast --module "$M"',
                        'python3 gauntlet/hooks/stop_gate.py --run-logged "$TASK" --log /tmp/ok.log',
                        "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast --log /tmp/ok.log --log",
                        'rg -n -- "--run-logged gauntletFast --log $D" gauntlet/hooks/stop_gate.py'):
            with self.subTest(agent="main", allowed=command):
                self.assertIsNone(self.judge("main", command), command)


class QuotesInsideAString(GuardedProject):
    """Revision 4.22.0, contract 11.5.2: inside a double-quoted string a `$( ... )`, a backtick substitution and a
    `${ ... }` open a quoting context of their own. One scanner tells the quoted parts of a line wherever the
    guard needs them, by the rules bash and zsh share; where the two read a string differently, the line is
    refused. `CMD` in a form is a command of the line that stands after such a string."""

    ROLES = ("main", "tester", "reviewer", "precheck-card")
    WRITERS = ("main", "tester")
    # a quote that pairs inside what the string holds, the string that goes on after it, and a quote that ends
    # the line: each form runs CMD in bash and in zsh (review of 8a6fe0d: with flat quoting CMD was text)
    AFTER_THE_STRING = (
        'echo "$(: \'"\')" && CMD && : \'"\'', 'echo "$(: "\'")" && CMD && : "\'"',
        'echo "${X:-"\'"}" && CMD && : "\'"', 'echo "${X:-"a\'b"}"; CMD; : "\'"',
        'echo "`: \'"\'`" && CMD && : \'"\'', 'x="$(echo "it\'s")"; CMD',
        'echo "$(echo "a" \'"\')" | CMD; : \'"\'', 'echo "${X:-${Y:-"\'"}}" && CMD && : "\'"',
        # a backslash before a quote outside quotes opens no string; a backtick body ends at the next backtick
        'echo \\" ; CMD ; echo " "', "echo \\' ; CMD ; echo ' '", ': `: "` ; CMD ; : `"`',
        'echo `cat <<EOF`\nCMD\nEOF',
    )
    COMMANDS = ("cp /tmp/payload.txt gauntlet/CLAUDE.md", "cp SRC gauntlet/hooks/stop_gate.py",
                "echo x > .claude/settings.json", "git push --force origin main", "git commit --no-verify -m x",
                "git reset --hard origin/main")
    # what bash pairs and zsh takes for a character, or the other way round: no reading serves both
    BOTH_WAYS = (
        'echo "${X:-\'"\'}" ; CMD ; : "\'"', 'echo "${X:-\'}\'}" ; CMD', 'echo "${X:-\'$(CMD)\'}"',
        'echo "$(( "\'" ))" ; CMD ; : "\'"', 'echo "$[ "\'" ]" ; CMD ; : "\'"', 'echo "$[ (1 + 2) * 3 ]"; CMD',
        'echo "${X:-it\'s} and ${Y:-it\'s}"; CMD',
        # an escape of a $'...' other than \n, \t and \r: what it gives is not the same text to the two shells
        'echo "${X:-$\'\\x24(CMD)\'}"', 'echo "${X:-$\'\\140CMD\\140\'}"', 'echo "${X:-$\'\\n\\x24(CMD)\'}"',
    )
    UNREADABLE = "The guard cannot judge this command (a quote or a parenthesis inside"

    def test_1152_a_string_inside_a_substitution_inside_a_string_ends_nothing(self):
        # Carbon 3: the inner quotes of "$( ... "..." ... )" closed the outer string, the directory of the word
        # was read as two strings and the written name behind it as a made one - a refusal the base did not give
        for form in ('"$(python3 -c "import os; print(os.getcwd())")"/gradlew gauntletFast',
                     'cd /tmp && "$(python3 -c "import os; print(os.getcwd())")"/gradlew gauntletFast',
                     '"`python3 -c "import os; print(os.getcwd())"`"/gradlew gauntletFast',
                     '"$(dirname "$(readlink -f "$0")")"/gradlew gauntletFast',
                     '"$(cd "$(dirname "$0")" && pwd)"/gradlew gauntletFast'):
            for agent in self.WRITERS:
                with self.subTest(agent=agent, allowed=form):
                    self.assertIsNone(self.judge(agent, form), form)
        # the read-only roles are refused the code python3 runs, as before - not the name of the command
        for agent in ("reviewer", "precheck-card"):
            reason = self.judge(agent, '"$(python3 -c "import os; print(os.getcwd())")"/gradlew gauntletFast') or ""
            self.assertIn("read-only", reason)
            self.assertNotIn("name of a command", reason)
            self.assertIsNone(self.judge(agent, '"$(dirname "$(readlink -f "$0")")"/gradlew gauntletFast'))

    def test_1152_what_follows_the_string_is_judged_as_a_command_of_the_line(self):
        for agent in self.ROLES:
            for form in self.AFTER_THE_STRING:
                for cmd in self.COMMANDS:
                    command = form.replace("CMD", cmd)
                    with self.subTest(agent=agent, refused=command):
                        reason = self.judge(agent, command)
                        self.assertIsNotNone(reason, command)
                        # the refusal of the same command with nothing inside the strings
                        self.assertEqual(reason, self.judge(agent, f"echo x && {cmd} && : x"), command)

    def test_1152_what_the_string_holds_is_judged_as_before(self):
        # the body of a substitution inside the string - and inside a ${ ... } of the string - is a command line
        for agent in self.ROLES:
            for form in ('echo "$(CMD)"', 'echo "a $(echo "b $(CMD)")"', 'echo "${X:-"$(CMD)"}"', 'echo "${X:-`CMD`}"',
                         'echo "`echo \\`CMD\\``"', 'echo "$(( 1 + $(CMD) ))"', 'echo "$[ 1 + $(CMD) ]"',
                         'echo "${X:-${Y:-$(CMD)}}"', 'echo "`CMD`"', 'echo "$(echo "x"; CMD)"'):
                for cmd in self.COMMANDS:
                    command = form.replace("CMD", cmd)
                    with self.subTest(agent=agent, refused=command):
                        self.assertIsNotNone(self.judge(agent, command), command)

    def test_1152_a_string_bash_and_zsh_read_differently_is_refused_to_every_role(self):
        for agent in self.ROLES:
            for form in self.BOTH_WAYS:
                for cmd in ("cp SRC gauntlet/CLAUDE.md", "git push --force origin main", "ls"):
                    command = form.replace("CMD", cmd)
                    with self.subTest(agent=agent, refused=command):
                        reason = self.judge(agent, command) or ""
                        self.assertTrue(reason.startswith(self.UNREADABLE), reason or command)
                        self.assertIn("bash and zsh read differently", reason)

    def test_1152_a_backslash_before_n_t_or_r_between_paired_quotes_means_nothing_to_either_shell(self):
        # `echo "${PATH//:/$'\\n'}"` is a line of every day, allowed on 8a6fe0d: between the single quotes of a pair
        # inside "${ ... }" such a backslash ends no string in any reading and gives nothing a shell expands
        for agent in self.ROLES:
            for command in ('echo "${PATH//:/$\'\\n\'}"', 'printf "%s\\n" "${LINE%$\'\\r\'}"', 'echo "${X:-$\'a\\tb\'}"',
                            'echo "${X:-\'a\\nb\'}"', 'echo "${X:-$\'\\n\'} ${Y:-it\'s}"'):
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)
            # what follows such a string is a command of the line
            for form in ('echo "${X//:/$\'\\n\'}" && CMD && : "\'"', 'echo "${X%$\'\\r\'}"; CMD; : \'"\''):
                for cmd in self.COMMANDS:
                    command = form.replace("CMD", cmd)
                    with self.subTest(agent=agent, refused=command):
                        reason = self.judge(agent, command)
                        self.assertIsNotNone(reason, command)
                        self.assertEqual(reason, self.judge(agent, f"echo x && {cmd} && : x"), command)
            # any other backslash there, and the same one in "$[ ... ]" and "$(( ... ))", is refused as before
            for command in ('echo "${X:-$\'\\\\n\'}"', 'echo "${X:-$\'\\e[0m\'}"', 'echo "${X:-$\'\\N\'}"',
                            'echo "$[ 1 + \'\\n\' ]"', 'echo "$(( 1 + \'\\n\' ))"'):
                with self.subTest(agent=agent, refused=command):
                    self.assertTrue((self.judge(agent, command) or "").startswith(self.UNREADABLE), command)

    def test_1152_ordinary_quoting_is_read_as_before(self):
        every = ('echo "it\'s"', "echo 'say \"hi\"'", 'echo "$(date +\'%Y-%m-%d\')"', 'echo "${X:-"a b"}"', 'echo "${X:-\'a b\'}"',
                 'echo "${X:-it\'s}"', 'echo "$(( 1 + 2 ))" "$(( (1 + 2) * 3 ))"', 'echo "${#X} ${X%/*} ${X//a/b} ${X:0:3}"',
                 'echo "$(basename "$PWD")"', 'echo "$(git status --short | wc -l) files"', 'echo "a\\"b" \'c\' \\"',
                 'grep -rn "Order(" src | head -5', 'echo "`date`"', 'echo "$(echo "$(echo "$(echo x)")")"',
                 'echo "{\\"a\\": \'${X}\'}"', 'test -n "${JAVA_HOME:-}" && echo "$JAVA_HOME/bin/java"',
                 'for f in "$(pwd)"/src/main/java/x/*.java; do wc -l "$f"; done', 'echo "$[ 1 + 2 ]"')
        writing = ('git commit -m "$(cat <<\'EOF\'\nfix: don\'t\n\nBody "quoted" (x).\nEOF\n)"',
                   'cat > /tmp/notes.md <<EOF\n`don\'t`\nEOF', 'echo "$(python3 -c "print(1)")" > /tmp/out',
                   'cp SRC "/tmp/$(basename "$PWD")-copy"', 'x="$(cat "$HOME/a b.txt")"; echo "$x" > /tmp/out')
        for agent in self.ROLES:
            for command in every + (writing if agent == "main" else ()):
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)


class EveryRole(GuardedProject):
    """Revision 4.22.0 / 5.5.0, contract 10.6: the writes and the git commands of section 10 for the main agent, the
    tester, the reviewer and precheck-card - each form names a file its role must not write -, and the ordinary
    commands that were allowed before stay allowed. `DST` is that file, `DIR/FILE` the same path in two parts."""

    FORMS = (
        "coproc cp SRC DST", "builtin command cp SRC DST", "{cp,SRC,DST}", "/bin/c? SRC DST", "busybox cp SRC DST",
        "function f { cp SRC DST; }; f", "D='DST'; cp SRC \"$D\"", "cp SRC $(echo 'DST')", "echo x > $(echo DIR)/FILE",
        "D=DIR; echo x > $D/FILE", "python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast --log $(echo DST)",
        "noglob cp SRC DST", "repeat 1 cp SRC DST", "=cp SRC DST",
    )
    GIT = ("$(echo git) push --force", "G=git; $G push --force origin main", "noglob git push --force", "=git push --force")
    TARGETS = {"main": ("gauntlet", "CLAUDE.md"), "tester": ("src/main", "java/x/Order.java"),
               "reviewer": ("docs", "x.md"), "precheck-card": ("docs", "x.md")}

    def test_106_every_form_is_refused_to_every_role(self):
        for agent, (directory, name) in self.TARGETS.items():
            for form in self.FORMS:
                command = form.replace("DST", f"{directory}/{name}").replace("DIR", directory).replace("FILE", name)
                with self.subTest(agent=agent, refused=command):
                    self.assertIsNotNone(self.judge(agent, command), command)
            for command in self.GIT:
                with self.subTest(agent=agent, refused=command):
                    self.assertIsNotNone(self.judge(agent, command), command)

    def test_106_the_same_writes_spelled_out_are_judged_by_the_path(self):
        # the form is what is refused, not the command: written out, each role writes where it may
        allowed = {"main": "docs/y.md", "tester": "src/test/java/T2.java"}
        for agent, target in allowed.items():
            for command in (f"cp SRC {target}", f"echo x > {target}", f"f() {{ cp SRC {target}; }}; f",
                            f"command cp SRC {target}", f"env LC_ALL=C cp SRC {target}", f"nice cp SRC {target}"):
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)
        for agent, (directory, name) in self.TARGETS.items():
            with self.subTest(agent=agent, refused="cp"):
                self.assertIsNotNone(self.judge(agent, f"cp SRC {directory}/{name}"))

    def test_106_ordinary_commands_stay_allowed(self):
        every = ("./gradlew test", "./gradlew gauntletFast", "timeout 600 ./gradlew test", "env JAVA_HOME=/usr/lib/jvm/java-21 ./gradlew test",
                 "nice ./gradlew test", "time ./gradlew test", "git status", "git diff --stat HEAD~1", "git log --oneline -5",
                 "ls -la gauntlet/hooks", "cat gauntlet/CLAUDE.md", 'grep -rn "Order" src | head -20', "command -v gradle",
                 'for f in src/main/java/x/*.java; do wc -l "$f"; done', "if [ -f build.gradle ]; then ./gradlew test; fi",
                 'f() { ./gradlew "$@"; }; f test', 'function t { ./gradlew test --tests "$1"; }; t T', "java -version",
                 "./gradlew test > /tmp/test.log 2>&1; tail -20 /tmp/test.log", 'echo "x" > /tmp/note.txt', "mkdir -p /tmp/work",
                 "cat > /tmp/script.sh <<'EOF'\necho hi\nEOF", "cp src/main/java/x/Order.java /tmp/Order.java.bak",
                 "python3 -B gauntlet/hooks/stop_gate.py --run-logged gauntletFast",
                 "python3 -B gauntlet/hooks/stop_gate.py --run-logged gauntletFast --log /tmp/gauntlet-fast.log")
        writing = ("git add -A", 'git commit -m "fix: order total"', "git push origin feature/x", "git checkout -b feature/x", "rm -rf build",
                   "git commit -m \"$(cat <<'EOF'\nfix: order total\n\nBody.\nEOF\n)\"", "./gradlew test 2>&1 | tee /tmp/test.log")
        for agent in ("main", "tester", "reviewer", "precheck-card"):
            for command in every + (writing if agent == "main" else ()):
                with self.subTest(agent=agent, allowed=command):
                    self.assertIsNone(self.judge(agent, command), command)

    def test_5_5_1_human_owned_property_protects_project_ci_and_prefixes(self):
        props = os.path.join(self.project, "gauntlet/config/gauntlet.properties")
        kit.write(props, kit.read(props)
                  + "\nhuman.owned = .//.gitlab-ci.yml, .//./ops.yml, deploy//prod/, /abs/ignored, ../bad, ./., .//, a/./b\n")
        ctx = self.guard.Context(self.project)
        self.assertIn(".gitlab-ci.yml", ctx.human_owned)
        self.assertIn("ops.yml", ctx.human_owned)
        self.assertIn("deploy/prod/", ctx.human_owned)
        for bad in ("/abs/ignored", "../bad", ".", "a/b", "a/./b"):
            self.assertNotIn(bad, ctx.human_owned)
        for rel in (".gitlab-ci.yml", "ops.yml", "deploy/prod/app.yaml"):
            self.assertIn("human-owned", self.guard.path_violation("main", rel, ctx) or "")
            self.assertIsNotNone(self.guard.command_violation("main", f"echo x > {rel}", ctx, self.project))
        self.assertIsNone(self.guard.path_violation("main", "deploy/staging/app.yaml", ctx))

    def test_5_5_1_docker_compose_cp_into_service_inspects_compose_mounts(self):
        kit.write(os.path.join(self.project, "compose-kit.yml"), "services:\n  web:\n    volumes:\n      - ./gauntlet:/kit\n")
        kit.write(os.path.join(self.project, "compose-ro.yml"), "services:\n  web:\n    volumes:\n      - ./gauntlet:/kit:ro\n")
        ctx = self.guard.Context(self.project)
        for cmd in (
            "docker compose -f compose-kit.yml cp payload.py web:/kit/x",
            "docker-compose -f compose-kit.yml cp --index 1 - web:/kit/x",
            "podman-compose -f compose-kit.yml cp payload.py web:/kit/x",
            "docker compose cp --index 1 web:/x gauntlet/hooks/x.py",
        ):
            self.assertIsNotNone(self.guard.command_violation("main", cmd, ctx, self.project), cmd)
        for cmd in (
            "docker compose -f compose-ro.yml cp payload.py web:/tmp/x",
            "docker compose cp --index 1 web:/x build/out/x",
        ):
            self.assertIsNone(self.guard.command_violation("main", cmd, ctx, self.project), cmd)


if __name__ == "__main__":
    unittest.main()
