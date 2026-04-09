from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import TextIO

from .core import find_project_root, get_active_workstream, resolve_worktree_root


PROG = "python -m orchestrator"
COMMANDS = (
    "init",
    "state",
    "resolve-model",
    "find-phase",
    "commit",
    "commit-to-subrepo",
    "verify-summary",
    "template",
    "frontmatter",
    "verify",
    "generate-slug",
    "current-timestamp",
    "list-todos",
    "verify-path-exists",
    "config-ensure-section",
    "config-set",
    "config-set-model-profile",
    "config-get",
    "config-new-project",
    "agent-skills",
    "history-digest",
    "phases",
    "roadmap",
    "requirements",
    "phase",
    "milestone",
    "validate",
    "progress",
    "audit-uat",
    "uat",
    "stats",
    "todo",
    "scaffold",
    "phase-plan-index",
    "state-snapshot",
    "summary-extract",
    "websearch",
    "scan-sessions",
    "extract-messages",
    "profile-sample",
    "write-profile",
    "profile-questionnaire",
    "generate-dev-preferences",
    "generate-codex-profile",
    "generate-codex-md",
    "workstream",
)
SKIP_ROOT_RESOLUTION = {
    "generate-slug",
    "current-timestamp",
    "verify-path-exists",
    "verify-summary",
    "template",
    "frontmatter",
}
USAGE = (
    f"usage: {PROG} <command> [args] [--raw] [--pick <field>] [--cwd <path>] [--ws <name>]\n"
    "Commands: "
    + ", ".join(COMMANDS)
)
INIT_SUBCOMMANDS = (
    "execute-phase",
    "new-milestone",
    "plan-phase",
    "new-project",
    "quick",
    "resume",
    "verify-work",
    "phase-op",
    "todos",
    "milestone-op",
    "map-codebase",
    "manager",
    "new-workspace",
    "list-workspaces",
    "remove-workspace",
    "progress",
)
INIT_USAGE = (
    f"usage: {PROG} init <subcommand> [args]\n"
    "Init subcommands: "
    + ", ".join(INIT_SUBCOMMANDS)
)


class CliArgumentError(ValueError):
    pass


@dataclass(frozen=True)
class CommandContext:
    cwd: Path
    raw: bool
    ws: str | None
    stdout: TextIO
    stderr: TextIO
    environ: Mapping[str, str]


Handler = Callable[[Sequence[str], CommandContext], int]


def main(argv: Sequence[str] | None = None) -> int:
    return run_cli(
        sys.argv[1:] if argv is None else argv,
        stdout=sys.stdout,
        stderr=sys.stderr,
        environ=os.environ,
    )


def run_cli(
    argv: Sequence[str],
    *,
    stdout: TextIO,
    stderr: TextIO,
    environ: Mapping[str, str],
    handlers: Mapping[str, Handler] | None = None,
) -> int:
    args = list(argv)
    if not args or any(argument in {"-h", "--help"} for argument in args):
        stdout.write(USAGE + "\n")
        return 0

    cwd = Path.cwd()
    try:
        cwd_value, args = _pop_option(args, "--cwd")
        ws_value, args = _pop_option(args, "--ws")
        pick_field, args = _pop_option(args, "--pick")
    except CliArgumentError as exc:
        return _write_error(stderr, str(exc))

    if cwd_value is not None:
        cwd = Path(cwd_value).expanduser().resolve()
        if not cwd.exists() or not cwd.is_dir():
            return _write_error(stderr, f"Invalid --cwd: {cwd}")

    raw, args = _pop_flag(args, "--raw")

    command = args[0] if args else None
    if command is None:
        stdout.write(USAGE + "\n")
        return 0

    active_ws = ws_value or environ.get("ORCHESTRATOR_WORKSTREAM") or get_active_workstream(cwd)
    if active_ws is not None and not _is_valid_workstream_name(active_ws):
        return _write_error(
            stderr,
            "Invalid workstream name: must be alphanumeric, hyphens, and underscores only",
        )

    if command not in SKIP_ROOT_RESOLUTION:
        cwd = resolve_worktree_root(cwd)
        cwd = find_project_root(cwd)

    context_environ = dict(environ)
    if active_ws:
        context_environ["ORCHESTRATOR_WORKSTREAM"] = active_ws

    context = CommandContext(
        cwd=cwd,
        raw=raw,
        ws=active_ws,
        stdout=stdout,
        stderr=stderr,
        environ=context_environ,
    )
    command_args = args[1:]
    command_handlers = default_handlers() if handlers is None else handlers
    handler = command_handlers.get(command)
    if handler is None:
        return _write_error(stderr, f"Unknown command: {command}")

    if pick_field is None:
        try:
            return _invoke_handler(handler, command_args, context)
        except ValueError as exc:
            return _write_error(stderr, str(exc))

    capture = StringIO()
    capture_context = CommandContext(
        cwd=context.cwd,
        raw=context.raw,
        ws=context.ws,
        stdout=capture,
        stderr=context.stderr,
        environ=context.environ,
    )
    try:
        exit_code = _invoke_handler(handler, command_args, capture_context)
    except ValueError as exc:
        return _write_error(stderr, str(exc))
    captured = capture.getvalue()
    _write_picked_field(stdout, captured, pick_field)
    return exit_code


