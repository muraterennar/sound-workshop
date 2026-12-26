"""Exercise the MCP server through a real stdio client.

Usage: .venv/bin/python scripts/mcp_smoke.py
It runs against a temporary library and plays no audio, so your own sounds and
speakers are untouched. Every tool gets a successful call and, where it validates
input, a failing one; the script exits 1 if any result is not what was expected.
"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
BLIP = {"name": "smoke blip", "description": "test", "kind": "set",
        "layers": [{"wave": "sine", "freq": 880, "duration": 0.1, "sustain": 0}]}
CODE = "def render(sr):\n    return np.sin(np.arange(sr // 5) * 0.05)\n"


async def main() -> int:
    tmp = tempfile.mkdtemp(prefix="sw_smoke_")
    env = {**os.environ, "SOUND_WORKSHOP_LIBRARY": f"{tmp}/library"}
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "mcp_server.py")],
                                   cwd=tmp, env=env)
    failures = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            names = [t.name for t in (await session.list_tools()).tools]
            print(f"{len(names)} tools: {', '.join(names)}")

            async def call(name, args, expect_error=False):
                result = await session.call_tool(name, args)
                text = result.content[0].text if result.content else ""
                ok = bool(result.is_error) == expect_error
                print(("  ok   " if ok else "  FAIL ") + name + (" (error expected)" if expect_error else "")
                      + ": " + text[:110].replace("\n", " "))
                if not ok:
                    failures.append(name)
                return text

            for kind in ("workflow", "sfx", "cookbook", "music", "voice", "code"):
                await call("recipe_reference", {"kind": kind})
            sound = json.loads(await call("make_sound", {"recipe": BLIP, "group": "smoke"}))
            await call("update_sound", {"sound_id": sound["id"], "recipe": {**BLIP, "gain": 0.5}})
            await call("get_sound", {"sound_id": sound["id"]})
            await call("list_sounds", {"group": "smoke"})
            first = (await session.call_tool("list_voices", {"language": "en"})).content
            voice_name = json.loads(first[0].text)["name"] if first else ""
            if voice_name:
                await call("make_voice", {"title": "smoke", "group": "smoke",
                                          "lines": [{"speaker": "A", "voice": voice_name, "text": "Test."}]})
            await call("make_sound_from_code", {"name": "smoke code", "description": "t", "code": CODE})
            await call("export_sounds", {"sound_ids": [sound["id"]], "destination": f"{tmp}/out"})
            taken_in = json.loads(await call("import_voice_take", {
                "wav_path": json.loads(await call("get_sound", {"sound_id": sound["id"]}))["paths"][0],
                "name": "smoke import", "group": "smoke",
                "lines": [{"speaker": "A", "text": "Test."}]}))
            if taken_in.get("type") != "import":
                failures.append("import_voice_take did not make an imported sound")
            await call("import_voice_take", {"wav_path": "relative.wav"}, True)
            await call("make_sound", {"recipe": {"layers": [{"wave": "kazoo", "duration": 1}]}}, True)
            await call("make_voice", {"title": "x", "lines": [{"speaker": "A", "voice": "Nobody", "text": "x"}]}, True)
            await call("get_sound", {"sound_id": "nope"}, True)
            await call("export_sounds", {"sound_ids": [sound["id"]], "destination": "relative/path"}, True)
            await call("recipe_reference", {"kind": "nonsense"}, True)
            await call("list_requests", {})
            await call("wait_for_request", {"timeout_s": 0.2})
            sys.path.insert(0, str(ROOT))
            from sound_workshop.inbox import Inbox
            queued = Inbox(f"{tmp}/library").add("a jump sound", "sound effect")
            taken = json.loads(await call("wait_for_request", {"timeout_s": 5}))
            if taken.get("request_id") != queued["id"]:
                failures.append("wait_for_request did not return the queued request")
            await call("finish_request", {"request_id": queued["id"], "sound_ids": [sound["id"]], "note": "ok"})
            if Inbox(f"{tmp}/library").get(queued["id"])["status"] != "done":
                failures.append("finish_request did not mark the request done")
            await call("finish_request", {"request_id": "nope"}, True)
            await call("delete_sound", {"sound_id": sound["id"]})
    print("FAILED: " + ", ".join(failures) if failures else "Everything behaved as expected.")
    return 1 if failures else 0


sys.exit(asyncio.run(main()))
