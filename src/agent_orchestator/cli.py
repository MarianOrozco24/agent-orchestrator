"""CLI de agent-orchestator: setup, test, status, costos, demo, uninstall."""
from __future__ import annotations

import argparse
import getpass
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from agent_orchestator import __version__, config

MCP_NOMBRE = "workers"
CLAUDE_CMDS = Path.home() / ".claude" / "commands"
COMANDOS = ["orquestar.md", "costos.md"]
CLAUDE_AGENTS = Path.home() / ".claude" / "agents"
AGENTES = ["ejecutor-tareas.md"]


def _ok(t): print(f"  [OK] {t}")
def _warn(t): print(f"  [!]  {t}")
def _paso(t): print(f"\n== {t}")


# ---------------------------------------------------------------- helpers .env
def _leer_env(path: Path) -> dict[str, str]:
    datos = {}
    if path.is_file():
        for linea in path.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$", linea)
            if m:
                datos[m.group(1)] = m.group(2).strip('"').strip("'")
    return datos


def _escribir_env(valores: dict[str, str]) -> None:
    config.APP_HOME.mkdir(parents=True, exist_ok=True)
    datos = {**config.DEFAULTS, **{k: v for k, v in valores.items() if v}}
    contenido = config.ENV_TEMPLATE.format(key=datos.get("OPENROUTER_API_KEY", ""), **{
        k: datos[k] for k in config.DEFAULTS
    })
    config.ENV_FILE.write_text(contenido, encoding="utf-8")
    if os.name != "nt":
        config.ENV_FILE.chmod(0o600)


def _buscar_env_viejo(extra: str | None) -> Path | None:
    """Busca un .env de la version anterior (en la carpeta del repo)."""
    candidatos = [Path(extra)] if extra else []
    candidatos.append(Path.cwd() / ".env")
    for c in candidatos:
        if c.is_file() and c.resolve() != config.ENV_FILE.resolve():
            if config.key_valida(_leer_env(c).get("OPENROUTER_API_KEY")):
                return c
    return None


# ---------------------------------------------------------------- helpers claude
def _claude() -> str | None:
    return shutil.which("claude")


