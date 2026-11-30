"""Fast bytecode unit tests for gauntlet/tools/pit/PitImpact.java."""
import os
import subprocess
import tempfile
import unittest

import kit

PKG = "com.example.impact"
PKG_DIR = "com/example/impact/"


class PitImpactTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def compile_sources(self, label, sources):
        src_dir = os.path.join(self.tmp.name, label + "-src")
        cls_dir = os.path.join(self.tmp.name, label + "-cls")
        os.makedirs(cls_dir, exist_ok=True)
        paths = []
        for rel, body in sources.items():
            paths.append(kit.write(os.path.join(src_dir, PKG_DIR + rel), body))
        r = subprocess.run(
            ["javac", "-g", "-encoding", "UTF-8", "-nowarn", "-d", cls_dir, *sorted(paths)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=kit.java_env(),
        )
        self.assertEqual(r.returncode, 0, f"javac {label} failed:\n{r.stdout}")
        return cls_dir

    def run_impact(self, base_sources, head_sources):
        base_cls = self.compile_sources("base", base_sources)
        head_cls = self.compile_sources("head", head_sources)
        out_tsv = os.path.join(self.tmp.name, "unchanged.tsv")
        r = kit.tool(
            "gauntlet.tools.pit.PitImpact",
            "--base-classes", base_cls,
            "--head-classes", head_cls,
            "--base-package", PKG,
            "--out", out_tsv,
        )
        self.assertEqual(r.code, 0, r)
        return set(line for line in kit.read(out_tsv).splitlines() if line.strip())

    def test_mutable_field_writer_change_invalidates_reader_while_final_field_keeps_narrowing(self):
        counter_v1 = (
            f"package {PKG};\npublic class Counter {{\n"
            "    private int value;\n"
            "    public void set(int x) { this.value = x; }\n"
            "    public boolean positive() { return this.value > 0; }\n"
            "}\n"
        )
        counter_v2 = counter_v1.replace("this.value = x;", "this.value = x * 2 - 1;")
        svc_v1 = (
            f"package {PKG};\npublic class PriceService {{\n"
            "    private final int factor;\n"
            "    public PriceService() { this.factor = 2; }\n"
            "    public int place(int x) { return x > 0 ? x * this.factor : 0; }\n"
            "    public int cancel(int x) { return x > 0 ? x - 1 : 0; }\n"
            "}\n"
        )
        svc_v2 = svc_v1.replace("x - 1", "x - 2")

        unchanged = self.run_impact(
            {"Counter.java": counter_v1, "PriceService.java": svc_v1},
            {"Counter.java": counter_v2, "PriceService.java": svc_v2},
        )
        self.assertNotIn(f"{PKG_DIR}Counter\tpositive\t()Z", unchanged)
        self.assertNotIn(f"{PKG_DIR}Counter\tset\t(I)V", unchanged)
        self.assertIn(f"{PKG_DIR}PriceService\tplace\t(I)I", unchanged)
        self.assertNotIn(f"{PKG_DIR}PriceService\tcancel\t(I)I", unchanged)

    def test_external_comparator_callback_change_invalidates_caller(self):
        sorter_v1 = (
            f"package {PKG};\nimport java.util.*;\n"
            "public class Sorter implements Comparator<Integer> {\n"
            "    @Override public int compare(Integer a, Integer b) { return Integer.compare(a, b); }\n"
            "    public List<Integer> sorted(List<Integer> xs) {\n"
            "        List<Integer> c = new ArrayList<>(xs); c.sort(this); return c;\n"
            "    }\n"
            "}\n"
        )
        sorter_v2 = sorter_v1.replace("Integer.compare(a, b)", "Integer.compare(b, a)")
        unchanged = self.run_impact({"Sorter.java": sorter_v1}, {"Sorter.java": sorter_v2})
        self.assertNotIn(f"{PKG_DIR}Sorter\tsorted\t(Ljava/util/List;)Ljava/util/List;", unchanged)
    def test_erased_generic_comparable_item_change_invalidates_collections_sort_caller(self):
        item_v1 = (
            f"package {PKG};\npublic class Item implements Comparable<Item> {{\n"
            "    final int rank;\n"
            "    public Item(int rank) { this.rank = rank; }\n"
            "    @Override public int compareTo(Item o) { return Integer.compare(this.rank, o.rank); }\n"
            "}\n"
        )
        item_v2 = item_v1.replace("Integer.compare(this.rank, o.rank)", "Integer.compare(o.rank, this.rank)")
        sorter = (
            f"package {PKG};\nimport java.util.*;\npublic class ItemSorter {{\n"
            "    public void sortAll(List<Item> items) { Collections.sort(items); }\n"
            "}\n"
        )
        unchanged = self.run_impact(
            {"Item.java": item_v1, "ItemSorter.java": sorter},
            {"Item.java": item_v2, "ItemSorter.java": sorter},
        )
        self.assertNotIn(f"{PKG_DIR}ItemSorter\tsortAll\t(Ljava/util/List;)V", unchanged)

    def test_superclass_implementation_of_interface_method_invalidates_interface_caller(self):
        policy = f"package {PKG};\npublic interface Policy {{ int calc(); }}\n"
        base_v1 = f"package {PKG};\npublic abstract class AbstractBase {{ public int calc() {{ return 1; }} }}\n"
        base_v2 = base_v1.replace("return 1;", "return 2;")
        impl = f"package {PKG};\npublic class Impl extends AbstractBase implements Policy {{}}\n"
        caller = f"package {PKG};\npublic class Caller {{ public int run(Policy p) {{ return p.calc(); }} }}\n"
        unchanged = self.run_impact(
            {"Policy.java": policy, "AbstractBase.java": base_v1, "Impl.java": impl, "Caller.java": caller},
            {"Policy.java": policy, "AbstractBase.java": base_v2, "Impl.java": impl, "Caller.java": caller},
        )
        self.assertNotIn(f"{PKG_DIR}Caller\trun\t(L{PKG_DIR}Policy;)I", unchanged)

    def test_diamond_default_method_change_invalidates_implementor_caller(self):
        i1 = f"package {PKG};\npublic interface I1 {{ int f(); }}\n"
        i2_v1 = f"package {PKG};\npublic interface I2 extends I1 {{ @Override default int f() {{ return 1; }} }}\n"
        i2_v2 = i2_v1.replace("return 1;", "return 2;")
        c = f"package {PKG};\npublic class C implements I1, I2 {{ public int callSelf() {{ return f(); }} }}\n"
        unchanged = self.run_impact(
            {"I1.java": i1, "I2.java": i2_v1, "C.java": c},
            {"I1.java": i1, "I2.java": i2_v2, "C.java": c},
        )
        self.assertNotIn(f"{PKG_DIR}C\tcallSelf\t()I", unchanged)

    def test_type_use_annotation_change_invalidates_method_while_line_shift_does_not(self):
        ann = (
            f"package {PKG};\nimport java.lang.annotation.*;\n"
            "@Retention(RetentionPolicy.RUNTIME)\n@Target(ElementType.TYPE_USE)\n"
            "public @interface NonBlank {}\n"
        )
        v1 = (
            f"package {PKG};\npublic class Checker {{\n"
            "    public int check(String s) { return s.length(); }\n"
            "    public int stable(int x) { return x + 1; }\n"
            "}\n"
        )
        v2 = (
            f"package {PKG};\npublic class Checker {{\n\n\n"
            "    public int check(@NonBlank String s) { return s.length(); }\n"
            "    public int stable(int x) { return x + 1; }\n"
            "}\n"
        )
        unchanged = self.run_impact(
            {"NonBlank.java": ann, "Checker.java": v1},
            {"NonBlank.java": ann, "Checker.java": v2},
        )
        self.assertNotIn(f"{PKG_DIR}Checker\tcheck\t(Ljava/lang/String;)I", unchanged)
        self.assertIn(f"{PKG_DIR}Checker\tstable\t(I)I", unchanged)


if __name__ == "__main__":
    unittest.main()
