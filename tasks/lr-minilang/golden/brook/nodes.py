"""Syntax tree nodes."""

from dataclasses import dataclass, field


@dataclass
class Node:
    line: int


# ---- expressions -------------------------------------------------------


@dataclass
class Literal(Node):
    value: object


@dataclass
class Name(Node):
    name: str


@dataclass
class Unary(Node):
    op: str
    operand: Node


@dataclass
class Binary(Node):
    op: str
    left: Node
    right: Node


@dataclass
class Compare(Node):
    op: str
    left: Node
    right: Node


@dataclass
class Logical(Node):
    op: str
    left: Node
    right: Node


@dataclass
class Call(Node):
    callee: Node
    args: list


@dataclass
class Index(Node):
    target: Node
    index: Node


@dataclass
class Slice(Node):
    target: Node
    start: Node | None
    stop: Node | None


@dataclass
class ListLit(Node):
    items: list


@dataclass
class MapLit(Node):
    pairs: list


@dataclass
class FnExpr(Node):
    params: list
    body: list
    name: str = "<anonymous>"


# ---- statements --------------------------------------------------------


@dataclass
class Let(Node):
    name: str
    value: Node
    const: bool = False


@dataclass
class Assign(Node):
    name: str
    op: str | None
    value: Node


@dataclass
class IndexAssign(Node):
    target: Node
    index: Node
    op: str | None
    value: Node


@dataclass
class ExprStmt(Node):
    expr: Node


@dataclass
class If(Node):
    branches: list
    else_body: list | None


@dataclass
class While(Node):
    cond: Node
    body: list


@dataclass
class For(Node):
    var: str
    iterable: Node
    body: list


@dataclass
class Break(Node):
    pass


@dataclass
class Continue(Node):
    pass


@dataclass
class Return(Node):
    value: Node | None


@dataclass
class FnDecl(Node):
    name: str
    params: list
    body: list


@dataclass
class Block(Node):
    body: list


@dataclass
class Program(Node):
    body: list = field(default_factory=list)