def _registrar_mcp(claude: str) -> bool:
    subprocess.run([claude, "mcp", "remove", MCP_NOMBRE, "--scope", "user"],
                   capture_output=True, text=True)
    r = subprocess.run(
        [claude, "mcp", "add", MCP_NOMBRE, "--scope", "user", "--",
         sys.executable, "-m", "agent_orchestator.server"],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        _warn(f"No pude registrar el MCP: {(r.stderr or r.stdout).strip()}")
        return False
    return True


def _instrucciones_claude() -> str:
    if os.name == "nt":
        return "irm https://claude.ai/install.ps1 | iex"
    return "curl -fsSL https://claude.ai/install.sh | bash"


# ---------------------------------------------------------------- comandos
def cmd_setup(args) -> int:
    print(f"agent-orchestator {__version__} - configuracion")
    print(f"Configuracion en: {config.APP_HOME}")

    # 1. API key
    _paso("1/4 API key de OpenRouter")
    actual = _leer_env(config.ENV_FILE)
    viejo = _buscar_env_viejo(args.importar)
    if config.key_valida(actual.get("OPENROUTER_API_KEY")) and not args.nueva_key:
        _ok("Ya hay una key configurada (usa --nueva-key para cambiarla).")
        valores = actual
    elif viejo and not args.nueva_key:
        valores = {**_leer_env(viejo), **{k: v for k, v in actual.items() if k != "OPENROUTER_API_KEY"}}
        valores["OPENROUTER_API_KEY"] = _leer_env(viejo)["OPENROUTER_API_KEY"]
        _ok(f"Importe la key y modelos de {viejo}")
        log_viejo = viejo.parent / "logs" / "costos.jsonl"
        if log_viejo.is_file() and not config.LOG_COSTOS.exists():
            config.LOG_COSTOS.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(log_viejo, config.LOG_COSTOS)
            _ok("Importe el historial de costos.")
    elif config.key_valida(os.getenv("OPENROUTER_API_KEY")) and not args.nueva_key:
        valores = {**actual, "OPENROUTER_API_KEY": os.environ["OPENROUTER_API_KEY"]}
        _ok("Tome la key de la variable de entorno OPENROUTER_API_KEY.")
    else:
        if not sys.stdin.isatty():
            _warn("No hay key y no puedo preguntarla (terminal no interactiva). "
                  "Defini OPENROUTER_API_KEY y volve a correr el setup.")
            return 1
        print("  Creala en https://openrouter.ai/keys (empieza con sk-or-).")
        print("  Al pegarla no se va a ver nada en pantalla: es normal.")
        key = getpass.getpass("  Pega tu key y Enter: ").strip()
        if not config.key_valida(key):
            _warn("Key vacia o invalida. Volve a correr: agent-orchestator setup")
            return 1
        valores = {**actual, "OPENROUTER_API_KEY": key}
    _escribir_env(valores)
    _ok(f"Guardada en {config.ENV_FILE}")
    if "MODELO_ANALISIS" in valores:
        _ok("MODELO_ANALISIS reemplazado por MODELO_LECTURA (barato) y MODELO_ANALISIS_PROFUNDO.")

    # 2. comandos /orquestar y /costos
    _paso("2/4 Comandos y subagente de Claude Code")
    CLAUDE_CMDS.mkdir(parents=True, exist_ok=True)
    for nombre in COMANDOS:
        shutil.copy2(config.PKG_DIR / "commands" / nombre, CLAUDE_CMDS / nombre)
    _ok(f"/orquestar y /costos copiados a {CLAUDE_CMDS}")
    CLAUDE_AGENTS.mkdir(parents=True, exist_ok=True)
    for nombre in AGENTES:
        shutil.copy2(config.PKG_DIR / "agents" / nombre, CLAUDE_AGENTS / nombre)
    _ok(f"Subagente ejecutor-tareas (Sonnet) copiado a {CLAUDE_AGENTS}")

    # 3. MCP
    _paso("3/4 Servidor MCP en Claude Code")
    claude = _claude()
    if claude:
        if _registrar_mcp(claude):
            _ok(f"MCP '{MCP_NOMBRE}' registrado (disponible en todos tus proyectos).")
    else:
        _warn("No encontre Claude Code. Instalalo con:")
        print(f"       {_instrucciones_claude()}")
        print("     y despues corre de nuevo: agent-orchestator setup")

    # 4. prueba
    _paso("4/4 Prueba de conexion")
    if args.sin_prueba:
        print("  Salteada (--sin-prueba).")
        rc = 0
    else:
        os.environ["OPENROUTER_API_KEY"] = valores["OPENROUTER_API_KEY"]
        rc = cmd_test(args)

    _proximos_pasos()
    return rc


def _proximos_pasos() -> None:
    home = "cd $HOME" if os.name == "nt" else "cd ~"
    print("""
============================================================
 Instalacion terminada. Proximos pasos
============================================================

 1. Verifica que este todo bien:
      agent-orchestator status
    Tiene que decir "configurada", "instalados" y "registrado".

 2. Proba con el proyecto demo:
      {home}
      agent-orchestator demo
      cd orq-demo
      claude
    Y dentro de Claude Code:
      /orquestar implementa textutils.py para que pasen los tests

 3. Usalo en tus proyectos: abri `claude` en la carpeta y pedi:
      /orquestar <lo que quieras construir o cambiar>
    Para ver cuanto gastaste en los workers:  /costos

 Tips:
  - Usa /orquestar para tareas medianas o grandes; para cosas
    chicas usa claude normal.
  - Si Claude Code ya estaba abierto, cerralo y abrilo de nuevo
    para que tome el MCP.
  - Para cambiar modelos edita {env}
    y reinicia claude.
  - Si 'agent-orchestator' no se reconoce, abri una terminal nueva.
============================================================""".format(home=home, env=config.ENV_FILE))


def cmd_test(_args=None) -> int:
    config.cargar()
    from agent_orchestator import server  # import tardio: lee la config ya cargada

    ok = True
    for perfil in ("codigo", "lectura", "analisis_profundo"):
        try:
            texto, reg = server._llamar(perfil, "Responde en una sola linea.",
                                        "Deci 'ok' y tu nombre de modelo.", max_tokens=50)
            reg["perfil"] = f"test-{perfil}"
            server._registrar(reg)
            _ok(f"{perfil}: {texto.strip()[:60]}  ->  {server._costo_txt(reg)}")
        except Exception as e:  # noqa: BLE001
            ok = False
            _warn(f"{perfil} ({server.MODELOS[perfil]}): {e}")
    return 0 if ok else 1


def cmd_status(_args) -> int:
    print(f"agent-orchestator {__version__}")
    print(f"  Python:        {sys.executable}")
    print(f"  Config:        {config.ENV_FILE} ({'existe' if config.ENV_FILE.exists() else 'NO existe'})")
    datos = _leer_env(config.ENV_FILE)
    print(f"  API key:       {'configurada' if config.key_valida(datos.get('OPENROUTER_API_KEY')) else 'FALTA'}")
    for k in ("MODELO_CODIGO", "MODELO_CODIGO_PRO", "MODELO_LECTURA", "MODELO_ANALISIS_PROFUNDO"):
        print(f"  {k + ':':<26} {datos.get(k) or config.DEFAULTS[k]}")
    if "MODELO_ANALISIS" in datos:
        _warn("MODELO_ANALISIS ya no se usa (ahora MODELO_LECTURA y MODELO_ANALISIS_PROFUNDO). "
              "Corre 'agent-orchestator setup' para migrar el .env.")
    cmds = all((CLAUDE_CMDS / n).exists() for n in COMANDOS)
    print(f"  Comandos:      {'instalados' if cmds else 'FALTAN'} ({CLAUDE_CMDS})")
    ags = all((CLAUDE_AGENTS / n).exists() for n in AGENTES)
    print(f"  Subagente:     {'instalado' if ags else 'FALTA'} ({CLAUDE_AGENTS})")
    claude = _claude()
    if not claude:
        print("  Claude Code:   NO encontrado")
        return 1
    r = subprocess.run([claude, "mcp", "get", MCP_NOMBRE], capture_output=True, text=True)
    print(f"  MCP workers:   {'registrado' if r.returncode == 0 else 'NO registrado'}")
    return 0


def cmd_costos(args) -> int:
    config.cargar()
    from agent_orchestator import server
    print(server.ver_costos(args.ultimos))
    return 0


def cmd_demo(args) -> int:
    destino = Path(args.carpeta).resolve()
    if destino.exists() and any(destino.iterdir()):
        _warn(f"{destino} ya existe y no esta vacia.")
        return 1
    shutil.copytree(config.PKG_DIR / "demo", destino, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    _ok(f"Demo creada en {destino}")
    print(f"  cd \"{destino}\" ; claude")
    print("  /orquestar implementa textutils.py para que pasen los tests")
    return 0


def cmd_uninstall(args) -> int:
    claude = _claude()
    if claude:
        subprocess.run([claude, "mcp", "remove", MCP_NOMBRE, "--scope", "user"],
                       capture_output=True, text=True)
        _ok("MCP 'workers' quitado de Claude Code.")
    for nombre in COMANDOS:
        (CLAUDE_CMDS / nombre).unlink(missing_ok=True)
    for nombre in AGENTES:
        (CLAUDE_AGENTS / nombre).unlink(missing_ok=True)
    _ok("Comandos /orquestar y /costos y subagente ejecutor-tareas quitados.")
    if args.borrar_config:
        shutil.rmtree(config.APP_HOME, ignore_errors=True)
        _ok(f"Borrada la configuracion {config.APP_HOME}")
    else:
        print(f"  La configuracion (key y costos) sigue en {config.APP_HOME} (usa --borrar-config para borrarla).")
    print("  Para quitar el programa: uv tool uninstall agent-orchestator")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="agent-orchestator",
                                description="Orquestador agentico para Claude Code")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("setup", help="configura key, comandos y MCP en Claude Code")
    s.add_argument("--nueva-key", action="store_true", help="pedir una key nueva aunque ya haya una")
    s.add_argument("--importar", metavar="RUTA_ENV", help="importar key/modelos de un .env existente")
    s.add_argument("--sin-prueba", action="store_true", help="no probar la conexion al final")
    s.set_defaults(func=cmd_setup)

    sub.add_parser("test", help="prueba la conexion con los modelos").set_defaults(func=cmd_test)
    sub.add_parser("status", help="muestra el estado de la instalacion").set_defaults(func=cmd_status)

    c = sub.add_parser("costos", help="resumen de gasto de los workers")
    c.add_argument("ultimos", nargs="?", type=int, default=10)
    c.set_defaults(func=cmd_costos)

    d = sub.add_parser("demo", help="crea un proyecto de prueba")
    d.add_argument("carpeta", nargs="?", default="orq-demo")
    d.set_defaults(func=cmd_demo)

    u = sub.add_parser("uninstall", help="quita el MCP y los comandos de Claude Code")
    u.add_argument("--borrar-config", action="store_true")
    u.set_defaults(func=cmd_uninstall)

    args = p.parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
