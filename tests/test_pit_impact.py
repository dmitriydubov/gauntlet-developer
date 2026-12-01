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

    def compile_sources(self, label, sources, extra_flags=()):
        work = tempfile.mkdtemp(prefix=label + "-", dir=self.tmp.name)
        src_dir = os.path.join(work, "src")
        cls_dir = os.path.join(work, "cls")
        os.makedirs(cls_dir, exist_ok=True)
        paths = []
        for rel, body in sources.items():
            paths.append(kit.write(os.path.join(src_dir, PKG_DIR + rel), body))
        r = subprocess.run(
            ["javac", "-g", "-encoding", "UTF-8", "-nowarn", *extra_flags, "-d", cls_dir, *sorted(paths)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=kit.java_env(),
        )
        self.assertEqual(r.returncode, 0, f"javac {label} failed:\n{r.stdout}")
        return cls_dir

    def run_impact(self, base_sources, head_sources, extra_flags=()):
        base_cls = self.compile_sources("base", base_sources, extra_flags=extra_flags)
        head_cls = self.compile_sources("head", head_sources, extra_flags=extra_flags)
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

    def test_mutable_reference_field_atomic_integer_and_array_invalidate_reader_while_immutable_value_types_stay_narrow(self):
        atomic_v1 = (
            f"package {PKG};\nimport java.util.concurrent.atomic.AtomicInteger;\n"
            "public class AtomicCounter {\n"
            "    private final AtomicInteger count = new AtomicInteger();\n"
            "    public int increment() { return count.addAndGet(1); }\n"
            "    public int value() { return count.get() + 1; }\n"
            "}\n"
        )
        atomic_v2 = atomic_v1.replace("count.addAndGet(1)", "count.addAndGet(2)")

        array_v1 = (
            f"package {PKG};\npublic class SlotBuffer {{\n"
            "    private final int[] slots = new int[4];\n"
            "    public void put(int i, int v) { slots[i] = v; }\n"
            "    public int get(int i) { return slots[i] + 1; }\n"
            "}\n"
        )
        array_v2 = array_v1.replace("slots[i] = v;", "slots[i] = v * 2;")

        immutable_v1 = (
            f"package {PKG};\nimport java.math.BigDecimal;\n"
            "public class Formatter {\n"
            "    private final String prefix = \"INV-\";\n"
            "    private final BigDecimal tax = BigDecimal.ONE;\n"
            "    public String label(String id) { return prefix.concat(id); }\n"
            "    public String shout(String id) { return prefix.concat(id.toUpperCase()); }\n"
            "    public BigDecimal withTax(BigDecimal p) { return p.add(tax); }\n"
            "    public BigDecimal doubleTax(BigDecimal p) { return p.add(tax).add(tax); }\n"
            "}\n"
        )
        immutable_v2 = (immutable_v1
                        .replace("id.toUpperCase()", "id.toLowerCase()")
                        .replace("p.add(tax).add(tax)", "p.add(tax).multiply(BigDecimal.TEN)"))

        unchanged = self.run_impact(
            {"AtomicCounter.java": atomic_v1, "SlotBuffer.java": array_v1, "Formatter.java": immutable_v1},
            {"AtomicCounter.java": atomic_v2, "SlotBuffer.java": array_v2, "Formatter.java": immutable_v2},
        )
        self.assertNotIn(f"{PKG_DIR}AtomicCounter\tincrement\t()I", unchanged)
        self.assertNotIn(f"{PKG_DIR}AtomicCounter\tvalue\t()I", unchanged)
        self.assertNotIn(f"{PKG_DIR}SlotBuffer\tput\t(II)V", unchanged)
        self.assertNotIn(f"{PKG_DIR}SlotBuffer\tget\t(I)I", unchanged)
        self.assertIn(f"{PKG_DIR}Formatter\tlabel\t(Ljava/lang/String;)Ljava/lang/String;", unchanged)
        self.assertNotIn(f"{PKG_DIR}Formatter\tshout\t(Ljava/lang/String;)Ljava/lang/String;", unchanged)
        self.assertIn(f"{PKG_DIR}Formatter\twithTax\t(Ljava/math/BigDecimal;)Ljava/math/BigDecimal;", unchanged)
        self.assertNotIn(f"{PKG_DIR}Formatter\tdoubleTax\t(Ljava/math/BigDecimal;)Ljava/math/BigDecimal;", unchanged)

    def test_method_parameters_rename_with_dash_parameters_invalidates_method(self):
        v1 = (
            f"package {PKG};\npublic class ApiHandler {{\n"
            "    public int handle(int orderId) { return orderId + 1; }\n"
            "    public int stable(int count) { return count * 2; }\n"
            "}\n"
        )
        v2 = v1.replace("int orderId) { return orderId + 1;", "int invoiceId) { return invoiceId + 1;")
        unchanged = self.run_impact({"ApiHandler.java": v1}, {"ApiHandler.java": v2}, extra_flags=("-parameters",))
        self.assertNotIn(f"{PKG_DIR}ApiHandler\thandle\t(I)I", unchanged)
        self.assertIn(f"{PKG_DIR}ApiHandler\tstable\t(I)I", unchanged)

    def test_mutation_through_mutable_field_getter_invalidates_reader_both_intra_and_cross_class(self):
        # 1. Intra-class getter returning int[] mutated via *ASTORE in another method
        cell_v1 = (
            f"package {PKG};\npublic class CellBox {{\n"
            "    private final int[] cells = new int[1];\n"
            "    int[] storage() { return cells; }\n"
            "    public void put(int n) { storage()[0] = n; }\n"
            "    public int value() { return cells[0] > 0 ? 1 : 0; }\n"
            "}\n"
        )
        cell_v2 = cell_v1.replace("storage()[0] = n;", "storage()[0] = n - 1;")

        # 2. Cross-class getter returning List<String> mutated via external .add(),
        #    while primitive/String getters (size() -> I, code() -> String) do NOT expose mutable refs
        order = (
            f"package {PKG};\nimport java.util.*;\npublic class OrderBag {{\n"
            "    private final List<String> items = new ArrayList<>();\n"
            "    private final String id = \"ORD-1\";\n"
            "    public List<String> getItems() { return items; }\n"
            "    public int size() { return items.size(); }\n"
            "    public String code() { return id; }\n"
            "    public int count() { return items.size() > 0 ? 1 : 0; }\n"
            "    public int idLen() { return id.length(); }\n"
            "}\n"
        )
        mutator_v1 = (
            f"package {PKG};\npublic class OrderMutator {{\n"
            "    public void append(OrderBag bag, String x) { bag.getItems().add(x); }\n"
            "}\n"
        )
        mutator_v2 = mutator_v1.replace("bag.getItems().add(x);", "bag.getItems().add(x + \"!\");")

        reader_v1 = (
            f"package {PKG};\npublic class OrderReporter {{\n"
            "    public String formatCode(OrderBag bag) { return bag.code().toUpperCase(); }\n"
            "    public int doubledSize(OrderBag bag) { return bag.size() * 2; }\n"
            "}\n"
        )
        reader_v2 = reader_v1.replace("bag.code().toUpperCase()", "bag.code().toLowerCase()")

        unchanged = self.run_impact(
            {"CellBox.java": cell_v1, "OrderBag.java": order, "OrderMutator.java": mutator_v1, "OrderReporter.java": reader_v1},
            {"CellBox.java": cell_v2, "OrderBag.java": order, "OrderMutator.java": mutator_v2, "OrderReporter.java": reader_v2},
        )
        self.assertNotIn(f"{PKG_DIR}CellBox\tput\t(I)V", unchanged)
        self.assertNotIn(f"{PKG_DIR}CellBox\tvalue\t()I", unchanged)
        self.assertNotIn(f"{PKG_DIR}OrderBag\tcount\t()I", unchanged)
        self.assertIn(f"{PKG_DIR}OrderBag\tidLen\t()I", unchanged)

        # Verify that changing only a caller of primitive/String getters does NOT invalidate OrderBag#count
        unchanged_ro = self.run_impact(
            {"OrderBag.java": order, "OrderReporter.java": reader_v1},
            {"OrderBag.java": order, "OrderReporter.java": reader_v1.replace("bag.size() * 2", "bag.size() * 3")},
        )
        self.assertIn(f"{PKG_DIR}OrderBag\tcount\t()I", unchanged_ro)
        self.assertIn(f"{PKG_DIR}OrderBag\tidLen\t()I", unchanged_ro)

    def test_hybrid_mutating_getter_and_field_writer_wrapper_invalidate_readers(self):
        # 1. Hybrid mutating getter: setAndGet(int) both stores into cells[0] and returns cells
        hybrid_v1 = (
            f"package {PKG};\npublic class HybridCell {{\n"
            "    private final int[] cells = new int[1];\n"
            "    private int[] setAndGet(int n) { cells[0] = n; return cells; }\n"
            "    public void put(int n) { setAndGet(n); }\n"
            "    public int value() { return cells[0] > 0 ? 1 : 0; }\n"
            "}\n"
        )
        hybrid_v2 = hybrid_v1.replace("setAndGet(n);", "setAndGet(n - 1);")

        # 2. Wrapper around a private direct field writer: put(n) -> set(n - 1) -> this.x = n
        wrap_v1 = (
            f"package {PKG};\npublic class WrappedCounter {{\n"
            "    private int x;\n"
            "    private void set(int n) { this.x = n; }\n"
            "    public void put(int n) { set(n); }\n"
            "    public int value() { return this.x > 0 ? 1 : 0; }\n"
            "}\n"
        )
        wrap_v2 = wrap_v1.replace("set(n);", "set(n - 1);")

        unchanged = self.run_impact(
            {"HybridCell.java": hybrid_v1, "WrappedCounter.java": wrap_v1},
            {"HybridCell.java": hybrid_v2, "WrappedCounter.java": wrap_v2},
        )
        self.assertNotIn(f"{PKG_DIR}HybridCell\tput\t(I)V", unchanged)
        self.assertNotIn(f"{PKG_DIR}HybridCell\tvalue\t()I", unchanged)
        self.assertNotIn(f"{PKG_DIR}WrappedCounter\tput\t(I)V", unchanged)
        self.assertNotIn(f"{PKG_DIR}WrappedCounter\tvalue\t()I", unchanged)

    def test_caller_modification_and_deletion_invalidate_callee_and_reflection_invalidates_caller(self):
        calc_v1 = (
            f"package {PKG};\npublic class Calculator {{\n"
            "    public static int addOne(int x) { return x + 1; }\n"
            "    public static int sum(int a, int b) { return a + b; }\n"
            "    public static int stable(int x) { return x * 3; }\n"
            "    public static int value() { return 1; }\n"
            "}\n"
        )
        caller_v1 = (
            f"package {PKG};\npublic class Caller {{\n"
            "    public int total(int x) { return Calculator.addOne(x) * 2; }\n"
            "    public int price(int a, int b) { return Calculator.sum(a, b); }\n"
            "}\n"
        )
        caller_v2 = (
            f"package {PKG};\npublic class Caller {{\n"
            "    public int total(int x) { return Math.max(2, Calculator.addOne(x)); }\n"
            "}\n"
        )
        unchanged_caller = self.run_impact(
            {"Calculator.java": calc_v1, "Caller.java": caller_v1},
            {"Calculator.java": calc_v1, "Caller.java": caller_v2},
        )
        self.assertNotIn(f"{PKG_DIR}Caller\ttotal\t(I)I", unchanged_caller)
        self.assertNotIn(f"{PKG_DIR}Calculator\taddOne\t(I)I", unchanged_caller)
        self.assertNotIn(f"{PKG_DIR}Calculator\tsum\t(II)I", unchanged_caller)
        self.assertIn(f"{PKG_DIR}Calculator\tstable\t(I)I", unchanged_caller)

        refl = (
            f"package {PKG};\npublic class Reflector {{\n"
            "    public int checked() throws Exception {\n"
            "        return (Integer) Calculator.class.getMethod(\"value\").invoke(null);\n"
            "    }\n"
            "    public int plain(int x) { return x - 1; }\n"
            "}\n"
        )
        calc_v2 = calc_v1.replace("value() { return 1; }", "value() { return 2; }")
        unchanged_refl = self.run_impact(
            {"Calculator.java": calc_v1, "Reflector.java": refl},
            {"Calculator.java": calc_v2, "Reflector.java": refl},
        )
        self.assertNotIn(f"{PKG_DIR}Reflector\tchecked\t()I", unchanged_refl)
        self.assertIn(f"{PKG_DIR}Reflector\tplain\t(I)I", unchanged_refl)

        # Constructor modification across top-level classes in the same source file invalidates callee
        pair_v1 = (
            f"package {PKG};\n"
            "public class PairHolder {\n"
            "    public final int value;\n"
            "    public PairHolder(int x) { this.value = PairMath.addOne(x); }\n"
            "}\n"
            "class PairMath {\n"
            "    static int addOne(int x) { return x + 1; }\n"
            "    static int untouched(int x) { return x * 5; }\n"
            "}\n"
        )
        pair_v2 = pair_v1.replace("PairMath.addOne(x);", "Math.max(2, PairMath.addOne(x));")
        unchanged_ctor = self.run_impact({"PairHolder.java": pair_v1}, {"PairHolder.java": pair_v2})
        self.assertNotIn(f"{PKG_DIR}PairMath\taddOne\t(I)I", unchanged_ctor)
        self.assertIn(f"{PKG_DIR}PairMath\tuntouched\t(I)I", unchanged_ctor)

        # Field-coupled reader modification (isPositive: count > 0 -> count != 0) invalidates writer (add)
        fc_v1 = (
            f"package {PKG};\npublic class FieldCounter {{\n"
            "    private int count;\n"
            "    public void add(int n) { count += n; }\n"
            "    public boolean isPositive() { return count > 0; }\n"
            "    public int unrelated(int x) { return x + 7; }\n"
            "}\n"
        )
        fc_v2 = fc_v1.replace("count > 0", "count != 0")
        unchanged_fc = self.run_impact({"FieldCounter.java": fc_v1}, {"FieldCounter.java": fc_v2})
        self.assertNotIn(f"{PKG_DIR}FieldCounter\tisPositive\t()Z", unchanged_fc)
        self.assertNotIn(f"{PKG_DIR}FieldCounter\tadd\t(I)V", unchanged_fc)
        self.assertIn(f"{PKG_DIR}FieldCounter\tunrelated\t(I)I", unchanged_fc)


if __name__ == "__main__":
    unittest.main()
