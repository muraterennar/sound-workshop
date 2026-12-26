"""MCP sunucusunu gerçek bir stdio istemcisiyle dener.

Kullanım: .venv/bin/python scripts/mcp_smoke.py
Geçici bir kütüphanede çalışır; senin kütüphanene ve hoparlörüne dokunmaz.
Her aracın (çalma, silme-dışı yıkıcı olanlar hariç) hem başarılı hem hatalı
çağrısını yapar ve beklenenle uyuşmayan olursa 1 koduyla çıkar.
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
    tmp = tempfile.mkdtemp(prefix="ses_smoke_")
    env = {**os.environ, "SES_ATOLYESI_LIBRARY": f"{tmp}/library"}
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "mcp_server.py")],
                                   cwd=tmp, env=env)
    failures = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            names = [t.name for t in (await session.list_tools()).tools]
            print(f"{len(names)} araç: {', '.join(names)}")

            async def call(name, args, expect_error=False):
                result = await session.call_tool(name, args)
                text = result.content[0].text if result.content else ""
                ok = bool(result.is_error) == expect_error
                print(("  ok   " if ok else "  HATA ") + name + (" (hata bekleniyordu)" if expect_error else "")
                      + ": " + text[:110].replace("\n", " "))
                if not ok:
                    failures.append(name)
                return text

            for kind in ("sfx", "music", "voice", "code"):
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
            await call("make_sound", {"recipe": {"layers": [{"wave": "kazoo", "duration": 1}]}}, True)
            await call("make_voice", {"title": "x", "lines": [{"speaker": "A", "voice": "Nobody", "text": "x"}]}, True)
            await call("get_sound", {"sound_id": "nope"}, True)
            await call("export_sounds", {"sound_ids": [sound["id"]], "destination": "relative/path"}, True)
            await call("delete_sound", {"sound_id": sound["id"]})
    print("BAŞARISIZ: " + ", ".join(failures) if failures else "Hepsi beklendiği gibi.")
    return 1 if failures else 0


sys.exit(asyncio.run(main()))
