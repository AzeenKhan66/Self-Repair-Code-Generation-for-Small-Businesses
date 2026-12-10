import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4
from backend.srds.workflow.project_stream import report_progress

SANDBOX_IMAGE = "node:24-bookworm"
MAX_REPAIRS = 3
RULE_TESTS = {
    "unique_slot": "const book = createBooking(); book('slot-1'); assert.throws(() => book('slot-1'));",
    "unique_sku": "const catalog = createCatalog(); catalog('A1'); assert.throws(() => catalog('A1'));",
    "nonnegative_stock": "const adjust = createStock(4); assert.throws(() => adjust(-5)); assert.equal(adjust(-4), 0);",
}


class SandboxError(Exception):
    pass


def generated_core(applied):
    checks = {
        "unique_slot": "if (slots.has(slot)) throw new Error('Slot already booked');",
        "unique_sku": "if (products.has(sku)) throw new Error('SKU already exists');",
        "nonnegative_stock": "if (quantity + delta < 0) throw new Error('Insufficient stock');",
    }
    guards = {rule: text if rule in applied else "" for rule, text in checks.items()}
    return f"""
export function createBooking() {{
  const slots = new Set();
  return slot => {{
    {guards['unique_slot']}
    slots.add(slot);
    return slot;
  }};
}}

export function createCatalog() {{
  const products = new Set();
  return sku => {{
    {guards['unique_sku']}
    products.add(sku);
    return sku;
  }};
}}

export function createStock(initial) {{
  let quantity = initial;
  return delta => {{
    {guards['nonnegative_stock']}
    quantity += delta;
    return quantity;
  }};
}}
""".lstrip()


def tagged_tests(rules):
    cases = []
    for rule, requirement_ids in rules.items():
        metadata = json.dumps({"rule": rule, "requirement_ids": requirement_ids})
        cases.append(f"run({metadata}, () => {{ {RULE_TESTS[rule]} }});")
    return (
        'import assert from "node:assert/strict";\n'
        'import { createBooking, createCatalog, createStock } from "./core.mjs";\n'
        'const results = [];\n'
        'function run(metadata, check) {\n'
        '  try { check(); results.push({...metadata, passed: true}); }\n'
        '  catch (error) { results.push({...metadata, passed: false, error: error.message}); }\n'
        '}\n'
        + "\n".join(cases)
        + '\nconsole.log(JSON.stringify(results));\n'
    )


def run_sandbox(code, tests):
    name = f"srds-validation-{uuid4().hex}"
    with TemporaryDirectory(prefix="srds-sandbox-") as folder:
        root = Path(folder).resolve()
        (root / "core.mjs").write_text(code, encoding="utf-8")
        (root / "test.mjs").write_text(tests, encoding="utf-8")
        command = [
            "docker", "run", "--rm", "--pull", "never", "--name", name,
            "--network", "none", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--user", "1000:1000",
            "--pids-limit", "64", "--memory", "256m", "--cpus", "1",
            "--mount", f"type=bind,source={root},target=/work,readonly",
            SANDBOX_IMAGE, "node", "/work/test.mjs",
        ]
        try:
            process = subprocess.run(command, capture_output=True, text=True, timeout=20, check=False)
        except FileNotFoundError:
            raise SandboxError("Docker is unavailable. Start Docker Desktop and retry.") from None
        except subprocess.TimeoutExpired:
            try:
                subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=5, check=False)
            except (OSError, subprocess.TimeoutExpired):
                pass
            raise SandboxError("The Docker sandbox timed out.") from None
        if process.returncode:
            raise SandboxError("The Docker sandbox could not start. Check Docker Desktop and the local node:24-bookworm image.")
        try:
            return json.loads(process.stdout)
        except ValueError:
            raise SandboxError("The sandbox returned an unreadable test report.") from None


def validate_build(architecture, requirements, sandbox=run_sandbox):
    report_progress("Mapping confirmed requirements to supported sandbox tests.")
    rules = {}
    for constraint in architecture.get("constraints", []):
        rule = constraint.get("code")
        if rule in RULE_TESTS:
            ids = rules.setdefault(rule, [])
            ids.extend(item for item in constraint["requirement_ids"] if item not in ids)

    covered = set()
    if not rules:
        return {"status": "no_mapped_tests", "runs": [], "repair_cycles": 0, "covered_requirements": [],
                "confirmed_requirements": len(requirements)}

    expected = set(rules)
    applied = set()
    runs = []
    tests = tagged_tests(rules)
    for cycle in range(MAX_REPAIRS + 1):
        code = generated_core(applied)
        report_progress(f"Running tests after repair {cycle}." if cycle else "Running the initial tests in Docker.")
        results = sandbox(code, tests)
        if not isinstance(results, list) or not all(isinstance(row, dict) for row in results):
            raise SandboxError("The sandbox returned an invalid test report.")
        if len(results) != len(expected) or {row.get("rule") for row in results} != expected:
            raise SandboxError("The sandbox report is missing expected tests.")
        failures = [row["rule"] for row in results if row.get("passed") is not True]
        report_progress(f"Sandbox returned {len(results) - len(failures)} of {len(results)} passing tests.")
        uncovered = {item for rule in failures for item in rules[rule]}
        covered = {item for ids in rules.values() for item in ids} - uncovered
        runs.append({"cycle": cycle, "results": results})
        repairable = next((rule for rule in failures if rule not in applied), None)
        if not failures or cycle >= MAX_REPAIRS or repairable is None:
            break
        applied.add(repairable)
        report_progress(f"Applying targeted repair: {repairable.replace('_', ' ')}.")
        runs[-1]["repair_applied"] = repairable

    return {
        "status": "failed" if failures else "passed",
        "runs": runs,
        "repair_cycles": len(runs) - 1,
        "covered_requirements": sorted(covered),
        "confirmed_requirements": len(requirements),
        "files": {"core.mjs": code, "test.mjs": tests},
    }
