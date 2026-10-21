"""Safe KPI formula language: parsed with `ast` against a node whitelist, evaluated with pandas.

Names are role ids. Aggregates (`sum, mean, median, min, max, count, count_distinct, share`) take a row-level
expression and an optional `where=<condition>` filter; NaN rows are excluded, never treated as 0.
"""
import ast
import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

AGGREGATES = frozenset({"sum", "mean", "median", "min", "max", "count", "count_distinct", "share"})
_ARITH = (ast.Add, ast.Sub, ast.Mult, ast.Div)
_CMP = {
    ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b, ast.Lt: lambda a, b: a < b,
    ast.LtE: lambda a, b: a <= b, ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a >= b,
}
_ORDERING = (ast.Lt, ast.LtE, ast.Gt, ast.GtE)
_TRUE = {"true", "yes", "y", "t", "1"}
_FALSE = {"false", "no", "n", "f", "0"}


class FormulaError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Formula:
    text: str
    tree: ast.Expression
    roles: frozenset[str]


# --- parsing / static validation ------------------------------------------------------------------------------
# kinds: "const" (literal), "row" (per-row expression), "scalar" (aggregate result)

def _combine(*kinds: str) -> str:
    if "row" in kinds:
        return "row"
    return "scalar" if "scalar" in kinds else "const"


def _check(node: ast.AST, roles: set[str]) -> str:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (bool, int, float, str)):
            return "const"
        raise FormulaError("unsupported literal")
    if isinstance(node, ast.Name):
        roles.add(node.id)
        return "row"
    if isinstance(node, ast.BinOp) and isinstance(node.op, _ARITH):
        return _combine(_check(node.left, roles), _check(node.right, roles))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.Not)):
        return _check(node.operand, roles)
    if isinstance(node, ast.BoolOp):
        return _combine(*(_check(v, roles) for v in node.values))
    if isinstance(node, ast.Compare):
        if len(node.ops) != 1 or type(node.ops[0]) not in _CMP:
            raise FormulaError("unsupported comparison")
        return _combine(_check(node.left, roles), _check(node.comparators[0], roles))
    if isinstance(node, ast.Call):
        return _check_call(node, roles)
    raise FormulaError(f"unsupported syntax: {type(node).__name__}")


def _check_call(node: ast.Call, roles: set[str]) -> str:
    if not isinstance(node.func, ast.Name) or node.func.id not in AGGREGATES:
        raise FormulaError("unknown function")
    name = node.func.id
    if len(node.keywords) > 1 or any(k.arg != "where" for k in node.keywords):
        raise FormulaError("only the 'where' keyword is allowed")
    if len(node.args) > 1 or (not node.args and name != "count"):
        raise FormulaError(f"{name}() takes one argument")
    for arg in node.args:
        if _check(arg, roles) != "row":
            raise FormulaError(f"{name}() needs a column expression")
    for kw in node.keywords:
        if _check(kw.value, roles) != "row":
            raise FormulaError("where= needs a column condition")
    return "scalar"


def parse_formula(text: str) -> Formula:
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except RecursionError:
        raise FormulaError("formula too complex") from None
    except (SyntaxError, ValueError):
        raise FormulaError("invalid syntax") from None
    roles: set[str] = set()
    try:
        kind = _check(tree.body, roles)
    except RecursionError:
        raise FormulaError("formula too complex") from None
    if kind == "row":
        raise FormulaError("formula must be an aggregate, e.g. sum(revenue)")
    return Formula(text=text, tree=tree, roles=frozenset(roles))


# --- evaluation -----------------------------------------------------------------------------------------------

def _num(value):
    return pd.to_numeric(value, errors="coerce") if isinstance(value, pd.Series) else value


def _as_bool(series: pd.Series) -> pd.Series:
    """Nullable boolean view of a column or condition; unknown values stay NA."""
    if pd.api.types.is_bool_dtype(series):
        return series.astype("boolean")
    if pd.api.types.is_numeric_dtype(series):
        return (series != 0).astype("boolean").where(series.notna())
    lowered = series.astype("string").str.strip().str.lower()
    out = pd.Series(pd.NA, index=series.index, dtype="boolean")
    out[lowered.isin(_TRUE).fillna(False).astype(bool)] = True
    out[lowered.isin(_FALSE).fillna(False).astype(bool)] = False
    return out


def _compare(op_type, left, right):
    is_l, is_r = isinstance(left, pd.Series), isinstance(right, pd.Series)
    if not is_l and not is_r:
        return bool(_CMP[op_type](left, right))
    idx = (left if is_l else right).index
    if op_type in _ORDERING:
        left, right = _num(left), _num(right)
    valid = pd.Series(True, index=idx)
    for side in (left, right):
        if isinstance(side, pd.Series):
            valid &= side.notna()
    result = pd.Series(_CMP[op_type](left, right), index=idx)
    return result.astype("boolean").where(valid)


def _divide(left, right):
    left, right = _num(left), _num(right)
    if isinstance(right, pd.Series):
        return left / right.where(right != 0)  # rows with a zero divisor drop out as NaN
    if right == 0:
        raise FormulaError("division by zero")
    return left / right


