"""Environment resource sizing (gauntlet/hooks/host_sizing.py), local host profile outside git, guard protection,
SessionStart status field, and -Pgauntlet.pitThreads / verified-features cache stability."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import kit

GiB = 1024 ** 3


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = saved
    return mod


def host_sizing_mod():
    path = os.path.join(kit.kit(), "gauntlet", "hooks", "host_sizing.py")
    assert os.path.isfile(path), f"missing {path}"
    return load_module("host_sizing", path)


def guard_mod():
    path = os.path.join(kit.kit(), "gauntlet", "hooks", "guard.py")
    return load_module("guard_under_test", path)


def git(cwd, *args):
    r = kit.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args], cwd=cwd)
    assert r.code == 0, f"git {' '.join(args)}: {r.out}"
    return r.out.strip()


class HostSizingFormulas(unittest.TestCase):

    def test_cloud_container_2vcpu_4gib_cgroup_v2_on_64_core_node_uses_cgroup_ceiling(self):
        hs = host_sizing_mod()
        with tempfile.TemporaryDirectory() as tmp:
            cg = os.path.join(tmp, "cgroup")
            # Parent pod slice sets 2 vCPU / 4 GiB, leaf container slice says "max" -> hierarchy walk must catch parent!
            kit.write(os.path.join(cg, "kubepods.slice", "cpu.max"), "200000 100000\n")
            kit.write(os.path.join(cg, "kubepods.slice", "memory.max"), f"{4 * GiB}\n")
            kit.write(os.path.join(cg, "kubepods.slice", "memory.current"), f"{int(1.2 * GiB)}\n")
            kit.write(os.path.join(cg, "kubepods.slice", "cri-123.scope", "cpu.max"), "max 100000\n")
            kit.write(os.path.join(cg, "kubepods.slice", "cri-123.scope", "memory.max"), "max\n")
            self_cg = os.path.join(tmp, "self-cgroup")
            kit.write(self_cg, "0::/kubepods.slice/cri-123.scope\n")
            meminfo = os.path.join(tmp, "meminfo")
            kit.write(meminfo, f"MemTotal: {256 * 1024 * 1024} kB\nMemAvailable: {220 * 1024 * 1024} kB\n")

            probe = hs.probe_environment(
                platform_name="linux",
                os_cpus=64,
                affinity_cpus=64,
                proc_meminfo_path=meminfo,
                proc_self_cgroup_path=self_cg,
                cgroup_root=cg,
                docker_probe={"available": True, "cpus": 64, "mem_bytes": 256 * GiB,
                              "cgroup_driver": "none", "os_name": "Ubuntu 24.04"},
                env={},
            )
            res = hs.recommend(probe, max_heap_str="2g", project_props={"pit.threads": "4"}, host_props={})
            self.assertEqual(res["host"]["kind"], "container")
            self.assertEqual(res["host"]["effective_cpus"], 2)
            self.assertAlmostEqual(res["host"]["effective_mem_gib"], 4.0, places=2)
            self.assertEqual(res["recommendations"]["safe"], {"gherkinShards": 1, "pitThreads": 2})
            self.assertEqual(res["recommendations"]["conservative"], {"gherkinShards": 1, "pitThreads": 1})
            self.assertFalse(res["prompt_recommended"])
            self.assertTrue(any("pit.threads" in w or "4" in w for w in res["warnings"]), res["warnings"])

    def test_cgroup_v1_and_sched_getaffinity_pick_strictest_limit(self):
        hs = host_sizing_mod()
        with tempfile.TemporaryDirectory() as tmp:
            cg = os.path.join(tmp, "cgroup")
            kit.write(os.path.join(cg, "cpu", "docker", "abc", "cpu.cfs_quota_us"), "300000\n")
            kit.write(os.path.join(cg, "cpu", "docker", "abc", "cpu.cfs_period_us"), "100000\n")
            kit.write(os.path.join(cg, "memory", "docker", "abc", "memory.limit_in_bytes"), f"{6 * GiB}\n")
            kit.write(os.path.join(cg, "memory", "docker", "abc", "memory.usage_in_bytes"), f"{1 * GiB}\n")
            self_cg = os.path.join(tmp, "self-cgroup")
            kit.write(self_cg, "5:cpu,cpuacct:/docker/abc\n4:memory:/docker/abc\n")
            meminfo = os.path.join(tmp, "meminfo")
            kit.write(meminfo, f"MemTotal: {64 * 1024 * 1024} kB\nMemAvailable: {60 * 1024 * 1024} kB\n")

            # cfs_quota allows 3 CPUs, but sched_getaffinity pins process to 2 CPUs -> effective must be 2
            probe = hs.probe_environment(
                platform_name="linux",
                os_cpus=32,
                affinity_cpus=2,
                proc_meminfo_path=meminfo,
                proc_self_cgroup_path=self_cg,
                cgroup_root=cg,
                docker_probe={"available": True, "cpus": 2, "mem_bytes": 6 * GiB,
                              "cgroup_driver": "cgroupfs", "os_name": "Alpine"},
                env={},
            )
            res = hs.recommend(probe, max_heap_str="2g", project_props={}, host_props={})
            self.assertEqual(res["host"]["effective_cpus"], 2)
            self.assertAlmostEqual(res["host"]["effective_mem_gib"], 6.0, places=2)
            self.assertEqual(res["recommendations"]["safe"], {"gherkinShards": 1, "pitThreads": 2})

    def test_github_actions_4vcpu_16gib_recommends_2_shards_4_pit_threads_and_never_prompts(self):
        hs = host_sizing_mod()
        with tempfile.TemporaryDirectory() as tmp:
            meminfo = os.path.join(tmp, "meminfo")
            kit.write(meminfo, f"MemTotal: {int(15.6 * 1024 * 1024)} kB\nMemAvailable: {int(14.2 * 1024 * 1024)} kB\n")
            self_cg = os.path.join(tmp, "self-cgroup")
            kit.write(self_cg, "0::/\n")
            probe = hs.probe_environment(
                platform_name="linux",
                os_cpus=4,
                affinity_cpus=4,
                proc_meminfo_path=meminfo,
                proc_self_cgroup_path=self_cg,
                cgroup_root=os.path.join(tmp, "no-cgroup"),
                docker_probe={"available": True, "cpus": 4, "mem_bytes": int(15.6 * GiB),
                              "cgroup_driver": "systemd", "os_name": "Ubuntu 24.04"},
                env={"GITHUB_ACTIONS": "true", "CI": "true"},
            )
            res = hs.recommend(probe, max_heap_str="2g", project_props={"pit.threads": "4"}, host_props={})
            self.assertEqual(res["host"]["kind"], "headless_vm")
            self.assertTrue(res["ci"])
            self.assertEqual(res["recommendations"]["safe"], {"gherkinShards": 2, "pitThreads": 4})
            self.assertEqual(res["recommendations"]["conservative"], {"gherkinShards": 1, "pitThreads": 2})
            self.assertEqual(res["bottlenecks"]["gherkinShards"], "host_cpu")
            self.assertFalse(res["prompt_recommended"])

    def test_macos_24gib_with_6gib_docker_vm_caps_shards_at_docker_vm_while_pit_uses_host_cores(self):
        hs = host_sizing_mod()
        # Lima/Colima/Docker Desktop configured for 6 GiB reports ~5.8 GiB MemTotal inside guest Linux kernel
        probe = hs.probe_environment(
            platform_name="darwin",
            os_cpus=10,
            affinity_cpus=None,
            darwin_mem_bytes=24 * GiB,
            docker_probe={"available": True, "cpus": 6, "mem_bytes": int(5.8 * GiB),
                          "cgroup_driver": "cgroupfs", "os_name": "Docker Desktop"},
            env={},
        )
        res = hs.recommend(probe, max_heap_str="2g", project_props={"pit.threads": "4"}, host_props={})
        self.assertEqual(res["host"]["kind"], "desktop")
        self.assertEqual(res["docker"]["topology"], "separate_vm")
        self.assertEqual(res["recommendations"]["safe"], {"gherkinShards": 2, "pitThreads": 7})
        self.assertEqual(res["recommendations"]["conservative"], {"gherkinShards": 1, "pitThreads": 3})
        self.assertEqual(res["bottlenecks"]["gherkinShards"], "docker_memory")
        self.assertTrue(res["prompt_recommended"])

    def test_dedicated_linux_vm_12vcpu_14gib_caps_shards_at_3_by_memory_and_pit_at_10(self):
        hs = host_sizing_mod()
        with tempfile.TemporaryDirectory() as tmp:
            meminfo = os.path.join(tmp, "meminfo")
            kit.write(meminfo, f"MemTotal: {int(13.7 * 1024 * 1024)} kB\nMemAvailable: {int(12.8 * 1024 * 1024)} kB\n")
            self_cg = os.path.join(tmp, "self-cgroup")
            kit.write(self_cg, "0::/\n")
            probe = hs.probe_environment(
                platform_name="linux",
                os_cpus=12,
                affinity_cpus=12,
                proc_meminfo_path=meminfo,
                proc_self_cgroup_path=self_cg,
                cgroup_root=os.path.join(tmp, "no-cgroup"),
                docker_probe={"available": True, "cpus": 12, "mem_bytes": int(13.7 * GiB),
                              "cgroup_driver": "systemd", "os_name": "Ubuntu 24.04"},
                env={},
            )
            res = hs.recommend(probe, max_heap_str="2g", project_props={"pit.threads": "4"}, host_props={})
            self.assertEqual(res["host"]["kind"], "headless_vm")
            self.assertEqual(res["docker"]["topology"], "unified")
            self.assertEqual(res["recommendations"]["safe"], {"gherkinShards": 3, "pitThreads": 10})
            self.assertEqual(res["recommendations"]["conservative"], {"gherkinShards": 1, "pitThreads": 5})
            self.assertEqual(res["effective"]["gherkinShards"], 1)
            self.assertEqual(res["bottlenecks"]["gherkinShards"], "host_memory")
            self.assertTrue(res["prompt_recommended"])

            # With larger maxHeapSize=4g -> 5.25 GiB per shard -> only 2 shards fit in 12.2 GiB usable memory
            res_4g = hs.recommend(probe, max_heap_str="4g", project_props={"pit.threads": "4"}, host_props={})
            self.assertEqual(res_4g["recommendations"]["safe"]["gherkinShards"], 2)

            # Manual override exceeding memory ceiling emits clear WARNING
            warnings = hs.ceiling_warnings(res, requested_shards=5, requested_pit_threads=18)
            self.assertEqual(len(warnings), 2, warnings)
            self.assertTrue(all("WARNING" in w for w in warnings), warnings)

    def test_cli_json_emit_properties_and_strictly_read_only_interface(self):
        script = os.path.join(kit.kit(), "gauntlet", "hooks", "host_sizing.py")
        env = dict(os.environ, GAUNTLET_DOCKER="off")
        r_json = kit.run([sys.executable, "-I", "-B", script, "--json"], env=env)
        self.assertEqual(r_json.code, 0, r_json)
        parsed = json.loads(r_json.out)
        self.assertIn("recommendations", parsed)
        self.assertIn("safe", parsed["recommendations"])
        self.assertIn("conservative", parsed["recommendations"])

        r_emit = kit.run([sys.executable, "-I", "-B", script, "--emit-properties"], env=env)
        self.assertEqual(r_emit.code, 0, r_emit)
        self.assertIn("gherkin.shards=", r_emit.out)
        self.assertIn("pit.threads=", r_emit.out)

        # Any write flag must be rejected (host_sizing.py is strictly read-only, never a write gadget)
        r_write = kit.run([sys.executable, "-I", "-B", script, "--write"], env=env)
        self.assertNotEqual(r_write.code, 0)

    def test_max_heap_cli_override_takes_precedence_over_project_and_host_properties(self):
        script = os.path.join(kit.kit(), "gauntlet", "hooks", "host_sizing.py")
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            xdg = os.path.join(home, ".config")
            repo = os.path.join(tmp, "repo")
            os.makedirs(repo)
            git(repo, "init", "-q", "-b", "main")
            kit.write(os.path.join(repo, "gauntlet", "config", "gauntlet.properties"), "gherkin.maxHeapSize=2g\n")
            kit.write(os.path.join(repo, ".git", "gauntlet-hook", "host.properties"), "gherkin.maxHeapSize=4g\n")
            env = {k: v for k, v in os.environ.items() if not k.startswith(("CI", "GITHUB_ACTIONS", "GAUNTLET_"))}
            env.update(HOME=home, XDG_CONFIG_HOME=xdg, GAUNTLET_DOCKER="off")

            r = kit.run([sys.executable, "-I", "-B", script, "--project-dir", repo, "--max-heap", "8g", "--json"], env=env)
            self.assertEqual(r.code, 0, r)
            parsed = json.loads(r.out)
            self.assertEqual(parsed["budgets"]["gherkin_max_heap"], "8g")
            self.assertAlmostEqual(parsed["budgets"]["gherkin_max_heap_gib"], 8.0, places=2)

    def test_zero_physical_memory_ceiling_warns_even_for_one_shard_and_separate_docker_vm(self):
        hs = host_sizing_mod()
        script = os.path.join(kit.kit(), "gauntlet", "hooks", "host_sizing.py")
        with tempfile.TemporaryDirectory() as tmp:
            cg = os.path.join(tmp, "cgroup")
            kit.write(os.path.join(cg, "pod", "memory.max"), f"{6 * GiB}\n")
            self_cg = os.path.join(tmp, "self-cgroup")
            kit.write(self_cg, "0::/pod\n")
            meminfo = os.path.join(tmp, "meminfo")
            kit.write(meminfo, f"MemTotal: {64 * 1024 * 1024} kB\nMemAvailable: {60 * 1024 * 1024} kB\n")

            probe_cg = hs.probe_environment(
                platform_name="linux", os_cpus=8, affinity_cpus=8,
                proc_meminfo_path=meminfo, proc_self_cgroup_path=self_cg, cgroup_root=cg,
                docker_probe={"available": True, "cpus": 8, "mem_bytes": 64 * GiB,
                              "cgroup_driver": "systemd", "os_name": "Ubuntu"},
                env={},
            )
            rec_cg = hs.recommend(probe_cg, max_heap_str="8g")
            self.assertEqual(rec_cg["budgets"]["memory_cap_gherkin_shards"], 0)
            self.assertEqual(rec_cg["recommendations"]["safe"]["gherkinShards"], 1)
            w_cg = hs.ceiling_warnings(rec_cg, requested_shards=1)
            self.assertEqual(len(w_cg), 1, w_cg)
            self.assertIn("ceiling of 0 shard(s)", w_cg[0])

            # Separate Docker VM branch: tight host RAM after Docker VM reserve OR tight Docker VM itself -> ceiling 0
            probe_mac = hs.probe_environment(
                platform_name="darwin", os_cpus=8, affinity_cpus=None, darwin_mem_bytes=16 * GiB,
                docker_probe={"available": True, "cpus": 6, "mem_bytes": 8 * GiB,
                              "cgroup_driver": "cgroupfs", "os_name": "Docker Desktop"},
                env={},
            )
            rec_mac_8g = hs.recommend(probe_mac, max_heap_str="8g")
            self.assertEqual(rec_mac_8g["budgets"]["memory_cap_gherkin_shards"], 0)
            w_mac = hs.ceiling_warnings(rec_mac_8g, requested_shards=1)
            self.assertEqual(len(w_mac), 1, w_mac)
            self.assertIn("ceiling of 0 shard(s)", w_mac[0])

            # CLI --check-ceiling with huge heap also warns on --shards 1
            env = dict(os.environ, GAUNTLET_DOCKER="off")
            r_cli = kit.run([sys.executable, "-I", "-B", script, "--no-docker", "--max-heap", "4096g",
                             "--check-ceiling", "--shards", "1"], env=env)
            self.assertEqual(r_cli.code, 0, r_cli)
            self.assertIn("gauntlet: WARNING: gherkin.shards=1", r_cli.out)
            self.assertIn("ceiling of 0 shard(s)", r_cli.out)

    def test_pit_ceiling_accounts_for_separate_docker_vm_reserve_and_pit_gradle_keeps_docker_probe(self):
        hs = host_sizing_mod()
        # 16 GiB Mac + 8 GiB running Docker VM -> 4 GiB OS reserve + 8 GiB VM leaves 4 GiB host JVM budget -> 3 PIT threads
        probe_mac = hs.probe_environment(
            platform_name="darwin", os_cpus=10, affinity_cpus=None, darwin_mem_bytes=16 * GiB,
            docker_probe={"available": True, "cpus": 6, "mem_bytes": 8 * GiB,
                          "cgroup_driver": "cgroupfs", "os_name": "Docker Desktop"},
            env={},
        )
        rec = hs.recommend(probe_mac, max_heap_str="2g")
        self.assertEqual(rec["budgets"]["memory_cap_pit_threads"], 3)
        w_pit = hs.ceiling_warnings(rec, requested_pit_threads=8)
        self.assertEqual(len(w_pit), 1, w_pit)
        self.assertIn("pit.threads=8 exceeds safe host memory ceiling of 3 thread(s)", w_pit[0])

        pit_gradle = kit.read(os.path.join(kit.kit(), "gauntlet", "gradle", "pit.gradle"))
        self.assertIn("warnCeiling(task, ['--pit-threads', resolvePitThreads().toString()])", pit_gradle)
        self.assertNotIn("'--no-docker'", pit_gradle)

    def test_human_report_save_commands_preserve_module_and_heap_flags(self):
        hs = host_sizing_mod()
        script = os.path.join(kit.kit(), "gauntlet", "hooks", "host_sizing.py")
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            xdg = os.path.join(home, ".config")
            repo = os.path.join(tmp, "repo")
            os.makedirs(repo)
            git(repo, "init", "-q", "-b", "main")
            shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(repo, "gauntlet"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            kit.write(os.path.join(repo, "gauntlet", "config", "gauntlet.properties"), "gherkin.maxHeapSize=2g\n")
            kit.write(os.path.join(repo, "gauntlet", "config", "core", "gauntlet.properties"), "gherkin.maxHeapSize=8g\n")

            meminfo = os.path.join(tmp, "meminfo")
            kit.write(meminfo, f"MemTotal: {32 * 1024 * 1024} kB\nMemAvailable: {30 * 1024 * 1024} kB\n")
            self_cg = os.path.join(tmp, "self-cgroup")
            kit.write(self_cg, "0::/\n")
            probe_32g = hs.probe_environment(
                platform_name="linux", os_cpus=16, affinity_cpus=16,
                proc_meminfo_path=meminfo, proc_self_cgroup_path=self_cg,
                cgroup_root=os.path.join(tmp, "no-cg"),
                docker_probe={"available": True, "cpus": 16, "mem_bytes": 32 * GiB,
                              "cgroup_driver": "systemd", "os_name": "Ubuntu"},
                env={},
            )
            p_core = hs.load_project_properties(repo, "core")
            rec_core = hs.recommend(probe_32g, project_props=p_core)
            self.assertEqual(rec_core["recommendations"]["safe"]["gherkinShards"], 3)
            human_txt = hs.format_human(rec_core, project_dir=repo, env={"HOME": home, "XDG_CONFIG_HOME": xdg}, module="core")
            self.assertIn("--module core", human_txt)
            self.assertIn("--emit-properties", human_txt)

            # End-to-end CLI check: running the printed Save command writes the exact same shards as --emit-properties --module core
            env = {k: v for k, v in os.environ.items() if not k.startswith(("CI", "GITHUB_ACTIONS", "GAUNTLET_"))}
            env.update(HOME=home, XDG_CONFIG_HOME=xdg, GAUNTLET_DOCKER="off")
            r_human = kit.run([sys.executable, "-I", "-B", script, "--module", "core", "--max-heap", "8g", "--no-docker"],
                              cwd=repo, env=env)
            self.assertEqual(r_human.code, 0, r_human)
            save_lines = [l.strip() for l in r_human.out.splitlines() if "user-wide :" in l]
            self.assertEqual(len(save_lines), 1, r_human.out)
            shell_cmd = save_lines[0].split("user-wide :", 1)[1].strip()
            self.assertIn("--module core", shell_cmd)
            self.assertIn("--max-heap 8g", shell_cmd)
            r_save = subprocess.run(["bash", "-c", shell_cmd], cwd=repo, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertEqual(r_save.returncode, 0, r_save.stderr)
            r_direct = kit.run([sys.executable, "-I", "-B", script, "--module", "core", "--max-heap", "8g",
                                "--no-docker", "--emit-properties"], cwd=repo, env=env)
            saved_txt = kit.read(os.path.join(xdg, "gauntlet", "host.properties"))
            self.assertEqual(saved_txt.rstrip("\n"), r_direct.out.rstrip("\n"))

    def test_invalid_active_profile_value_surfaces_key_file_and_bad_value_in_status_and_json(self):
        script = os.path.join(kit.kit(), "gauntlet", "hooks", "host_sizing.py")
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            xdg = os.path.join(home, ".config")
            repo = os.path.join(tmp, "repo")
            os.makedirs(repo)
            git(repo, "init", "-q", "-b", "main")
            kit.write(os.path.join(repo, "gauntlet", "config", "gauntlet.properties"), "gherkin.shards=2\n")
            bad_hp = os.path.join(repo, ".git", "gauntlet-hook", "host.properties")
            kit.write(bad_hp, "gherkin.shards=0\n")
            env = {k: v for k, v in os.environ.items() if not k.startswith(("CI", "GITHUB_ACTIONS", "GAUNTLET_"))}
            env.update(HOME=home, XDG_CONFIG_HOME=xdg, GAUNTLET_DOCKER="off")

            r_status = kit.run([sys.executable, "-I", "-B", script, "--project-dir", repo, "--no-docker", "--status-field"],
                               env=env)
            self.assertEqual(r_status.code, 0, r_status)
            self.assertNotIn("shards=2", r_status.out)
            self.assertIn("INVALID(", r_status.out)
            self.assertIn("gherkin.shards='0'", r_status.out)
            self.assertIn("gauntlet-hook/host.properties", r_status.out)

            r_json = kit.run([sys.executable, "-I", "-B", script, "--project-dir", repo, "--no-docker", "--json"], env=env)
            self.assertEqual(r_json.code, 0, r_json)
            parsed = json.loads(r_json.out)
            self.assertIsNone(parsed["effective"]["gherkinShards"])
            self.assertEqual(parsed["effective"]["gherkinShardsSource"], "repo host.properties")
            inv = parsed["effective"]["invalid"].get("gherkin.shards")
            self.assertIsNotNone(inv, parsed["effective"])
            self.assertEqual(inv["key"], "gherkin.shards")
            self.assertEqual(inv["value"], "0")
            self.assertTrue(inv["file"].endswith("gauntlet-hook/host.properties"), inv)

    def test_save_commands_preserve_existing_heap_before_calculation_and_on_disk(self):
        # Reproduces Round 2 #4729236889: 4 CPU / 16 GiB with project 2g and existing host.properties gherkin.maxHeapSize=8g
        # recommends 1 shard; executing the printed Save command must NOT truncate host.properties before reading it (which
        # would compute 2 shards and wipe gherkin.maxHeapSize=8g).
        hs = host_sizing_mod()
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            xdg = os.path.join(home, ".config")
            repo = os.path.join(tmp, "repo")
            os.makedirs(repo)
            git(repo, "init", "-q", "-b", "main")
            shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(repo, "gauntlet"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            kit.write(os.path.join(repo, "gauntlet", "config", "gauntlet.properties"), "gherkin.maxHeapSize=2g\n")

            # Verify formula + merge on synthetic 4 CPU / 16 GiB host first (independent of runner RAM)
            meminfo = os.path.join(tmp, "meminfo")
            kit.write(meminfo, f"MemTotal: {16 * 1024 * 1024} kB\nMemAvailable: {15 * 1024 * 1024} kB\n")
            self_cg = os.path.join(tmp, "self-cgroup")
            kit.write(self_cg, "0::/\n")
            probe_16g = hs.probe_environment(
                platform_name="linux", os_cpus=4, affinity_cpus=4,
                proc_meminfo_path=meminfo, proc_self_cgroup_path=self_cg,
                cgroup_root=os.path.join(tmp, "no-cg"),
                docker_probe={"available": False, "reason": "skipped"},
                env={},
            )
            existing_content = "# Custom user note\ngherkin.maxHeapSize=8g\n"
            rec_with_8g = hs.recommend(probe_16g, project_props={"gherkin.maxHeapSize": "2g"},
                                       host_props={"gherkin.maxHeapSize": "8g"})
            self.assertEqual(rec_with_8g["recommendations"]["safe"]["gherkinShards"], 1)
            merged_txt = hs.format_properties(rec_with_8g, "safe", existing_text=existing_content)
            self.assertIn("gherkin.maxHeapSize=8g", merged_txt)
            self.assertIn("# Custom user note", merged_txt)
            self.assertIn("gherkin.shards=1", merged_txt)

            # End-to-end shell execution of both user-wide and repo-wide Save commands:
            # seed gherkin.maxHeapSize=4096g in user/repo host.properties -> only 1 shard if read BEFORE truncation!
            user_hp = os.path.join(xdg, "gauntlet", "host.properties")
            kit.write(user_hp, "# Keep heap\ngherkin.maxHeapSize=4096g\n")
            env = {k: v for k, v in os.environ.items() if not k.startswith(("CI", "GITHUB_ACTIONS", "GAUNTLET_"))}
            env.update(HOME=home, XDG_CONFIG_HOME=xdg, GAUNTLET_DOCKER="off")
            script = os.path.join(repo, "gauntlet", "hooks", "host_sizing.py")
            r_human = kit.run([sys.executable, "-I", "-B", script, "--no-docker"], cwd=repo, env=env)
            self.assertEqual(r_human.code, 0, r_human)
            u_cmd = [l.split("user-wide :", 1)[1].strip() for l in r_human.out.splitlines() if "user-wide :" in l][0]
            self.assertIn("mktemp", u_cmd)
            self.assertIn("--target-layer user", u_cmd)
            r_u = subprocess.run(["bash", "-c", u_cmd], cwd=repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertEqual(r_u.returncode, 0, r_u.stderr)
            after_u = kit.read(user_hp)
            self.assertIn("gherkin.maxHeapSize=4096g", after_u)
            self.assertIn("# Keep heap", after_u)
            self.assertIn("gherkin.shards=1", after_u)

            repo_hp = os.path.join(repo, ".git", "gauntlet-hook", "host.properties")
            kit.write(repo_hp, "gherkin.maxHeapSize=4096g\n")
            r_cmd = [l.split("repo-wide :", 1)[1].strip() for l in r_human.out.splitlines() if "repo-wide :" in l][0]
            r_r = subprocess.run(["bash", "-c", r_cmd], cwd=repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertEqual(r_r.returncode, 0, r_r.stderr)
            after_r = kit.read(repo_hp)
            self.assertIn("gherkin.maxHeapSize=4096g", after_r)
            self.assertIn("gherkin.shards=1", after_r)

    def test_save_preserves_0600_mode_refuses_symlinks_and_unreadable_files_and_handles_concurrent_saves(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            xdg = os.path.join(home, ".config")
            repo = os.path.join(tmp, "repo")
            os.makedirs(repo)
            git(repo, "init", "-q", "-b", "main")
            shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(repo, "gauntlet"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            env = {k: v for k, v in os.environ.items() if not k.startswith(("CI", "GITHUB_ACTIONS", "GAUNTLET_"))}
            env.update(HOME=home, XDG_CONFIG_HOME=xdg)
            script = os.path.join(repo, "gauntlet", "hooks", "host_sizing.py")

            user_hp = os.path.join(xdg, "gauntlet", "host.properties")
            kit.write(user_hp, "gherkin.maxHeapSize=8g\n")
            os.chmod(user_hp, 0o600)

            r_human = kit.run([sys.executable, "-I", "-B", script, "--no-docker"], cwd=repo, env=env)
            self.assertEqual(r_human.code, 0, r_human)
            u_cmd = [l.split("user-wide :", 1)[1].strip() for l in r_human.out.splitlines() if "user-wide :" in l][0]
            r_cmd = [l.split("repo-wide :", 1)[1].strip() for l in r_human.out.splitlines() if "repo-wide :" in l][0]

            # 1. Preserves 0600 permissions even under umask 022 (#4729296619)
            r_mode = subprocess.run(["bash", "-c", f"umask 022 && {u_cmd}"], cwd=repo, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertEqual(r_mode.returncode, 0, r_mode.stderr)
            self.assertEqual(os.stat(user_hp).st_mode & 0o777, 0o600)
            self.assertIn("gherkin.maxHeapSize=8g", kit.read(user_hp))

            # 2. Refuses to overwrite a symlink and leaves both symlink and target untouched (#4729296619)
            dotfiles_hp = os.path.join(tmp, "dotfiles-host.properties")
            kit.write(dotfiles_hp, "gherkin.maxHeapSize=12g\n")
            repo_hp = os.path.join(repo, ".git", "gauntlet-hook", "host.properties")
            os.makedirs(os.path.dirname(repo_hp), exist_ok=True)
            os.symlink(dotfiles_hp, repo_hp)
            r_sym = subprocess.run(["bash", "-c", r_cmd], cwd=repo, env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertNotEqual(r_sym.returncode, 0)
            self.assertIn("symlink", r_sym.stderr)
            self.assertTrue(os.path.islink(repo_hp))
            self.assertEqual(kit.read(dotfiles_hp), "gherkin.maxHeapSize=12g\n")
            os.unlink(repo_hp)

            # 3. Fails closed on unreadable existing profile without overwriting it (#4729296611)
            if hasattr(os, "geteuid") and os.geteuid() != 0:
                before_unreadable = kit.read(user_hp)
                os.chmod(user_hp, 0o000)
                try:
                    r_emit_err = kit.run([sys.executable, "-I", "-B", script, "--no-docker",
                                          "--emit-properties", "--target-layer", "user"], cwd=repo, env=env)
                    self.assertNotEqual(r_emit_err.code, 0)
                    r_save_err = subprocess.run(["bash", "-c", u_cmd], cwd=repo, env=env,
                                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    self.assertNotEqual(r_save_err.returncode, 0)
                finally:
                    os.chmod(user_hp, 0o600)
                self.assertEqual(kit.read(user_hp), before_unreadable)
            else:
                # Root can read 0000 files; test IsADirectoryError path instead so root CI also verifies fail-closed
                dir_hp = os.path.join(repo, ".git", "gauntlet-hook", "host.properties")
                os.makedirs(dir_hp, exist_ok=True)
                r_dir_err = kit.run([sys.executable, "-I", "-B", script, "--no-docker",
                                     "--emit-properties", "--target-layer", "repo"], cwd=repo, env=env)
                self.assertNotEqual(r_dir_err.code, 0)
                os.rmdir(dir_hp)

            # 4. Concurrent Save invocations use unique mktemp files without colliding or corrupting content (#4729296616)
            r_cons = kit.run([sys.executable, "-I", "-B", script, "--no-docker", "--profile", "conservative"],
                             cwd=repo, env=env)
            u_cmd_cons = [l.split("user-wide :", 1)[1].strip() for l in r_cons.out.splitlines() if "user-wide :" in l][0]
            procs = [
                subprocess.Popen(["bash", "-c", u_cmd if i % 2 == 0 else u_cmd_cons], cwd=repo, env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                for i in range(6)
            ]
            for p in procs:
                _, err = p.communicate()
                self.assertEqual(p.returncode, 0, err)
            leftovers = [n for n in os.listdir(os.path.dirname(user_hp)) if n != "host.properties"]
            self.assertEqual(leftovers, [])
            final_lines = [l for l in kit.read(user_hp).splitlines() if l and not l.startswith("#")]
            self.assertEqual(sorted(l.split("=", 1)[0] for l in final_lines),
                             ["gherkin.maxHeapSize", "gherkin.shards", "pit.threads"])

    def test_target_layer_user_uses_user_heap_without_repo_override_and_shows_user_wide_preview(self):
        # Reproduces Round 3 #4729296621: 4 CPU / 16 GiB with user gherkin.maxHeapSize=10g and repo gherkin.maxHeapSize=2g
        hs = host_sizing_mod()
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            xdg = os.path.join(home, ".config")
            repo = os.path.join(tmp, "repo")
            os.makedirs(repo)
            git(repo, "init", "-q", "-b", "main")
            shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(repo, "gauntlet"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            kit.write(os.path.join(repo, "gauntlet", "config", "gauntlet.properties"), "gherkin.maxHeapSize=2g\n")

            meminfo = os.path.join(tmp, "meminfo")
            kit.write(meminfo, f"MemTotal: {16 * 1024 * 1024} kB\nMemAvailable: {15 * 1024 * 1024} kB\n")
            self_cg = os.path.join(tmp, "self-cgroup")
            kit.write(self_cg, "0::/\n")
            probe = hs.probe_environment(
                platform_name="linux", os_cpus=4, affinity_cpus=4,
                proc_meminfo_path=meminfo, proc_self_cgroup_path=self_cg,
                cgroup_root=os.path.join(tmp, "no-cg"),
                docker_probe={"available": False, "reason": "skipped"},
                env={},
            )
            rec_repo = hs.recommend(probe, host_props={"gherkin.maxHeapSize": "2g"})
            rec_user = hs.recommend(probe, host_props={"gherkin.maxHeapSize": "10g"})
            self.assertEqual(rec_repo["recommendations"]["safe"]["gherkinShards"], 2)
            self.assertEqual(rec_user["recommendations"]["safe"]["gherkinShards"], 1)
            human = hs.format_human(rec_repo, project_dir=repo, env={"HOME": home, "XDG_CONFIG_HOME": xdg}, rec_user=rec_user)
            self.assertIn("user-wide    ->", human)
            self.assertIn("safe: gherkin.shards=1", human)
            self.assertIn("gherkin.maxHeapSize=10g", human)

            # End-to-end CLI check: user has 4096g (-> 1 shard), repo has 128m (-> >1 shards on multi-core);
            # Save user-wide must compute with user's 4096g (-> 1 shard), NOT repo's 128m!
            user_hp = os.path.join(xdg, "gauntlet", "host.properties")
            repo_hp = os.path.join(repo, ".git", "gauntlet-hook", "host.properties")
            kit.write(user_hp, "gherkin.maxHeapSize=4096g\n")
            kit.write(repo_hp, "gherkin.maxHeapSize=128m\n")
            env = {k: v for k, v in os.environ.items() if not k.startswith(("CI", "GITHUB_ACTIONS", "GAUNTLET_"))}
            env.update(HOME=home, XDG_CONFIG_HOME=xdg)
            script = os.path.join(repo, "gauntlet", "hooks", "host_sizing.py")
            r_emit_u = kit.run([sys.executable, "-I", "-B", script, "--no-docker",
                                "--emit-properties", "--target-layer", "user"], cwd=repo, env=env)
            self.assertEqual(r_emit_u.code, 0, r_emit_u)
            self.assertIn("gherkin.maxHeapSize=4096g", r_emit_u.out)
            self.assertIn("gherkin.shards=1", r_emit_u.out)

    def test_remote_docker_daemon_separates_remote_container_ram_from_client_jvm_budget(self):
        hs = host_sizing_mod()
        # Mac 24 GiB RAM + remote 64 GiB Docker host via DOCKER_HOST=ssh://... must NOT subtract 64 GiB from client RAM
        probe = hs.probe_environment(
            platform_name="darwin", os_cpus=10, affinity_cpus=None, darwin_mem_bytes=24 * GiB,
            docker_probe={"available": True, "cpus": 16, "mem_bytes": 64 * GiB,
                          "cgroup_driver": "systemd", "os_name": "Ubuntu 24.04"},
            env={"DOCKER_HOST": "ssh://dev@docker-remote.internal"},
        )
        rec = hs.recommend(probe, max_heap_str="2g")
        self.assertEqual(rec["docker"]["topology"], "remote")
        # 24 GiB - 6 GiB OS reserve = 18 GiB client JVM budget (NOT 0 GiB!)
        self.assertAlmostEqual(rec["budgets"]["host_jvm_budget_gib"], 18.0, places=2)
        self.assertGreaterEqual(rec["budgets"]["memory_cap_pit_threads"], 12)
        self.assertEqual(hs.ceiling_warnings(rec, requested_pit_threads=1), [])
        self.assertEqual(hs.ceiling_warnings(rec, requested_pit_threads=7), [])
        self.assertEqual(rec["recommendations"]["safe"]["gherkinShards"], 5)

    def test_stopped_docker_holds_both_shards_and_pit_threads_at_1_and_gauntlet_docker_off_still_probes_running_vm(self):
        from unittest import mock
        hs = host_sizing_mod()
        # 1. Stopped Docker on Mac 16 GiB / 12 CPU holds BOTH gherkin.shards=1 AND pit.threads=1 (#4729236893, #4729296625)
        probe_stopped = hs.probe_environment(
            platform_name="darwin", os_cpus=12, affinity_cpus=None, darwin_mem_bytes=16 * GiB,
            docker_probe={"available": False, "reason": "docker info exited with 1"},
            env={},
        )
        rec_stopped = hs.recommend(probe_stopped, max_heap_str="2g")
        self.assertEqual(rec_stopped["recommendations"]["safe"], {"gherkinShards": 1, "pitThreads": 1})
        self.assertEqual(rec_stopped["bottlenecks"], {"gherkinShards": "docker_unavailable", "pitThreads": "docker_unavailable"})
        self.assertFalse(rec_stopped["prompt_recommended"])
        emitted = hs.format_properties(rec_stopped, "safe")
        self.assertIn("gherkin.shards=1", emitted)
        self.assertIn("pit.threads=1", emitted)

        # 2. Explicit --no-docker ("skipped") uses full host budget
        probe_explicit_off = hs.probe_environment(
            platform_name="darwin", os_cpus=12, affinity_cpus=None, darwin_mem_bytes=24 * GiB,
            docker_probe={"available": False, "reason": "skipped"},
            env={},
        )
        rec_off = hs.recommend(probe_explicit_off, max_heap_str="2g")
        self.assertGreater(rec_off["recommendations"]["safe"]["gherkinShards"], 1)
        self.assertGreater(rec_off["recommendations"]["safe"]["pitThreads"], 1)

        # 3. GAUNTLET_DOCKER=off only disables auto-starting dockerd; already running Docker VM (4 GiB on 24 GiB Mac)
        #    MUST still be probed and cap shards at 1 (#4729296624)
        fake_info = subprocess.CompletedProcess(
            args=["docker", "info"], returncode=0,
            stdout=f"4\t{4 * GiB}\tcgroupfs\tDocker Desktop\n", stderr="",
        )
        fake_ctx = subprocess.CompletedProcess(
            args=["docker", "context"], returncode=0, stdout="unix:///var/run/docker.sock\n", stderr="",
        )
        with mock.patch.object(hs.subprocess, "run", side_effect=[fake_info, fake_ctx]):
            probe_gauntlet_off = hs.probe_environment(
                platform_name="darwin", os_cpus=12, affinity_cpus=None, darwin_mem_bytes=24 * GiB,
                docker_probe="auto", env={"GAUNTLET_DOCKER": "off"},
            )
        rec_gauntlet_off = hs.recommend(probe_gauntlet_off, max_heap_str="2g")
        self.assertTrue(rec_gauntlet_off["docker"]["available"])
        self.assertEqual(rec_gauntlet_off["docker"]["topology"], "separate_vm")
        self.assertEqual(rec_gauntlet_off["recommendations"]["safe"]["gherkinShards"], 1)

    def test_windows_cross_drive_relpath_value_error_falls_back_to_absolute_script_path(self):
        from unittest import mock
        hs = host_sizing_mod()
        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "repo")
            shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(repo, "gauntlet"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            probe = hs.probe_environment(
                platform_name="win32", os_cpus=8, affinity_cpus=None,
                win_mem_tuple=(16 * GiB, 12 * GiB),
                docker_probe={"available": False, "reason": "skipped"},
                env={},
            )
            rec = hs.recommend(probe, max_heap_str="2g")
            with mock.patch("os.path.relpath", side_effect=ValueError("path is on mount 'D:', start on mount 'C:'")):
                out = hs.format_human(rec, project_dir=repo, env={"USERPROFILE": tmp})
            expected_abs = os.path.join(os.path.abspath(repo), "gauntlet", "hooks", "host_sizing.py")
            self.assertIn(expected_abs, out)


class HostProfileAndGuardProtection(unittest.TestCase):

    def test_host_profile_precedence_worktree_sharing_ci_ignore_and_session_start_status(self):
        hs = host_sizing_mod()
        sg = kit.stop_gate()
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            xdg = os.path.join(home, ".config")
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
            wt = os.path.join(tmp, "wt-step-1")
            git(clone, "worktree", "add", "-q", "-b", "feat/step-1", wt, "origin/main")

            # 1. User-level XDG host.properties applies to both main clone and linked worktree
            user_hp = os.path.join(xdg, "gauntlet", "host.properties")
            kit.write(user_hp, "gherkin.shards=2\npit.threads=6\n")
            env_local = {"HOME": home, "XDG_CONFIG_HOME": xdg}
            self.assertEqual(hs.load_host_properties(clone, env=env_local),
                             {"gherkin.shards": "2", "pit.threads": "6"})
            self.assertEqual(hs.load_host_properties(wt, env=env_local),
                             {"gherkin.shards": "2", "pit.threads": "6"})

            # 2. Repo-level <git-common-dir>/gauntlet-hook/host.properties overrides user-level across ALL worktrees
            common_dir = git(clone, "rev-parse", "--git-common-dir")
            if not os.path.isabs(common_dir):
                common_dir = os.path.join(clone, common_dir)
            repo_hp = os.path.join(common_dir, "gauntlet-hook", "host.properties")
            kit.write(repo_hp, "gherkin.shards=3\npit.threads=8\n")
            self.assertEqual(hs.load_host_properties(wt, env=env_local),
                             {"gherkin.shards": "3", "pit.threads": "8"})
            eff_wt = sg.effective_host_settings(wt, env=env_local)
            self.assertEqual((eff_wt["gherkin.shards"], eff_wt["pit.threads"]), ("3", "8"))

            # 3. In CI (GITHUB_ACTIONS=true or CI=true), local host.properties are ignored
            env_ci = dict(env_local, GITHUB_ACTIONS="true")
            self.assertEqual(hs.load_host_properties(wt, env=env_ci), {})

            # 4. session_start.sh includes compact sizing field in status line and leaves no __pycache__
            env_ss = {k: v for k, v in os.environ.items()
                      if not k.startswith(("GAUNTLET_", "CLAUDE_", "CI", "GITHUB_ACTIONS"))}
            env_ss.update(HOME=home, XDG_CONFIG_HOME=xdg, CLAUDE_PROJECT_DIR=wt, GAUNTLET_DOCKER="off")
            r = subprocess.run(["bash", os.path.join(wt, "gauntlet", "hooks", "session_start.sh")],
                               cwd=wt, input='{"session_id": "s1"}', stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, env=env_ss)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("sizing:", r.stdout)
            self.assertIn("shards=3", r.stdout)
            self.assertIn("pitThreads=8", r.stdout)
            bytecode = [d for d, _, _ in os.walk(os.path.join(wt, "gauntlet")) if d.endswith("__pycache__")]
            self.assertEqual(bytecode, [])

    def test_guard_blocks_writes_to_host_profile_and_gradle_user_init_while_keeping_caches_writable(self):
        guard_path = os.path.join(kit.kit(), "gauntlet", "hooks", "guard.py")
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            xdg = os.path.join(tmp, "custom-xdg")
            guh = os.path.join(tmp, "custom-gradle-home")
            os.makedirs(home, exist_ok=True)
            os.makedirs(xdg, exist_ok=True)
            os.makedirs(guh, exist_ok=True)

            # Separate git dir + linked worktree to test external git-common-dir protection too
            sep_git = os.path.join(tmp, "external-git-dir")
            repo = os.path.join(tmp, "repo")
            os.makedirs(repo)
            git(repo, "init", "-q", "-b", "main", f"--separate-git-dir={sep_git}")
            shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(repo, "gauntlet"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            kit.write(os.path.join(repo, "src", "App.java"), "class App {}\n")
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "base")
            wt = os.path.join(tmp, "wt")
            git(repo, "worktree", "add", "-q", "-b", "feat/x", wt, "main")

            def ask_guard(tool_name, tool_input, cwd=wt):
                env = {k: v for k, v in os.environ.items() if k != "GAUNTLET_GUARD"}
                env.update(HOME=home, XDG_CONFIG_HOME=xdg, GRADLE_USER_HOME=guh, CLAUDE_PROJECT_DIR=wt)
                ev = {"hook_event_name": "PreToolUse", "tool_name": tool_name, "tool_input": tool_input, "cwd": cwd}
                r = subprocess.run([sys.executable, "-I", "-B", guard_path], cwd=cwd,
                                   input=json.dumps(ev), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, env=env)
                self.assertEqual(r.returncode, 0, r.stderr)
                if not r.stdout.strip():
                    return "allow", ""
                out = json.loads(r.stdout).get("hookSpecificOutput") or {}
                return out.get("permissionDecision", "allow"), out.get("permissionDecisionReason", "")

            blocked_writes = [
                os.path.join(home, ".config", "gauntlet", "host.properties"),
                os.path.join(xdg, "gauntlet", "host.properties"),
                os.path.join(sep_git, "gauntlet-hook", "host.properties"),
                os.path.join(home, ".gradle", "gradle.properties"),
                os.path.join(home, ".gradle", "init.gradle"),
                os.path.join(home, ".gradle", "init.gradle.kts"),
                os.path.join(home, ".gradle", "init.d", "tamper.gradle"),
                os.path.join(guh, "gradle.properties"),
                os.path.join(guh, "init.gradle"),
                os.path.join(guh, "init.gradle.kts"),
                os.path.join(guh, "init.d", "tamper.gradle"),
            ]
            for target in blocked_writes:
                with self.subTest(write=target):
                    dec, reason = ask_guard("Write", {"file_path": target})
                    self.assertEqual(dec, "deny", f"expected Write deny for {target}")
                    self.assertIn("[gauntlet guard]", reason)
                with self.subTest(bash=target):
                    dec, reason = ask_guard("Bash", {"command": f"echo 'pit.threads=99' > '{target}'"})
                    self.assertEqual(dec, "deny", f"expected Bash deny for {target}")

            # Inline python/shell mentioning ~/.config/gauntlet or ~/.gradle/init.gradle.kts or $GRADLE_USER_HOME is denied
            for cmd in (
                "python3 -c \"open(os.path.expanduser('~/.config/gauntlet/host.properties'), 'w').write('x')\"",
                "python3 -c \"open(os.path.expanduser('~/.gradle/init.gradle.kts'), 'w').write('x')\"",
                "bash -c 'echo x >> $GRADLE_USER_HOME/init.gradle.kts'",
                "bash -c 'echo x >> ~/.gradle/gradle.properties'",
                "cd ~ && mkdir -p .config/gauntlet && tee .config/gauntlet/host.properties <<< x",
            ):
                with self.subTest(cmd=cmd):
                    dec, _ = ask_guard("Bash", {"command": cmd})
                    self.assertEqual(dec, "deny", f"expected deny for {cmd}")

            # Allowed writes: normal source code, ~/.config/other-app, and Gradle caches/daemon directories!
            allowed_writes = [
                os.path.join(wt, "src", "App.java"),
                os.path.join(home, ".config", "gh", "hosts.yml"),
                os.path.join(xdg, "other-tool", "settings.toml"),
                os.path.join(home, ".gradle", "caches", "gauntlet-tools", "stamp.txt"),
                os.path.join(guh, "caches", "modules-2", "lock.bin"),
                os.path.join(guh, "daemon", "8.8", "registry.bin"),
            ]
            for target in allowed_writes:
                with self.subTest(allow_write=target):
                    dec, reason = ask_guard("Write", {"file_path": target})
                    self.assertEqual(dec, "allow", f"unexpected deny for {target}: {reason}")


@unittest.skipUnless(shutil.which("gradle"), "no gradle binary on PATH")
class GradlePitThreadsAndHostProfile(unittest.TestCase):

    def test_pit_threads_validation_host_profile_resolution_ceiling_warning_and_env_stamp_stability(self):
        gradle_bin = shutil.which("gradle")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            home = os.path.join(tmp, "home")
            xdg = os.path.join(home, ".config")
            guh = os.path.join(tmp, "guh")
            repo = os.path.join(tmp, "proj")
            os.makedirs(repo)
            git(repo, "init", "-q", "-b", "main")
            shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(repo, "gauntlet"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            # Minimal offline build applying gauntlet.gradle without external network downloads:
            # configurations already have a dummy local file dependency so addDefault() stays offline!
            dummy_jar = os.path.join(repo, "libs", "dummy.jar")
            os.makedirs(os.path.dirname(dummy_jar))
            import zipfile
            with zipfile.ZipFile(dummy_jar, "w") as zf:
                zf.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0\n")
            kit.set_property(repo, "gate.java.version", "")
            kit.write(
                os.path.join(repo, "build.gradle"),
                """
