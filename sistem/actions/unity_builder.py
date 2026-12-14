"""JARVIS Unity connector and procedural marble-map builder."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app_paths import data_path


def _safe_name(value: str, default: str = "JarvisUnityProject") -> str:
    value = re.sub(r"[^A-Za-z0-9_-]+", "_", str(value or "").strip()).strip("_")
    return value or default


_RUNTIME = r'''using UnityEngine;
public class JarvisMarbleController : MonoBehaviour
{
    public float launchForce = 4f;
    Rigidbody body;
    void Awake() { body = GetComponent<Rigidbody>() ?? gameObject.AddComponent<Rigidbody>(); body.mass=1f; body.drag=.05f; body.angularDrag=.05f; }
    public void Launch(Vector3 direction) { body.AddForce(direction.normalized * launchForce, ForceMode.Impulse); }
}
'''

_EDITOR = r'''#if UNITY_EDITOR
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using System.IO;

public static class JarvisSceneBuilder
{
    [MenuItem("JARVIS/Build Advanced Marble Map")]
    public static void Build()
    {
        var scene = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);
        var root = new GameObject("JARVIS_Advanced_Map");
        Cube(root.transform,"Track_Floor",new Vector3(0,-.2f,0),new Vector3(30,.4f,14));
        Cube(root.transform,"Wall_N",new Vector3(0,1,7),new Vector3(30,2,.4f));
        Cube(root.transform,"Wall_S",new Vector3(0,1,-7),new Vector3(30,2,.4f));
        Cube(root.transform,"Wall_W",new Vector3(-15,1,0),new Vector3(.4f,2,14));
        Cube(root.transform,"Wall_E",new Vector3(15,1,0),new Vector3(.4f,2,14));
        Ramp(root.transform,"Ramp_A",new Vector3(-7,.8f,0),new Vector3(5,1,4),-12);
        Ramp(root.transform,"Ramp_B",new Vector3(2,1.2f,2),new Vector3(5,1,4),12);
        Cube(root.transform,"Obstacle_1",new Vector3(-1,1,-2),new Vector3(1.5f,2,1.5f));
        Cube(root.transform,"Obstacle_2",new Vector3(7,1,0),new Vector3(1.5f,2,3));
        var marble=GameObject.CreatePrimitive(PrimitiveType.Sphere); marble.name="Marble_Player"; marble.transform.position=new Vector3(-12,1,0); marble.transform.localScale=Vector3.one*1.2f; marble.AddComponent<JarvisMarbleController>();
        var finish=Cube(root.transform,"Finish",new Vector3(12,.2f,0),new Vector3(.3f,.1f,6));
        if(Camera.main!=null){Camera.main.transform.position=new Vector3(0,22,-20);Camera.main.transform.rotation=Quaternion.Euler(48,0,0);}
        EditorSceneManager.SaveScene(scene,"Assets/JARVIS_Advanced_Map.unity");
        Debug.Log("JARVIS: gelişmiş özgün mermer haritası oluşturuldu.");
    }
    public static void Validate(){ var scene=EditorSceneManager.OpenScene("Assets/JARVIS_Advanced_Map.unity"); if(scene.IsValid()) Debug.Log("JARVIS_VALIDATION_OK"); else Debug.LogError("JARVIS_VALIDATION_FAILED"); }
    static GameObject Cube(Transform p,string n,Vector3 pos,Vector3 scale){var g=GameObject.CreatePrimitive(PrimitiveType.Cube);g.name=n;g.transform.SetParent(p);g.transform.position=pos;g.transform.localScale=scale;return g;}
    static void Ramp(Transform p,string n,Vector3 pos,Vector3 scale,float angle){var g=Cube(p,n,pos,scale);g.transform.rotation=Quaternion.Euler(0,0,angle);return;}
}
#endif
'''


def _write_project_files(root: Path, description: str) -> None:
    (root / "Assets" / "Scripts").mkdir(parents=True, exist_ok=True)
    (root / "Assets" / "Editor").mkdir(parents=True, exist_ok=True)
    (root / "Assets" / "JARVIS").mkdir(parents=True, exist_ok=True)
    (root / "ProjectSettings").mkdir(parents=True, exist_ok=True)
    (root / "Packages").mkdir(parents=True, exist_ok=True)
    (root / "ProjectSettings" / "ProjectVersion.txt").write_text(
        "m_EditorVersion: 2022.3.0f1\nm_EditorVersionWithRevision: 2022.3.0f1 (000000000000)\n",
        encoding="utf-8")
    (root / "Packages" / "manifest.json").write_text(json.dumps({
        "dependencies": {
            "com.unity.collab-proxy": "2.4.3",
            "com.unity.ide.visualstudio": "2.0.22",
            "com.unity.ide.rider": "3.0.31",
            "com.unity.ide.vscode": "1.2.5",
            "com.unity.test-framework": "1.1.33",
            "com.unity.textmeshpro": "3.0.6",
            "com.unity.timeline": "1.7.6",
            "com.unity.ugui": "1.0.0",
            "com.unity.modules.ai": "1.0.0",
            "com.unity.modules.physics": "1.0.0",
            "com.unity.modules.unitywebrequest": "1.0.0"
        }
    }, indent=2), encoding="utf-8")
    (root / "Assets" / "Scripts" / "JarvisMarbleController.cs").write_text(_RUNTIME, encoding="utf-8")
    (root / "Assets" / "Editor" / "JarvisSceneBuilder.cs").write_text(_EDITOR, encoding="utf-8")
    (root / "Assets" / "JARVIS" / "map_spec.json").write_text(json.dumps({"description": description, "builder": "JARVIS", "original_style": True}, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "JARVIS_UNITY_KURULUM_TR.md").write_text(
        "# JARVIS Unity bağlantısı\n\n"
        "Unity Hub ile bu klasörü açın. Unity menüsünden `JARVIS > Build Advanced Marble Map` seçin.\n"
        "Komut satırı otomasyonu için Unity Editor yolu ayarlarda project_path ile birlikte verilebilir.\n",
        encoding="utf-8")


def _run_editor(editor: str, project: Path, method: str) -> dict[str, Any]:
    command = [editor, "-batchmode", "-quit", "-projectPath", str(project), "-executeMethod", method, "-logFile", "-"]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=300)
        return {"command": command, "returncode": completed.returncode, "output": (completed.stdout + completed.stderr)[-6000:]}
    except Exception as exc:
        return {"command": command, "error": str(exc)}


def _open_editor(editor: str, project: Path) -> dict[str, Any]:
    command = [editor, "-projectPath", str(project)]
    try:
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"opened": True, "pid": process.pid, "command": command,
                "message": "Unity Editor doğrudan açıldı; Hub listesine eklenmesi şart değil."}
    except Exception as exc:
        return {"opened": False, "command": command, "error": str(exc)}


def _discover_unity_editor() -> str:
    candidates = []
    for base in [os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")]:
        if base:
            candidates.extend(Path(base).glob("Unity/Hub/Editor/*/Editor/Unity.exe"))
    candidates.extend(Path.home().glob("Unity/Hub/Editor/*/Editor/Unity.exe"))
    candidates.extend(Path("/opt/Unity/Editor").glob("Unity"))
    for candidate in sorted(candidates, reverse=True):
        if candidate.exists():
            return str(candidate)
    return shutil.which("Unity") or shutil.which("Unity.exe") or ""


def _discover_projects() -> list[str]:
    roots = [Path.cwd(), Path.home() / "Documents", Path.home() / "Unity Projects", Path.home() / "UnityProjects"]
    projects = []
    for root in roots:
        if not root.exists():
            continue
        try:
            for marker in root.glob("**/ProjectSettings/ProjectVersion.txt"):
                projects.append(str(marker.parent.parent.resolve()))
        except OSError:
            continue
    return list(dict.fromkeys(projects))[:20]


def run_unity_builder(args: dict[str, Any]) -> str:
    action = str(args.get("action", "plan") or "plan").lower()
    description = str(args.get("description", ""))
    if action in {"plan", "map_plan", "design"}:
        return json.dumps({"status": "plan_ready", "map_type": str(args.get("map_type", "3D mermer/fizik parkuru")), "description": description,
            "elements": ["zemin", "duvar", "rampa", "tünel/engel alanı", "mermer", "bitiş", "kamera", "Rigidbody/Collider"],
            "validation": ["Unity projesi açılıyor mu", "sahne oluşuyor mu", "çarpışmalar çalışıyor mu", "marble zeminde kalıyor mu", "bitiş alanı var mı"],
            "note": "Özgün harita üretilir; MIKAN içeriği birebir kopyalanmaz."}, ensure_ascii=False, indent=2)

    project_arg = str(args.get("project_path", "")).strip()
    if action == "discover":
        editor = str(args.get("unity_editor_path", "")).strip() or _discover_unity_editor()
        projects = _discover_projects()
        return json.dumps({"status": "discovered", "unity_editor_found": bool(editor),
            "unity_editor_path": editor, "projects": projects,
            "message": "Unity ve projeler otomatik tarandı."}, ensure_ascii=False, indent=2)

    if action in {"generate", "create_project", "connect", "open_editor", "build_scene", "test"}:
        if project_arg:
            root = Path(project_arg).expanduser().resolve()
            root.mkdir(parents=True, exist_ok=True)
        else:
            discovered = _discover_projects() if action in {"connect", "open_editor", "build_scene", "test"} else []
            root = Path(discovered[0]) if discovered else data_path("unity_projects", _safe_name(args.get("project_name", "JarvisUnityProject")))
            root.mkdir(parents=True, exist_ok=True)
        _write_project_files(root, description)
        result: dict[str, Any] = {"status": "connected_and_prepared", "project_path": str(root), "files_written": True,
            "scene_builder": "Assets/Editor/JarvisSceneBuilder.cs", "next": "Unity > JARVIS > Build Advanced Marble Map"}
        editor = str(args.get("unity_editor_path", "")).strip() or _discover_unity_editor()
        if action == "open_editor":
            if not editor or not Path(editor).exists():
                result["status"] = "prepared_editor_not_found"
                result["message"] = "Proje hazır; Unity Editor bulunamadı. Unity Hub içinden kurulu bir Editor sürümü yükleyin."
            else:
                result["unity_result"] = _open_editor(editor, root)
        elif action in {"build_scene", "test"}:
            if not editor or not Path(editor).exists():
                result["status"] = "prepared_editor_not_found"
                result["message"] = "Proje bağlandı ancak Unity Editor bilgisayarda bulunamadı. Unity Hub/Editor kurulunca otomatik çalışır."
            else:
                result["unity_result"] = _run_editor(editor, root, "JarvisSceneBuilder.Build" if action == "build_scene" else "JarvisSceneBuilder.Validate")
        return json.dumps(result, ensure_ascii=False, indent=2)
    return "Unity action plan, generate, connect, build_scene veya test olmalı."