def _finite(value) -> float:
    value = float(value)
    if not math.isfinite(value):
        raise FormulaError("no data")
    return value


class _Evaluator:
    def __init__(self, df: pd.DataFrame, role_columns: dict[str, str]):
        self.df, self.role_columns = df, role_columns

    def node(self, node: ast.AST):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            col = self.role_columns.get(node.id)
            if col is None or col not in self.df.columns:
                raise FormulaError(f"missing role {node.id}")
            return self.df[col]
        if isinstance(node, ast.BinOp):
            return self.binop(node)
        if isinstance(node, ast.UnaryOp):
            value = self.node(node.operand)
            if isinstance(node.op, ast.USub):
                return -_num(value)
            return (~_as_bool(value)) if isinstance(value, pd.Series) else (not value)
        if isinstance(node, ast.BoolOp):
            return self.boolop(node)
        if isinstance(node, ast.Compare):
            return _compare(type(node.ops[0]), self.node(node.left), self.node(node.comparators[0]))
        if isinstance(node, ast.Call):
            return self.aggregate(node)
        raise FormulaError("unsupported syntax")  # unreachable after parse_formula

    def binop(self, node: ast.BinOp):
        left, right = self.node(node.left), self.node(node.right)
        if isinstance(node.op, ast.Div):
            return _divide(left, right)
        left, right = _num(left), _num(right)
        if isinstance(node.op, ast.Add):
            return left + right
        return left - right if isinstance(node.op, ast.Sub) else left * right

    def boolop(self, node: ast.BoolOp):
        values = [self.node(v) for v in node.values]
        is_and = isinstance(node.op, ast.And)
        if not any(isinstance(v, pd.Series) for v in values):
            return all(values) if is_and else any(values)
        bools = [_as_bool(v) if isinstance(v, pd.Series) else bool(v) for v in values]
        out = bools[0]
        for b in bools[1:]:
            out = (out & b) if is_and else (out | b)
        return out

    def aggregate(self, node: ast.Call) -> float:
        name = node.func.id
        keep = None
        if node.keywords:
            keep = _as_bool(self.node(node.keywords[0].value)).fillna(False).astype(bool)
        if not node.args:  # count()
            return float(len(self.df) if keep is None else int(keep.sum()))
        arg = self.node(node.args[0])
        if keep is not None:
            arg = arg[keep]
        if name == "count":
            return float(arg.notna().sum())
        if name == "count_distinct":
            return float(arg.dropna().nunique())
        if name == "share":
            flags = _as_bool(arg).dropna()
            if flags.empty:
                raise FormulaError("no data")
            return _finite(flags.astype(float).mean())
        values = pd.to_numeric(arg, errors="coerce").dropna().astype(float)
        if values.empty:
            raise FormulaError("no data")  # never a fabricated 0
        if name == "sum":
            return _finite(values.sum())
        return _finite({"mean": np.mean, "median": np.median, "min": np.min, "max": np.max}[name](values))


_EVAL_ERRORS = (TypeError, ValueError, OverflowError, ZeroDivisionError, KeyError, RecursionError)


def _calls(node: ast.AST) -> list[ast.Call]:
    return [n for n in ast.walk(node) if isinstance(n, ast.Call)]


def is_pure_count(formula: Formula) -> bool:
    """A bare count(...): zero matching rows is a real answer (0), not missing data."""
    body = formula.tree.body
    return isinstance(body, ast.Call) and isinstance(body.func, ast.Name) and body.func.id == "count"


def matched_mask(formula: Formula, df: pd.DataFrame, role_columns: dict[str, str]) -> pd.Series:
    """Rows backing a value: those passing the `where=` filters (all rows if any aggregate is unfiltered) with a
    non-null value in every column the formula uses."""
    ev = _Evaluator(df, role_columns)
    try:
        keep = pd.Series(False, index=df.index)
        unfiltered = False
        for call in _calls(formula.tree.body):
            if call.keywords:
                keep |= _as_bool(ev.node(call.keywords[0].value)).fillna(False).astype(bool)
            else:
                unfiltered = True
        if unfiltered:
            keep = pd.Series(True, index=df.index)
        used = list(dict.fromkeys(role_columns[r] for r in formula.roles))
        if used:
            keep &= df[used].notna().all(axis=1)
        return keep
    except FormulaError:
        raise
    except _EVAL_ERRORS:
        raise FormulaError("evaluation error") from None


def matched_rows(formula: Formula, df: pd.DataFrame, role_columns: dict[str, str]) -> int:
    return int(matched_mask(formula, df, role_columns).sum())


def evaluate(formula: Formula, df: pd.DataFrame, role_columns: dict[str, str]) -> float:
    try:
        result = _Evaluator(df, role_columns).node(formula.tree.body)
    except FormulaError:
        raise
    except _EVAL_ERRORS:
        raise FormulaError("evaluation error") from None
    if isinstance(result, pd.Series):
        raise FormulaError("formula must be an aggregate")
    try:
        return _finite(result)
    except _EVAL_ERRORS:
        raise FormulaError("evaluation error") from None