plugins { id 'java' }
configurations {
    acceptanceTestImplementation
    archTestImplementation
    gauntletCheckstyle
    gauntletCpd
}
dependencies {
    acceptanceTestImplementation files('libs/dummy.jar')
    archTestImplementation files('libs/dummy.jar')
    gauntletCheckstyle files('libs/dummy.jar')
    gauntletCpd files('libs/dummy.jar')
}
apply from: 'gauntlet/gauntlet.gradle'
tasks.named('gherkinMutants') {
    doLast {
        int idx = args.indexOf('--verified-cache')
        if (idx >= 0 && idx + 1 < args.size()) {
            println "VERIFIED_CACHE_FILE=" + new File(args[idx + 1]).name
        }
    }
}
""",
            )
            kit.write(os.path.join(repo, "settings.gradle"), "rootProject.name = 'probe'\n")
            kit.write(
                os.path.join(repo, "src/acceptanceTest/resources/features/sample.feature"),
                "# language: ru\nФункция: Проба\n  Структура сценария: Плюс\n    Дано число <x>\n    Примеры:\n      | x |\n      | 1 |\n",
            )
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "base")

            def base_env(extra_env=None):
                env = {k: v for k, v in os.environ.items()
                       if not k.startswith(("CI", "GITHUB_ACTIONS", "GAUNTLET_"))}
                env.update(HOME=home, XDG_CONFIG_HOME=xdg, GRADLE_USER_HOME=guh, GAUNTLET_DOCKER="off")
                if extra_env:
                    env.update(extra_env)
                return env

            def run_gradle(*args, cwd=repo, extra_env=None):
                return kit.run(
                    [gradle_bin, "-Dorg.gradle.jvmargs=-Xmx512m", "--offline", "--console=plain", *args],
                    cwd=cwd,
                    env=base_env(extra_env),
                )

            try:
                # 1. Invalid -Pgauntlet.pitThreads values fail closed immediately
                for bad in ("0", "-3", "abc"):
                    with self.subTest(bad=bad):
                        r_bad = run_gradle("gauntletInfo", f"-Pgauntlet.pitThreads={bad}")
                        self.assertNotEqual(r_bad.code, 0, r_bad)
                        self.assertIn("gauntlet: pit.threads", r_bad.out)
                        self.assertIn("must be a positive integer (>= 1)", r_bad.out)

                # 2. Baseline stamp without -Pgauntlet.pitThreads vs with -Pgauntlet.pitThreads=7:
                #    pitThreads resolves to 7 while gherkinMutants --verified-cache <envStamp>.tsv stays IDENTICAL!
                r_base = run_gradle("gauntletInfo", "gherkinMutants", "-x", "acceptanceTest", "-Pgauntlet.scope=all")
                self.assertEqual(r_base.code, 0, r_base)
                self.assertIn("pit.threads=4", r_base.out)
                stamp_base = [l.split("=", 1)[1] for l in r_base.out.splitlines() if l.startswith("VERIFIED_CACHE_FILE=")][0]
                # Seed a verified-features TSV file under stamp_base and ensure -Pgauntlet.pitThreads=7 does NOT wipe it
                vf_file = os.path.join(repo, "build", "gherkin-mutation", "verified-features", stamp_base)
                kit.write(vf_file, "# verified\n")

                r_pit7 = run_gradle("gauntletInfo", "gherkinMutants", "-x", "acceptanceTest",
                                    "-Pgauntlet.scope=all", "-Pgauntlet.pitThreads=7")
                self.assertEqual(r_pit7.code, 0, r_pit7)
                self.assertIn("pit.threads=7", r_pit7.out)
                stamp_pit7 = [l.split("=", 1)[1] for l in r_pit7.out.splitlines() if l.startswith("VERIFIED_CACHE_FILE=")][0]
                self.assertEqual(stamp_base, stamp_pit7,
                                 "-Pgauntlet.pitThreads must not invalidate gherkinMutation verified-features envStamp")
                self.assertTrue(os.path.isfile(vf_file), "verified-features/<envStamp>.tsv was wiped by -Pgauntlet.pitThreads")

                # 3. Manual override exceeding safe memory ceiling (computed cap + 1, independent of host RAM) logs WARNING
                hs_script = os.path.join(repo, "gauntlet", "hooks", "host_sizing.py")
                r_cap = kit.run([sys.executable, "-I", "-B", hs_script, "--project-dir", repo, "--json"], env=base_env())
                self.assertEqual(r_cap.code, 0, r_cap)
                mem_cap = json.loads(r_cap.out)["budgets"]["memory_cap_gherkin_shards"]
                over_shards = max(1, mem_cap + 1)
                r_warn = run_gradle("gherkinMutants", "-x", "acceptanceTest",
                                    "-Pgauntlet.scope=all", f"-Pgauntlet.gherkinShards={over_shards}")
                self.assertEqual(r_warn.code, 0, r_warn)
                self.assertIn(f"gauntlet: WARNING: gherkin.shards={over_shards}", r_warn.out)

                # 4. Host profile in <git-common-dir>/gauntlet-hook/host.properties is picked up in a linked git worktree,
                #    printed by gauntletInfo, and ignored when CI=true
                wt = os.path.join(tmp, "wt-gradle")
                git(repo, "worktree", "add", "-q", "-b", "feat/wt", wt, "main")
                kit.write(os.path.join(repo, ".git", "gauntlet-hook", "host.properties"),
                          "gherkin.shards=2\npit.threads=9\n")
                r_wt = run_gradle("gauntletInfo", cwd=wt)
                self.assertEqual(r_wt.code, 0, r_wt)
                self.assertIn("gherkin.shards=2", r_wt.out)
                self.assertIn("pit.threads=9", r_wt.out)

                r_ci = run_gradle("--no-daemon", "gauntletInfo", cwd=wt, extra_env={"GITHUB_ACTIONS": "true"})
                self.assertEqual(r_ci.code, 0, r_ci)
                self.assertIn("gherkin.shards=1", r_ci.out)
                self.assertIn("pit.threads=4", r_ci.out)

                # 5. When both alias (gauntlet.pitThreads) and canonical key (pit.threads) appear in the same host.properties
                #    in either line order, Gradle and host_sizing.py both pick the canonical key deterministically and warn
                for content in ("gauntlet.pitThreads=2\npit.threads=4\n", "pit.threads=4\ngauntlet.pitThreads=2\n"):
                    with self.subTest(content=content.strip()):
                        kit.write(os.path.join(repo, ".git", "gauntlet-hook", "host.properties"), content)
                        r_g = run_gradle("gauntletInfo", cwd=wt)
                        self.assertEqual(r_g.code, 0, r_g)
                        self.assertIn("pit.threads=4", r_g.out)
                        r_py = kit.run([sys.executable, "-I", "-B", hs_script, "--project-dir", wt, "--no-docker", "--json"],
                                       env=base_env())
                        self.assertEqual(r_py.code, 0, r_py)
                        py_json = json.loads(r_py.out)
                        self.assertEqual(py_json["effective"]["pitThreads"], 4)
                        self.assertTrue(any("Conflicting keys" in w for w in py_json["warnings"]), py_json["warnings"])

                # 6. Background properties in GRADLE_USER_HOME/gradle.properties (including an invalid
                #    gauntlet.gherkinSlowTop=not-a-number that would crash configuration if read via findProperty!)
                #    must NOT override host.properties or gauntlet.properties defaults, empty -Pgauntlet.gherkinSlowTop=
                #    must fall back to gherkin.slowTop, invalid CLI -Pgauntlet.gherkinSlowTop=abc must fail immediately,
                #    and composite `includeBuild` must honour root CLI -P flags via rootGradle.
                kit.write(
                    os.path.join(guh, "gradle.properties"),
                    "gauntlet.gherkinShards=99\ngauntlet.pitThreads=99\ngauntlet.gherkinSlowTop=not-a-number\n"
                    "gherkin.shards=88\npit.threads=88\n",
                )
                kit.write(os.path.join(repo, ".git", "gauntlet-hook", "host.properties"),
                          "gherkin.shards=2\npit.threads=9\n")
                r_guh_host = run_gradle("gauntletInfo", cwd=wt)
                self.assertEqual(r_guh_host.code, 0, r_guh_host)
                self.assertIn("gherkin.shards=2", r_guh_host.out)
                self.assertIn("pit.threads=9", r_guh_host.out)
                self.assertNotIn("gherkin.shards=99", r_guh_host.out)
                self.assertNotIn("pit.threads=99", r_guh_host.out)

                r_guh_cli = run_gradle(
                    "gauntletInfo",
                    "-Pgauntlet.gherkinShards=3",
                    "-Pgauntlet.pitThreads=6",
                    "-Pgauntlet.gherkinSlowTop=",
                    cwd=wt,
                    extra_env={"GITHUB_ACTIONS": "true"},
                )
                self.assertEqual(r_guh_cli.code, 0, r_guh_cli)
                self.assertIn("gherkin.shards=3", r_guh_cli.out)
                self.assertIn("pit.threads=6", r_guh_cli.out)

                r_bad_slow = run_gradle("gauntletInfo", "-Pgauntlet.gherkinSlowTop=abc", cwd=wt)
                self.assertNotEqual(r_bad_slow.code, 0, r_bad_slow)
                self.assertIn("gherkin.slowTop 'abc' must be a non-negative integer", r_bad_slow.out)

                # Composite build via includeBuild: root CLI -P flags reach the included build via rootGradle
                comp_dir = os.path.join(tmp, "composite-root")
                kit.write(os.path.join(comp_dir, "settings.gradle"),
                          f"rootProject.name = 'umbrella'\nincludeBuild({repo!r})\n")
                kit.write(os.path.join(comp_dir, "build.gradle"), "// composite root\n")
                included_name = os.path.basename(repo)
                r_comp = run_gradle(
                    f":{included_name}:gauntletInfo",
                    "-Pgauntlet.gherkinShards=3",
                    "-Pgauntlet.pitThreads=6",
                    cwd=comp_dir,
                    extra_env={"GITHUB_ACTIONS": "true"},
                )
                self.assertEqual(r_comp.code, 0, r_comp)
                self.assertIn("gherkin.shards=3", r_comp.out)
                self.assertIn("pit.threads=6", r_comp.out)

                r_comp_bad = run_gradle(f":{included_name}:gauntletInfo", "-Pgauntlet.pitThreads=abc", cwd=comp_dir)
                self.assertNotEqual(r_comp_bad.code, 0, r_comp_bad)
                self.assertIn("pit.threads 'abc' must be a positive integer", r_comp_bad.out)

                os.remove(os.path.join(repo, ".git", "gauntlet-hook", "host.properties"))
                r_guh_default = run_gradle("gauntletInfo")
                self.assertEqual(r_guh_default.code, 0, r_guh_default)
                self.assertIn("gherkin.shards=1", r_guh_default.out)
                self.assertIn("pit.threads=4", r_guh_default.out)

                # 7. Updating build/gauntlet/gherkin-feature-timings.tsv must NOT alter computeMutantEnvStamp
                kit.write(vf_file, "# verified\n")
                kit.write(
                    os.path.join(repo, "build", "gauntlet", "gherkin-feature-timings.tsv"),
                    "src/acceptanceTest/resources/features/sample.feature\t12.500000\t3\n",
                )
                r_timings = run_gradle("gherkinMutants", "-x", "acceptanceTest", "-Pgauntlet.scope=all")
                self.assertEqual(r_timings.code, 0, r_timings)
                stamp_timings = [l.split("=", 1)[1] for l in r_timings.out.splitlines() if l.startswith("VERIFIED_CACHE_FILE=")][0]
                self.assertEqual(stamp_base, stamp_timings,
                                 "gherkin-feature-timings.tsv must not alter computeMutantEnvStamp")
                self.assertTrue(os.path.isfile(vf_file),
                                "verified-features/<envStamp>.tsv must survive gherkin-feature-timings.tsv updates")
            finally:
                subprocess.run(
                    [gradle_bin, "--stop"],
                    env=dict(os.environ, GRADLE_USER_HOME=guh),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )


if __name__ == "__main__":
    unittest.main()
