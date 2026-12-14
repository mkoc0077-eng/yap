"""Safe Unity project scaffold creator.

Creates only local text assets. It does not claim to open Unity or build a game
unless the requested directory is writable and the files were verified.
"""
from __future__ import annotations

from pathlib import Path

PLUGIN = {
    "name": "unity_creator",
    "description": "Creates a verified Unity project scaffold with a README and starter scene. It does not require Unity and never claims a Unity build or editor action succeeded unless separately verified.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "scaffold"},
            "project_path": {"type": "STRING", "description": "Writable local directory for the project."},
            "project_name": {"type": "STRING", "description": "Unity project name."},
        },
        "required": ["project_path"],
    },
}

_README = """# {name}\n\nThis is a JARVIS-created Unity project scaffold. Open it with an installed Unity Editor to continue. JARVIS has not claimed an editor build or asset import unless a later tool result verifies it.\n\n## Next steps\n- Open the folder in Unity Hub.\n- Create or replace the first scene.\n- Ask JARVIS to add scripts after confirming the target path.\n"""
_SCENE = """%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n--- !u!104 &1\nRenderSettings:\n  m_ObjectHideFlags: 0\n  serializedVersion: 9\n  m_Fog: 0\n  m_UseRadianceAmbientProbe: 0\n"""


def run(parameters: dict, player=None, session_memory=None) -> str:
    raw = str(parameters.get("project_path") or "").strip()
    if not raw:
        return "Unity projesi için yazılabilir bir klasör yolu gerekli."
    name = str(parameters.get("project_name") or Path(raw).name or "JarvisUnityProject").strip()[:80]
    root = Path(raw).expanduser()
    try:
        (root / "Assets" / "Scenes").mkdir(parents=True, exist_ok=True)
        (root / "ProjectSettings").mkdir(exist_ok=True)
        (root / "README_JARVIS.md").write_text(_README.format(name=name), encoding="utf-8")
        (root / "Assets" / "Scenes" / "Main.unity").write_text(_SCENE, encoding="utf-8")
        required = [root / "README_JARVIS.md", root / "Assets" / "Scenes" / "Main.unity"]
        missing = [str(p) for p in required if not p.is_file()]
        if missing:
            return "Unity iskeleti tamamlanamadı; eksik dosyalar: " + ", ".join(missing)
    except OSError as exc:
        return f"Unity iskeleti oluşturulamadı; klasör veya izin sorunu: {type(exc).__name__}."
    return f"Unity proje iskeleti doğrulandı: {root}. Unity Editor açılmadı ve build alınmadı; bunun için Unity kurulumu ve ayrıca onay gerekir."
