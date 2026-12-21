"""One registry of commands. Menus, buttons, the CLI, the control channel and MCP all run commands from here."""
from dataclasses import dataclass

REGISTRY: dict = {}
_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


@dataclass(frozen=True)
class Command:
    id: str  # "graph.format"
    doc: str  # one sentence, shown to agents
    params: dict  # JSON-Schema "properties"
    required: tuple
    fn: callable  # fn(win, **params) -> dict | None
    title: str = ""  # menu text, when the command is a UI action
    shortcut: str = ""  # "Ctrl+Shift+F"; may be comma separated
    mutates: bool = True


class CommandError(Exception):
    """code: unknown_command | invalid_params | failed"""

    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def command(id, doc, params=None, required=(), title="", shortcut="", mutates=True):
    def deco(fn):
        if id in REGISTRY:
            raise ValueError(f"duplicate command {id}")
        REGISTRY[id] = Command(id, doc, params or {}, tuple(required), fn, title, shortcut, mutates)
        return fn
    return deco


def _check(cmd, name, value):
    spec = cmd.params[name]
    want = spec.get("type")
    if want:
        ok = isinstance(value, _TYPES[want]) and not (want in ("integer", "number") and isinstance(value, bool))
        if not ok:
            raise CommandError("invalid_params", f"{cmd.id}: '{name}' must be {want}")
        if want == "array" and "items" in spec:
            item = spec["items"].get("type")
            if item and not all(isinstance(v, _TYPES[item]) for v in value):
                raise CommandError("invalid_params", f"{cmd.id}: '{name}' items must be {item}")
    if "enum" in spec and value not in spec["enum"]:
        raise CommandError("invalid_params", f"{cmd.id}: '{name}' must be one of {spec['enum']}")


def run(win, id, params=None) -> dict:
    load_all()
    cmd = REGISTRY.get(id)
    if cmd is None:
        raise CommandError("unknown_command", f"unknown command {id!r}; try commands.list")
    params = params or {}
    if not isinstance(params, dict):
        raise CommandError("invalid_params", f"{id}: params must be an object")
    extra = sorted(set(params) - set(cmd.params))
    if extra:
        raise CommandError("invalid_params", f"{id}: unknown params {extra}; allowed {sorted(cmd.params)}")
    missing = [k for k in cmd.required if k not in params]
    if missing:
        raise CommandError("invalid_params", f"{id}: missing params {missing}")
    for k, v in params.items():
        _check(cmd, k, v)
    try:
        return cmd.fn(win, **params) or {}
    except CommandError:
        raise
    except Exception as exc:
        raise CommandError("failed", f"{type(exc).__name__}: {exc}") from exc


def schema(cmd) -> dict:
    return {"type": "object", "properties": cmd.params, "required": list(cmd.required)}


def describe() -> list:
    load_all()
    return [{"id": c.id, "doc": c.doc, "title": c.title, "shortcut": c.shortcut, "params": schema(c),
             "mutates": c.mutates} for c in sorted(REGISTRY.values(), key=lambda c: c.id)]


def load_all():
    # a plain import: PyInstaller cannot see modules imported by name, so the frozen app would lack it
    import app.agent.commands  # noqa: F401
