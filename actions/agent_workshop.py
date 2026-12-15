"""AI Agent Workshop action.

This is an explicit, auditable wrapper around the existing Dev Agent. It turns
an Emir request for an AI agent into a real project: plan, write files, install
ordinary dependencies, run it, and perform bounded error-fix iterations. It
never claims an agent works without the Dev Agent's execution result.
"""

from __future__ import annotations

from actions.dev_agent import dev_agent


_WORKSHOP_RULES = """
Build this as a real, runnable AI agent project, not a mock or a documentation-only demo.
Include a clear entry point, modular architecture, configuration through environment
variables, safe logging, useful error messages, and a README with exact setup and run
steps. Implement the requested behavior that is possible without hidden credentials.
Add tests for the core behavior where practical. Keep secrets out of source control.
The agent must fail closed when credentials, permissions, or a required external service
are missing. Do not invent successful API calls or integrations. Run the project after
writing it and fix observed errors using the bounded repair loop. If an external
service cannot be tested here, make that limitation explicit in the generated README.
""".strip()


def agent_workshop(parameters: dict, response=None, player=None, session_memory=None, speak=None) -> str:
    """Create and test a bounded, real AI-agent project from Emir's mission."""
    p = dict(parameters or {})
    mission = " ".join(str(p.get("mission") or p.get("description") or "").split())
    if not mission:
        return "Ajan Atölyesi için ajanın hedefini belirtmek gerekiyor."

    name = " ".join(str(p.get("agent_name") or "").split())
    language = str(p.get("language") or "python").strip() or "python"
    project_path = str(p.get("project_path") or "").strip()
    timeout = p.get("timeout", 60)
    try:
        timeout = max(10, min(300, int(timeout)))
    except (TypeError, ValueError):
        timeout = 60

    description = (
        f"Create an AI agent named {name or 'JARVIS sub-agent'}.\n"
        f"Mission: {mission}\n\n{_WORKSHOP_RULES}"
    )
    build_args = {
            "description": description,
            "language": language,
            "project_name": name,
            "project_path": project_path,
            "timeout": timeout,
    }
    result = dev_agent(
        build_args,
        response=response,
        player=player,
        session_memory=session_memory,
        speak=speak,
    )
    # An explicit folder may belong to an existing project. Never overwrite it
    # and never make Emir repair this predictable setup issue by hand: reserve a
    # fresh Desktop sibling and retry the build once.
    if project_path and "not empty" in str(result).lower():
        fallback_name = f"{name or 'jarvis_agent'}-jarvis"
        build_args.update({"project_name": fallback_name, "project_path": ""})
        retry = dev_agent(
            build_args,
            response=response,
            player=player,
            session_memory=session_memory,
            speak=speak,
        )
        return (
            "Verilen klasör doluydu; mevcut dosyalara dokunmadan yeni güvenli "
            "klasörde yeniden denendi.\n\n" + str(retry)
        )
    return result


TOOL = {
    "name": "agent_workshop",
    "description": (
        "Build a real AI agent project from a mission. The workshop plans the architecture, "
        "writes modular code, installs declared dependencies, runs the project, and applies "
        "bounded automatic fixes. Use for requests such as 'this task için AI ajan kur'. "
        "It never bypasses credentials, permissions, confirmations, or external-service limits."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "mission": {"type": "STRING", "description": "What the new AI agent must accomplish."},
            "agent_name": {"type": "STRING", "description": "Optional project/agent name."},
            "language": {"type": "STRING", "description": "Programming language, default python."},
            "project_path": {"type": "STRING", "description": "Optional destination folder."},
            "timeout": {"type": "INTEGER", "description": "Run timeout in seconds, 10-300."},
        },
        "required": ["mission"],
    },
    "handler": agent_workshop,
}