def default_handlers() -> dict[str, Handler]:
    handlers = {command: _not_implemented(command) for command in COMMANDS}
    handlers["state"] = _handle_state
    handlers["find-phase"] = _handle_find_phase
    handlers["verify-summary"] = _handle_verify_summary
    handlers["template"] = _handle_template
    handlers["frontmatter"] = _handle_frontmatter
    handlers["verify"] = _handle_verify
    handlers["phase-plan-index"] = _handle_phase_plan_index
    handlers["state-snapshot"] = _handle_state_snapshot
    handlers["roadmap"] = _handle_roadmap
    handlers["phases"] = _handle_phases
    handlers["phase"] = _handle_phase
    handlers["validate"] = _handle_validate
    handlers["init"] = _handle_init
    handlers["generate-slug"] = _handle_generate_slug
    handlers["list-todos"] = _handle_list_todos
    return handlers


def _handle_state(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import state
    except ImportError:
        return _not_implemented("state")(args, context)

    if not args:
        return _write_marshaled(context, *state.cmd_state_load(context.cwd, raw=context.raw))

    subcommand = args[0]
    if subcommand == "json":
        return _write_marshaled(context, *state.cmd_state_json(context.cwd, raw=context.raw))
    if subcommand == "get":
        section = args[1] if len(args) > 1 else None
        return _write_marshaled(context, *state.cmd_state_get(context.cwd, section, raw=context.raw))

    return _not_implemented("state")(args, context)


def _handle_find_phase(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import phase
    except ImportError:
        return _not_implemented("find-phase")(args, context)

    if not args:
        return _write_error(context.stderr, "phase identifier required")

    payload = phase.find_phase(context.cwd, args[0])
    return _write_result(context, payload, text_value=payload["directory"])


def _handle_verify_summary(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import verify
    except ImportError:
        return _not_implemented("verify-summary")(args, context)

    summary_path = args[0] if args else None
    check_count = 2
    count_value = _named_arg(args[1:], "--check-count")
    if count_value is not None:
        try:
            check_count = int(count_value)
        except ValueError:
            return _write_error(context.stderr, "Invalid value for --check-count")
    return _write_marshaled(
        context,
        *verify.cmd_verify_summary(context.cwd, summary_path, check_count, raw=context.raw),
    )


def _handle_template(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import template
    except ImportError:
        return _not_implemented("template")(args, context)

    if not args:
        return _write_error(context.stderr, "Unknown template subcommand. Available: select, fill")

    subcommand = args[0]
    if subcommand == "select":
        plan_path = args[1] if len(args) > 1 else None
        return _write_marshaled(context, *template.cmd_template_select(context.cwd, plan_path, raw=context.raw))

    if subcommand == "fill":
        template_type = args[1] if len(args) > 1 else None
        fields_raw = _named_arg(args[2:], "--fields")
        try:
            fields = json.loads(fields_raw) if fields_raw is not None else {}
        except json.JSONDecodeError:
            return _write_error(context.stderr, "Invalid JSON for --fields")

        options = {
            "phase": _named_arg(args[2:], "--phase"),
            "plan": _named_arg(args[2:], "--plan"),
            "name": _named_arg(args[2:], "--name"),
            "type": _named_arg(args[2:], "--type") or "execute",
            "wave": _named_arg(args[2:], "--wave") or "1",
            "fields": fields,
            "ws": context.ws,
        }
        return _write_marshaled(context, *template.cmd_template_fill(context.cwd, template_type, options, raw=context.raw))

    return _write_error(context.stderr, "Unknown template subcommand. Available: select, fill")


def _handle_frontmatter(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import frontmatter
    except ImportError:
        return _not_implemented("frontmatter")(args, context)

    if len(args) < 2:
        return _write_error(context.stderr, "Unknown frontmatter subcommand. Available: get, set, merge, validate")

    subcommand = args[0]
    file_path = args[1]

    if subcommand == "get":
        field = _named_arg(args[2:], "--field")
        return _write_marshaled(
            context,
            *frontmatter.cmd_frontmatter_get(context.cwd, file_path, field=field, raw=context.raw),
        )
    if subcommand == "set":
        field = _named_arg(args[2:], "--field")
        value = _named_arg(args[2:], "--value")
        return _write_marshaled(
            context,
            *frontmatter.cmd_frontmatter_set(context.cwd, file_path, field=field, value=value, raw=context.raw),
        )
    if subcommand == "merge":
        data = _named_arg(args[2:], "--data")
        return _write_marshaled(
            context,
            *frontmatter.cmd_frontmatter_merge(context.cwd, file_path, data=data, raw=context.raw),
        )
    if subcommand == "validate":
        schema = _named_arg(args[2:], "--schema")
        return _write_marshaled(
            context,
            *frontmatter.cmd_frontmatter_validate(context.cwd, file_path, schema_name=schema, raw=context.raw),
        )

    return _write_error(context.stderr, "Unknown frontmatter subcommand. Available: get, set, merge, validate")


def _handle_verify(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import verify
    except ImportError:
        return _not_implemented("verify")(args, context)

    if not args:
        return _write_error(
            context.stderr,
            "Unknown verify subcommand. Available: plan-structure, phase-completeness, references, commits, artifacts, key-links",
        )

    subcommand = args[0]
    if subcommand == "plan-structure":
        file_path = args[1] if len(args) > 1 else None
        return _write_marshaled(context, *verify.cmd_verify_plan_structure(context.cwd, file_path, raw=context.raw))
    if subcommand == "phase-completeness":
        phase = args[1] if len(args) > 1 else None
        return _write_marshaled(context, *verify.cmd_verify_phase_completeness(context.cwd, phase, raw=context.raw))
    if subcommand == "references":
        file_path = args[1] if len(args) > 1 else None
        return _write_marshaled(context, *verify.cmd_verify_references(context.cwd, file_path, raw=context.raw))
    if subcommand == "commits":
        hashes = args[1:]
        return _write_marshaled(context, *verify.cmd_verify_commits(context.cwd, hashes, raw=context.raw))
    if subcommand == "artifacts":
        file_path = args[1] if len(args) > 1 else None
        return _write_marshaled(context, *verify.cmd_verify_artifacts(context.cwd, file_path, raw=context.raw))
    if subcommand == "key-links":
        file_path = args[1] if len(args) > 1 else None
        return _write_marshaled(context, *verify.cmd_verify_key_links(context.cwd, file_path, raw=context.raw))

    return _write_error(
        context.stderr,
        "Unknown verify subcommand. Available: plan-structure, phase-completeness, references, commits, artifacts, key-links",
    )


def _handle_phase_plan_index(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import phase
    except ImportError:
        return _not_implemented("phase-plan-index")(args, context)

    if not args:
        return _write_error(context.stderr, "phase required for phase-plan-index")

    payload = phase.phase_plan_index(context.cwd, args[0])
    return _write_result(context, payload)


def _handle_state_snapshot(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import state
    except ImportError:
        return _not_implemented("state-snapshot")(args, context)

    return _write_marshaled(context, *state.cmd_state_snapshot(context.cwd, raw=context.raw))


def _handle_roadmap(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import roadmap
    except ImportError:
        return _not_implemented("roadmap")(args, context)

    if not args:
        return _write_error(
            context.stderr,
            "Unknown roadmap subcommand. Available: get-phase, analyze",
        )

    subcommand = args[0]
    if subcommand == "get-phase":
        if len(args) < 2:
            return _write_error(context.stderr, "phase number required for roadmap get-phase")

        payload = roadmap.roadmap_get_phase(context.cwd, args[1])
        return _write_result(context, payload, text_value=payload.get("section"))
    if subcommand == "analyze":
        payload = roadmap.roadmap_analyze(context.cwd)
        return _write_result(context, payload)

    return _write_error(context.stderr, "Unknown roadmap subcommand. Available: get-phase, analyze")


def _handle_phases(args: Sequence[str], context: CommandContext) -> int:
    return _not_implemented("phases")(args, context)


def _handle_phase(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import phase
    except ImportError:
        return _not_implemented("phase")(args, context)

    if len(args) >= 2 and args[0] == "next-decimal":
        payload = phase.phase_next_decimal(context.cwd, args[1])
        return _write_result(context, payload, text_value=payload["next"])

    return _write_error(
        context.stderr,
        "Unknown phase subcommand. Available: next-decimal, add, insert, remove, complete",
    )


def _handle_validate(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import verify
    except ImportError:
        return _not_implemented("validate")(args, context)

    if not args:
        return _write_error(context.stderr, "Unknown validate subcommand. Available: consistency, health, agents")

    if args[0] == "consistency":
        return _write_marshaled(context, *verify.cmd_validate_consistency(context.cwd, raw=context.raw))
    if args[0] == "health":
        options = {"repair": "--repair" in args[1:]}
        return _write_marshaled(context, *verify.cmd_validate_health(context.cwd, options=options, raw=context.raw))
    if args[0] == "agents":
        return _write_marshaled(context, *verify.cmd_validate_agents(context.cwd, raw=context.raw))

    return _write_error(context.stderr, "Unknown validate subcommand. Available: consistency, health, agents")


def _handle_generate_slug(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import init
    except ImportError:
        return _not_implemented("generate-slug")(args, context)

    text = " ".join(args).strip() or None
    return _write_marshaled(context, *init.cmd_generate_slug(text, raw=context.raw))


def _handle_list_todos(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import init
    except ImportError:
        return _not_implemented("list-todos")(args, context)

    area = args[0] if args else None
    payload = init.cmd_init_todos(context.cwd, area, raw=context.raw)
    return _write_result(context, payload)


def _handle_init(args: Sequence[str], context: CommandContext) -> int:
    try:
        from . import init
    except ImportError:
        return _not_implemented("init")(args, context)

    if not args:
        context.stdout.write(INIT_USAGE + "\n")
        return 0

    subcommand = args[0]
    if subcommand == "new-project":
        payload = init.cmd_init_new_project(context.cwd, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "new-milestone":
        payload = init.cmd_init_new_milestone(context.cwd, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "quick":
        payload = init.cmd_init_quick(context.cwd, " ".join(args[1:]) or None, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "resume":
        payload = init.cmd_init_resume(context.cwd, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "execute-phase":
        payload = init.cmd_init_execute_phase(context.cwd, args[1] if len(args) > 1 else None, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "phase-op":
        payload = init.cmd_init_phase_op(context.cwd, args[1] if len(args) > 1 else None, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "plan-phase":
        payload = init.cmd_init_plan_phase(context.cwd, args[1] if len(args) > 1 else None, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "verify-work":
        payload = init.cmd_init_verify_work(context.cwd, args[1] if len(args) > 1 else None, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "todos":
        payload = init.cmd_init_todos(context.cwd, args[1] if len(args) > 1 else None, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "milestone-op":
        payload = init.cmd_init_milestone_op(context.cwd, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "map-codebase":
        payload = init.cmd_init_map_codebase(context.cwd, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "manager":
        payload = init.cmd_init_manager(context.cwd, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "new-workspace":
        payload = init.cmd_init_new_workspace(context.cwd, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "list-workspaces":
        payload = init.cmd_init_list_workspaces(context.cwd, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "remove-workspace":
        payload = init.cmd_init_remove_workspace(context.cwd, args[1] if len(args) > 1 else None, raw=context.raw)
        return _write_result(context, payload)
    if subcommand == "progress":
        payload = init.cmd_init_progress(context.cwd, raw=context.raw)
        return _write_result(context, payload)

    return _write_error(
        context.stderr,
        "Unknown init subcommand. Available: " + ", ".join(INIT_SUBCOMMANDS),
    )


def _write_result(
    context: CommandContext,
    payload: object,
    *,
    text_value: str | None = None,
) -> int:
    if context.raw and text_value is not None:
        context.stdout.write(text_value)
        return 0

    context.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def _invoke_handler(handler: Handler, args: Sequence[str], context: CommandContext) -> int:
    previous_ws = os.environ.get("ORCHESTRATOR_WORKSTREAM")
    try:
        if context.ws:
            os.environ["ORCHESTRATOR_WORKSTREAM"] = context.ws
        else:
            os.environ.pop("ORCHESTRATOR_WORKSTREAM", None)
        try:
            return handler(args, context)
        except ValueError as exc:
            return _write_error(context.stderr, str(exc))
    finally:
        if previous_ws is None:
            os.environ.pop("ORCHESTRATOR_WORKSTREAM", None)
        else:
            os.environ["ORCHESTRATOR_WORKSTREAM"] = previous_ws


def _write_marshaled(
    context: CommandContext,
    json_text: str | None,
    raw_text: str | None,
) -> int:
    if context.raw:
        context.stdout.write("" if raw_text is None else raw_text)
        return 0

    context.stdout.write("" if json_text is None else json_text)
    return 0


def _write_picked_field(stdout: TextIO, captured: str, field_path: str) -> None:
    json_text = captured
    if captured.startswith("@file:"):
        json_text = Path(captured[6:]).read_text(encoding="utf-8")

    try:
        payload = json.loads(json_text)
    except json.JSONDecodeError:
        stdout.write(captured)
        return

    value = extract_field(payload, field_path)
    stdout.write("" if value is None else str(value))


def extract_field(payload: object, field_path: str) -> object:
    current = payload
    for part in field_path.split("."):
        current = _extract_part(current, part)
        if current is None:
            return None
    return current


def _extract_part(current: object, part: str) -> object:
    if isinstance(current, dict):
        bracket_index = part.find("[")
        if bracket_index == -1:
            return current.get(part)

        key = part[:bracket_index]
        value = current.get(key)
        return _extract_index(value, part[bracket_index:])

    return None


def _extract_index(value: object, suffix: str) -> object:
    current = value
    remaining = suffix
    while remaining:
        if not isinstance(current, list) or not remaining.startswith("["):
            return None
        close_index = remaining.find("]")
        if close_index == -1:
            return None
        index = int(remaining[1:close_index])
        if index < 0:
            index = len(current) + index
        if index < 0 or index >= len(current):
            return None
        current = current[index]
        remaining = remaining[close_index + 1 :]
    return current


def _not_implemented(command: str) -> Handler:
    def handler(_args: Sequence[str], context: CommandContext) -> int:
        return _write_error(context.stderr, f"{PROG}: command '{command}' is not implemented yet")

    return handler


def _pop_flag(args: list[str], flag: str) -> tuple[bool, list[str]]:
    present = flag in args
    if not present:
        return False, args

    remaining = list(args)
    remaining.remove(flag)
    return True, remaining


def _pop_option(args: list[str], flag: str) -> tuple[str | None, list[str]]:
    inline_prefix = f"{flag}="
    for index, argument in enumerate(args):
        if argument.startswith(inline_prefix):
            value = argument[len(inline_prefix) :].strip()
            if not value:
                raise CliArgumentError(f"Missing value for {flag}")
            remaining = args[:index] + args[index + 1 :]
            return value, remaining

    if flag not in args:
        return None, args

    index = args.index(flag)
    if index + 1 >= len(args) or args[index + 1].startswith("--"):
        raise CliArgumentError(f"Missing value for {flag}")

    value = args[index + 1]
    remaining = args[:index] + args[index + 2 :]
    return value, remaining


def _named_arg(args: Sequence[str], flag: str) -> str | None:
    try:
        index = list(args).index(flag)
    except ValueError:
        return None

    if index + 1 >= len(args):
        return None

    value = args[index + 1]
    if value.startswith("--"):
        return None
    return value


def _write_error(stderr: TextIO, message: str) -> int:
    stderr.write(f"Error: {message}\n")
    return 1


def _is_valid_workstream_name(name: str) -> bool:
    return all(character.isalnum() or character in {"-", "_"} for character in name)
