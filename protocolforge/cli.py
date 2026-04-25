#!/usr/bin/env python3
"""
ProtocolForge CLI - Command-line interface for protocol enforcement.
"""

import argparse
import sys
import json
from pathlib import Path

from .engine import Protocol, ProtocolExecutor, HookManager, HookPhase
from .agents import AgentRegistry, AgentRouter, RoutingStrategy


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="protocolforge",
        description="Lightweight AI Agent Protocol Enforcement Engine",
    )
    sub = parser.add_subparsers(dest="command", help="Commands")

    # execute
    p = sub.add_parser("execute", help="Execute a protocol")
    p.add_argument("protocol", help="Protocol file (YAML/JSON)")
    p.add_argument("--context", help="Context JSON file")
    p.add_argument("--output", "-o", help="Output file")

    # agents
    p = sub.add_parser("agents", help="Agent management")
    p.add_argument("action", choices=["list", "show", "stats"], help="Action")
    p.add_argument("--slug", help="Agent slug (for show)")
    p.add_argument("--category", help="Filter by category")
    p.add_argument("--tags", help="Filter by tags (comma-separated)")

    # route
    p = sub.add_parser("route", help="Route task to agents")
    p.add_argument("task", help="Task description")
    p.add_argument("--tags", default="")
    p.add_argument("--domains", default="")
    p.add_argument("--roles", default="")

    # session
    p = sub.add_parser("session", help="Session management")
    p.add_argument("action", choices=["start", "status", "end"], help="Action")

    # hooks
    p = sub.add_parser("hooks", help="Hook management")
    p.add_argument("action", choices=["run"], help="Action")
    p.add_argument("--phase", choices=["sessionStart", "afterFileEdit", "subagentStart", "subagentStop", "stop"], default="stop")

    # validate
    p = sub.add_parser("validate", help="Validate a protocol file")
    p.add_argument("protocol", help="Protocol file to validate")

    # init
    p = sub.add_parser("init", help="Initialize ProtocolForge in a project")
    p.add_argument("path", nargs="?", default=".", help="Project path")

    return parser


def cmd_execute(args):
    path = Path(args.protocol)
    if not path.exists():
        print(f"Error: {path} not found", file=sys.stderr)
        return 1
    content = path.read_text(encoding="utf-8")
    protocol = Protocol.from_yaml(content) if path.suffix in (".yaml", ".yml") else Protocol.from_json(content)
    context = {}
    if args.context:
        with open(args.context, encoding="utf-8") as f:
            context = json.load(f)
    executor = ProtocolExecutor()
    result = executor.execute(protocol, context)
    out = json.dumps(result.to_dict(), indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(out, encoding="utf-8")
        print(f"Results written to {args.output}")
    else:
        print(out)
    return 0 if result.success else 1


def cmd_agents(args):
    registry = AgentRegistry.create_default_registry()
    if args.action == "list":
        agents = registry.list_agents()
        if args.category:
            from .agents.agent import AgentCategory
            cat = AgentCategory(args.category.replace("-", "_"))
            agents = [a for a in agents if a.category == cat]
        if args.tags:
            tags = args.tags.split(",")
            agents = [a for a in agents if a.matches_tags(tags) > 0]
        print(f"Total agents: {len(agents)}\n")
        for a in agents:
            print(f"  {a.slug:<25} [{a.category.value}] {a.protocol.value}")
    elif args.action == "show":
        slug = args.slug
        agent = registry.get_agent(slug)
        if not agent:
            print(f"Agent not found: {slug}", file=sys.stderr)
            return 1
        print(json.dumps(agent.to_dict(), indent=2, ensure_ascii=False))
    elif args.action == "stats":
        stats = registry.get_statistics()
        print(json.dumps(stats, indent=2, ensure_ascii=False))
    return 0


def cmd_route(args):
    registry = AgentRegistry.create_default_registry()
    strategy = RoutingStrategy.BEST_MATCH
    router = AgentRouter(registry, strategy)
    from .agents.router import RoutingContext
    ctx = RoutingContext(
        task_description=args.task,
        tags=args.tags.split(",") if args.tags else [],
        domains=args.domains.split(",") if args.domains else [],
        roles=args.roles.split(",") if args.roles else [],
    )
    result = router.route(ctx)
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    return 0


def cmd_session(args):
    mgr = HookManager()
    if args.action == "start":
        state = mgr.start_session()
        print(json.dumps(state.to_dict(), indent=2, ensure_ascii=False))
    elif args.action == "status":
        state = mgr.get_session_state()
        if state:
            print(json.dumps(state.to_dict(), indent=2, ensure_ascii=False))
        else:
            print("No active session")
    elif args.action == "end":
        result = mgr.on_stop()
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    return 0


def cmd_hooks(args):
    mgr = HookManager()
    mgr.start_session()
    phase = HookPhase(args.phase)
    results = mgr.execute_hooks(phase, {})
    for r in results:
        print(json.dumps(r.to_dict(), indent=2, ensure_ascii=False))
    return 0


def cmd_validate(args):
    path = Path(args.protocol)
    if not path.exists():
        print(f"Error: {path} not found", file=sys.stderr)
        return 1
    content = path.read_text(encoding="utf-8")
    protocol = Protocol.from_yaml(content) if path.suffix in (".yaml", ".yml") else Protocol.from_json(content)
    errors = protocol.validate_dependencies()
    if errors:
        for e in errors:
            print(f"  ✗ {e}")
        return 1
    print(f"  ✓ Protocol '{protocol.name}' is valid ({len(protocol.steps)} steps)")
    return 0


def cmd_init(args):
    project_path = Path(args.path).resolve()
    forge_dir = project_path / ".protocolforge"
    forge_dir.mkdir(exist_ok=True)
    (forge_dir / "protocols").mkdir(exist_ok=True)
    (forge_dir / "agents").mkdir(exist_ok=True)
    (forge_dir / "memory").mkdir(exist_ok=True)
    config = {
        "version": "1.0.0",
        "project_path": str(project_path),
        "active_roles": ["engineering", "review"],
        "enforcement": "strict",
    }
    (forge_dir / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    print(f"✓ ProtocolForge initialized at {forge_dir}")
    return 0


def main():
    parser = create_parser()
    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return 0
    handlers = {
        "execute": cmd_execute,
        "agents": cmd_agents,
        "route": cmd_route,
        "session": cmd_session,
        "hooks": cmd_hooks,
        "validate": cmd_validate,
        "init": cmd_init,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
