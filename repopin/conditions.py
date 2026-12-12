"""Compare a cited integer assignment with a new expression wrapping its old RHS.

No imports from, or execution of, the target repository. The symbolic input is
the value produced by the original expression, not a model of the entire program.
"""
import ast
from hashlib import sha256
import operator

OPS = {"==": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le,
       ">": operator.gt, ">=": operator.ge}
FIELDS = {"path", "line", "low", "high", "op", "value"}
SCOPE = ("Local integer assignment only. Assumes this line is reached, the original "
         "expression yields a plain integer in the supplied range, and min/max are "
         "pure builtins. No claim about reachability, other code or actual execution.")


def fingerprint(expr):
    return sha256(ast.dump(expr, include_attributes=False).encode()).hexdigest()


def assignment(project, path, line):
    doc = project.docs.get(path)
    if not doc or not path.endswith(".py") or not 1 <= line <= len(doc.lines):
        raise ValueError("Expected an indexed Python assignment")
    if len(doc.lines[line-1]) > 2000:
        raise ValueError("Assignment too long")
    try:
        tree = ast.parse("\n".join(doc.lines))
    except (ValueError, SyntaxError, RecursionError) as exc:
        raise ValueError("File could not be parsed") from exc
    statements = [s for s in ast.walk(tree) if isinstance(s, ast.stmt) and s.lineno == line]
    if len(statements) != 1 or not isinstance(statements[0], ast.Assign):
        raise ValueError("Select one simple Python assignment on its own line")
    stmt = statements[0]
    if stmt.end_lineno != line or len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
        raise ValueError("Expected a single-line assignment to a name")
    if sum(1 for _ in ast.walk(stmt.value)) > 64:
        raise ValueError("Expression too complex")
    # Do not silently apply a previous assumption to a different enclosing function.
    surrounding = doc.lines[:line-1] + [doc.lines[line-1][:stmt.col_offset]] + doc.lines[line:]
    return stmt.targets[0].id, stmt.value, sha256("\n".join(surrounding).encode()).hexdigest()


def capture(project, rule, evidence):
    if not isinstance(rule, dict) or set(rule) != FIELDS:
        raise ValueError("condition needs path, line, low, high, op and value")
    keys = ("line", "low", "high") if rule["value"] == "old" else ("line", "low", "high", "value")
    if not all(type(rule[k]) is int and abs(rule[k]) <= 10**12 for k in keys):
        raise ValueError("Use bounded integer conditions")
    path, line, low, high = (rule[k] for k in ("path", "line", "low", "high"))
    if not isinstance(path, str) or not isinstance(rule["op"], str) or rule["op"] not in OPS or low > high:
        raise ValueError("Invalid condition path, comparison or range")
    if not any(r["path"] == path and r["start"] <= line <= r["end"] for r in evidence):
        raise ValueError("The condition must directly cite the assignment line")
    # A comparison against one constant can only change at the threshold.
    same = rule["value"] == "old"
    probes = {low, high} if same else {low, high, min(high, max(low, rule["value"]))}
    if not all(OPS[rule["op"]](x, x if same else rule["value"]) for x in probes):
        raise ValueError("The old property must hold over all supplied values")
    name, expr, context = assignment(project, path, line)
    return dict(rule=rule, target=name, expression=fingerprint(expr), context=context)


def translate(expr, saved, x, z3):
    """Accept only one appearance of the unchanged expression plus integer operations."""
    if fingerprint(expr) == saved["expression"]:
        return x, 1
    if isinstance(expr, ast.Constant) and type(expr.value) is int and abs(expr.value) <= 10**12:
        return z3.IntVal(expr.value, ctx=x.ctx), 0
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.USub):
        val, count = translate(expr.operand, saved, x, z3)
        return -val, count
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Add, ast.Sub)):
        a, n = translate(expr.left, saved, x, z3)
        b, m = translate(expr.right, saved, x, z3)
        return (a+b if isinstance(expr.op, ast.Add) else a-b), n+m
    if (isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name)
            and expr.func.id in ("min", "max") and len(expr.args) == 2 and not expr.keywords):
        a, n = translate(expr.args[0], saved, x, z3)
        b, m = translate(expr.args[1], saved, x, z3)
        return z3.If(a <= b if expr.func.id == "min" else a >= b, a, b), n+m
    raise ValueError("Unsupported wrapper or original expression not found")


def compare(project, saved):
    rule = saved["rule"]
    base = dict(condition=rule, target=saved["target"], scope=SCOPE, runtime_verified=False)
    try:
        import z3
    except (ImportError, OSError):
        return dict(base, status="unknown", reason="Install the reasoning extra for Z3")
    try:
        name, expr, context = assignment(project, rule["path"], rule["line"])
        if name != saved["target"] or context != saved["context"]:
            return dict(base, status="unknown", reason="Assignment target or surrounding file changed")
        ctx = z3.Context()
        x = z3.Int("original_result", ctx=ctx)
        y, count = translate(expr, saved, x, z3)
        if count != 1:
            return dict(base, status="unknown", reason="Expected exactly one copy of the old expression")
        solver = z3.Solver(ctx=ctx)
        solver.set(timeout=150)
        solver.add(x >= rule["low"], x <= rule["high"])
        holds = OPS[rule["op"]](y, x if rule["value"] == "old" else rule["value"])
        bad = solver.check(z3.Not(holds))
        if bad == z3.unsat:
            return dict(base, status="preserved", coverage="all")
        if bad != z3.sat:
            return dict(base, status="unknown", reason=solver.reason_unknown())
        model = solver.model()
        witness = dict(old=model.eval(x).as_long(), new=model.eval(y).as_long())
        good = solver.check(holds)
        coverage = "some" if good == z3.sat else "none" if good == z3.unsat else "unknown"
        return dict(base, status="counterexample", witness=witness, coverage=coverage)
    except (ValueError, RecursionError, z3.Z3Exception) as error:
        return dict(base, status="unknown", reason=str(error)[:160])
