"""Onboarding CLI for Politicagem.

This script introduces the project, installs dependencies, can create
an optional desktop shortcut using the Politicagem icon, and helps
with IPFS setup for static snapshots.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
ELECTRON_DIR = ROOT_DIR / "electron-app"
ICON_ICO_PATH = ELECTRON_DIR / "assets" / "politicagem-p.ico"
LAUNCHER_BAT_PATH = ROOT_DIR / "politicagem-desktop.bat"
GENERATE_SNAPSHOT_SCRIPT = ROOT_DIR / "generate_snapshot.sh"
ENV_MARKER_START = "# >>> politicagem env >>>"
ENV_MARKER_END = "# <<< politicagem env <<<"
IPFS_SERVICE_NAME = "ipfs.service"

ASCII_ART = r"""
PPPP   OOO   L      III  TTTTT  III   CCCC    A     GGG   EEEE  M   M
P   P O   O  L       I     T     I   C       A A   G      E     MM MM
PPPP  O   O  L       I     T     I   C      AAAAA  G GGG  EEE   M M M
P     O   O  L       I     T     I   C      A   A  G   G  E     M   M
P      OOO   LLLLL  III    T    III   CCCC  A   A   GGG   EEEE  M   M
"""


def log(message: str) -> None:
    print(message, flush=True)


def ask_yes_no(prompt: str, default: bool = True) -> bool:
    suffix = "[S/n]" if default else "[s/N]"
    valid_yes = {"s", "sim", "y", "yes"}
    valid_no = {"n", "nao", "no"}

    while True:
        answer = input(f"{prompt} {suffix}: ").strip().lower()
        if not answer:
            return default
        if answer in valid_yes:
            return True
        if answer in valid_no:
            return False
        log("Resposta invalida. Digite s ou n.")


def run_command(command: list[str], cwd: Path | None = None) -> None:
    pretty = " ".join(command)
    log(f"\n> Executando: {pretty}")
    subprocess.run(command, cwd=str(cwd) if cwd else None, check=True)


def explain_project() -> None:
    log(ASCII_ART)
    log("Politicagem: agregador de noticias RSS com visual de jornal classico.")
    log("- Nao armazena noticias em banco de dados.")
    log("- Busca os feeds RSS em tempo real, por requisicao.")
    log("- O foco e centralizar fontes em uma leitura unica e rapida.")
    log("- Suporta snapshots estaticos para IPFS (descentralizacao).")
    log("- Acesso via servidor web, terminal ou app desktop (Electron).")


def install_python_dependencies() -> None:
    run_command([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], cwd=ROOT_DIR)


def detect_os() -> str:
    """Detecta o sistema operacional atual."""
    system = platform.system().lower()
    if system == "linux":
        return "linux"
    elif system == "darwin":
        return "macos"
    elif system == "windows":
        return "windows"
    else:
        return "unknown"


def check_ipfs_installed() -> bool:
    """Verifica se o IPFS ja esta instalado."""
    return shutil.which("ipfs") is not None


def detect_ipfs_arch() -> str:
    """Mapeia a arquitetura da maquina para o nome usado nas releases do Kubo."""
    machine = platform.machine().lower()

    if machine in {"x86_64", "amd64"}:
        return "amd64"
    if machine in {"aarch64", "arm64"}:
        return "arm64"
    if machine in {"riscv64"}:
        return "riscv64"

    raise RuntimeError(
        f"Arquitetura '{machine}' sem build oficial do Kubo. "
        "Instale o IPFS manualmente em: https://docs.ipfs.io/install/"
    )


def get_ipfs_release_info() -> dict:
    """
    Descobre a versao mais recente do Kubo (IPFS) e a URL de download.

    Usa a API do GitHub, que e estavel. Se a API falhar, cai para uma
    versao fixa conhecida.
    """
    import json
    import urllib.request

    fallback = {
        "tag": "v0.43.2",
        "url": (
            "https://github.com/ipfs/kubo/releases/download/v0.43.2/"
            "kubo_v0.43.2_linux-amd64.tar.gz"
        ),
    }

    try:
        request = urllib.request.Request(
            "https://api.github.com/repos/ipfs/kubo/releases/latest",
            headers={"User-Agent": "politicagem-onboarding", "Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))

        tag = payload.get("tag_name")
        if not tag:
            return fallback

        arch = detect_ipfs_arch()
        wanted = f"kubo_{tag}_linux-{arch}.tar.gz"

        for asset in payload.get("assets", []):
            if asset.get("name") == wanted:
                return {"tag": tag, "url": asset["browser_download_url"]}

        return fallback
    except Exception as error:
        log(f"[AVISO]  Nao foi possivel consultar a API do GitHub: {error}")
        return fallback


def install_ipfs_linux() -> None:
    """Instala IPFS (Kubo) no Linux a partir da release oficial."""
    log("Instalando IPFS (Kubo) no Linux...")

    release = get_ipfs_release_info()
    install_url = release["url"]
    log(f"   Versao: {release['tag']}")
    log(f"   Origem: {install_url}")

    temp_dir = ROOT_DIR / "temp_ipfs_install"
    temp_dir.mkdir(exist_ok=True)
    archive_path = temp_dir / "ipfs.tar.gz"

    try:
        # dist.ipfs.io/dist.ipfs.tech respondem com timeout em varias redes.
        # O GitHub e a fonte mais confiavel para o download do tarball.
        # O -C - retoma downloads interrompidos em vez de recomecar do zero.
        run_command(
            [
                "curl",
                "-fL",
                "-C",
                "-",
                "--retry",
                "5",
                "--retry-delay",
                "3",
                "--retry-all-errors",
                "--connect-timeout",
                "30",
                "--max-time",
                "1800",
                "-o",
                str(archive_path),
                install_url,
            ]
        )

        if not archive_path.is_file() or archive_path.stat().st_size < 1_000_000:
            raise RuntimeError(
                "Download do IPFS falhou ou gerou um arquivo invalido."
            )

        # Verifica o checksum sha512 publicado junto da release antes de extrair.
        sum_path = temp_dir / "ipfs.tar.gz.sha512"
        run_command(
            [
                "curl", "-fsSL", "--retry", "3", "--connect-timeout", "30",
                "-o", str(sum_path), f"{install_url}.sha512",
            ]
        )
        expected = sum_path.read_text(encoding="utf-8").split()[0].strip()
        import hashlib

        digest = hashlib.sha512(archive_path.read_bytes()).hexdigest()
        if digest != expected:
            raise RuntimeError(
                "Checksum SHA512 do pacote IPFS nao confere. Download abortado."
            )
        log("[OK] Checksum SHA512 do IPFS verificado.")

        run_command(["tar", "-xzf", str(archive_path), "-C", str(temp_dir)])

        # As releases novas extraem em "kubo/"; as antigas em "go-ipfs/".
        ipfs_binary = None
        for candidate in ("kubo/ipfs", "go-ipfs/ipfs"):
            path = temp_dir / candidate
            if path.is_file():
                ipfs_binary = path
                break

        if ipfs_binary is None:
            raise RuntimeError("Binario 'ipfs' nao encontrado no pacote extraido.")

        local_bin = Path.home() / ".local" / "bin"
        local_bin.mkdir(parents=True, exist_ok=True)

        target = local_bin / "ipfs"
        shutil.copy(str(ipfs_binary), str(target))
        os.chmod(str(target), 0o755)

        path_had_local_bin = str(local_bin) in os.environ.get("PATH", "")

        # Garante que ~/.local/bin esteja no PATH deste processo para que os
        # comandos 'ipfs init/config' seguintes funcionem mesmo em shells
        # nao-interativos onde o diretorio ainda nao foi adicionado.
        if shutil.which("ipfs") is None:
            os.environ["PATH"] = f"{local_bin}{os.pathsep}{os.environ.get('PATH', '')}"

        log(f"[OK] IPFS instalado em: {target}")
        if not path_had_local_bin:
            log("[AVISO]  Adicione ~/.local/bin ao seu PATH se ainda nao estiver:")
            log("   export PATH=$HOME/.local/bin:$PATH")

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def install_ipfs_macos() -> None:
    """Instala IPFS no macOS usando Homebrew."""
    log("Instalando IPFS no macOS via Homebrew...")
    run_command(["brew", "install", "ipfs"])


def install_ipfs_windows() -> None:
    """Instala IPFS no Windows usando Chocolatey ou Winget."""
    log("Instalando IPFS no Windows...")
    
    # Tentar Chocolatey primeiro
    if shutil.which("choco"):
        run_command(["choco", "install", "ipfs", "-y"])
    # Senao tentar winget
    elif shutil.which("winget"):
        run_command(["winget", "install", "--id", "IPFS.IPFS", "-e"])
    else:
        raise RuntimeError(
            "Nenhum gerenciador de pacotes encontrado (Chocolatey ou Winget). "
            "Instale manualmente em: https://docs.ipfs.io/install/"
        )


def install_ipfs() -> None:
    """Instala IPFS baseado no sistema operacional detectado."""
    if check_ipfs_installed():
        log("[OK] IPFS ja esta instalado.")
        return
    
    os_type = detect_os()
    log(f"Sistema operacional detectado: {os_type}")
    
    if os_type == "linux":
        install_ipfs_linux()
    elif os_type == "macos":
        install_ipfs_macos()
    elif os_type == "windows":
        install_ipfs_windows()
    else:
        raise RuntimeError(f"Sistema operacional nao suportado: {os_type}")


def initialize_ipfs() -> None:
    """Inicializa o IPFS se ainda nao estiver configurado."""
    ipfs_dir = Path.home() / ".ipfs"
    
    if ipfs_dir.exists():
        log("[OK] IPFS ja esta inicializado.")
        return
    
    log("Inicializando IPFS...")
    run_command(["ipfs", "init"])
    log("[OK] IPFS inicializado com sucesso.")


def ipfs_config_set(key: str, value_json: str) -> None:
    """Aplica uma configuracao no Kubo via `ipfs config --json`."""
    run_command(["ipfs", "config", "--json", key, value_json])


def configure_ipfs_gateway() -> None:
    """
    Configura o gateway HTTP do Kubo para acesso pela rede local e
    headers CORS, conforme MANUAL_DEPLOYMENT.md. Idempotente.
    """
    log("Configurando gateway IPFS (0.0.0.0:8080 + CORS)...")

    ipfs_config_set(
        "Addresses.Gateway",
        '["/ip4/0.0.0.0/tcp/8080"]',
    )
    ipfs_config_set(
        "Gateway.HTTPHeaders.Access-Control-Allow-Origin", '["*"]'
    )
    ipfs_config_set(
        "Gateway.HTTPHeaders.Access-Control-Allow-Methods",
        '["GET", "HEAD", "OPTIONS"]',
    )
    ipfs_config_set(
        "Gateway.HTTPHeaders.Access-Control-Allow-Headers",
        '["Content-Type", "Range", "User-Agent", "X-Requested-With"]',
    )
    ipfs_config_set("AutoTLS.Enabled", "true")

    log("[OK] Gateway IPFS configurado. Reinicie o daemon para aplicar:")
    log("     ipfs daemon   (ou systemctl --user restart ipfs)")


def detect_stable_ipv6() -> str | None:
    """
    Retorna o IPv6 global estavel da maquina, se houver.

    Prefere o endereco 'mngtmpaddr' (privacy estavel por MAC); evita o
    'temporary' das privacy extensions, que rotaciona e invalida os
    provider records do IPFS.
    """
    if shutil.which("ip") is None:
        return None

    try:
        output = subprocess.run(
            ["ip", "-6", "addr", "show", "scope", "global"],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout
    except Exception:
        return None

    fallback = None
    for line in output.splitlines():
        if "inet6" not in line or "scope global" not in line:
            continue
        addr = line.split()[1].split("/")[0]
        if "mngtmpaddr" in line:
            return addr
        if "temporary" not in line and fallback is None:
            fallback = addr

    return fallback


def configure_ipfs_ipv6_announce() -> None:
    """
    Anuncia o IPv6 estavel no Kubo via Addresses.AppendAnnounce.

    Sem isso, nos que dependem de relay para serem alcancados tem o
    provider record com enderecos mortos e os gateways publicos
    retornam 502 'Unable to stream content'.
    """
    ipv6 = detect_stable_ipv6()
    if not ipv6:
        log("[INFO] Sem IPv6 global estavel; gateway publico dependera de relay.")
        return

    transports = [
        f"/ip6/{ipv6}/tcp/4001",
        f"/ip6/{ipv6}/tcp/4002/ws",
        f"/ip6/{ipv6}/udp/4001/quic-v1",
        f"/ip6/{ipv6}/udp/4001/quic-v1/webtransport",
    ]
    addrs_json = json.dumps(transports)
    ipfs_config_set("Addresses.AppendAnnounce", addrs_json)
    log(f"[OK] IPv6 estavel anunciado no IPFS: {ipv6}")


def ipfs_daemon_running() -> bool:
    """Verifica se o daemon IPFS esta respondendo na API local."""
    try:
        subprocess.run(
            ["ipfs", "id"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
        return True
    except Exception:
        return False


def install_ipfs_service() -> None:
    """
    Cria o servico systemd de usuario que sobe o daemon IPFS no boot
    (somente Linux). Evita gateway fora do ar por daemon parado.
    """
    if detect_os() != "linux":
        log("Servico automatico do IPFS disponivel apenas no Linux.")
        return

    if shutil.which("systemctl") is None:
        log("[AVISO]  systemctl nao encontrado; servico nao criado.")
        return

    ipfs_bin = shutil.which("ipfs")
    if not ipfs_bin:
        raise RuntimeError("Binario 'ipfs' nao encontrado no PATH.")

    unit_dir = Path.home() / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True, exist_ok=True)
    unit_path = unit_dir / IPFS_SERVICE_NAME

    unit_path.write_text(
        f"""[Unit]
Description=IPFS (Kubo) Daemon
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart={ipfs_bin} daemon --enable-gc
Restart=on-failure
RestartSec=5
LimitNOFILE=65536

[Install]
WantedBy=default.target
""",
        encoding="utf-8",
    )

    run_command(["systemctl", "--user", "daemon-reload"])
    run_command(["systemctl", "--user", "enable", "--now", "ipfs.service"])

    # Sem linger, o servico de usuario so roda enquanto houver sessao aberta;
    # apos reboot sem login, o daemon IPFS ficaria fora do ar.
    try:
        run_command(["loginctl", "enable-linger", os.environ.get("USER", "")])
        log("[OK] Linger habilitado: ipfs.service sobe no boot, sem login.")
    except Exception:
        log("[AVISO]  Nao foi possivel habilitar linger; o servico so roda com sessao ativa.")

    # Se o daemon ja estava rodando, aplica a nova configuracao do gateway.
    try:
        run_command(["systemctl", "--user", "try-restart", "ipfs.service"])
    except Exception:
        pass

    log("[OK] Servico ipfs.service criado e habilitado no systemd (usuario).")


def default_gateway_url() -> str:
    """Gateway URL padrao: gateway publico, acessivel de qualquer rede."""
    return "https://ipfs.io"


def shell_profiles() -> list[Path]:
    """Perfis de shell conhecidos para receber as variaveis de ambiente."""
    home = Path.home()
    candidates = [home / ".bashrc", home / ".profile", home / ".zshrc"]
    existing = [p for p in candidates if p.exists()]
    return existing or [home / ".profile"]


def _replace_env_block(content: str, block: str) -> str | None:
    """Substitui o bloco marcado de variaveis, preservando o resto do arquivo."""
    start = content.find(ENV_MARKER_START)
    end = content.find(ENV_MARKER_END)
    if start == -1 or end == -1 or end < start:
        return None

    end += len(ENV_MARKER_END)
    if end < len(content) and content[end] == "\n":
        end += 1

    return content[:start] + block + content[end:]


def configure_shell_env() -> None:
    """
    Grava IPFS_GATEWAY_URL (e HOST/PORT do app) num bloco marcado no
    perfil do shell. Se o bloco ja existir com valores diferentes,
    ele e atualizado (evita configuracao obsoleta apos mudancas de padrao).
    """
    gateway = os.getenv("IPFS_GATEWAY_URL") or default_gateway_url()
    host = os.getenv("HOST", "127.0.0.1")

    block = (
        f"{ENV_MARKER_START}\n"
        f'export IPFS_GATEWAY_URL="{gateway}"\n'
        f'export HOST="{host}"\n'
        f"{ENV_MARKER_END}\n"
    )

    for profile in shell_profiles():
        try:
            content = profile.read_text(encoding="utf-8") if profile.exists() else ""
        except OSError:
            content = ""

        if ENV_MARKER_START in content:
            updated = _replace_env_block(content, block)
            if updated is not None and updated != content:
                profile.write_text(updated, encoding="utf-8")
                log(f"[OK] Variaveis atualizadas em {profile}:")
                log(f"     IPFS_GATEWAY_URL={gateway}")
            else:
                log(f"[OK] Variaveis ja configuradas em {profile}.")
            continue

        prefix = "\n" if content and not content.endswith("\n") else ""
        profile.write_text(content + prefix + "\n" + block, encoding="utf-8")
        log(f"[OK] Variaveis de ambiente gravadas em {profile}:")
        log(f"     IPFS_GATEWAY_URL={gateway}")
        log(f"     HOST={host}")

    log("[AVISO]  Abra um novo terminal (ou rode 'source ~/.bashrc') para carregar.")
    log("     Para usar um gateway proprio, ajuste IPFS_GATEWAY_URL no perfil do shell.")


def make_snapshot_script_executable() -> None:
    """Torna o script de snapshot executavel no Linux/macOS."""
    if os.name != "nt" and GENERATE_SNAPSHOT_SCRIPT.exists():
        run_command(["chmod", "+x", str(GENERATE_SNAPSHOT_SCRIPT)])
        log("[OK] Script generate_snapshot.sh tornado executavel.")


def install_electron_dependencies() -> None:
    npm_cmd = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm_cmd:
        raise RuntimeError("npm nao encontrado. Instale Node.js para continuar.")
    run_command([npm_cmd, "install"], cwd=ELECTRON_DIR)


def write_launcher_bat() -> None:
    content = """@echo off
cd /d "%~dp0electron-app"
if not exist node_modules (
  echo Dependencias do Electron nao encontradas.
  echo Rode onboarding novamente e instale o Electron.
)
npm start
"""
    LAUNCHER_BAT_PATH.write_text(content, encoding="utf-8")


def powershell_escape(value: str) -> str:
    return value.replace("'", "''")


def create_desktop_shortcut() -> None:
    if os.name != "nt":
        log("Criacao de atalho automatico disponivel apenas no Windows.")
        return

    if not ICON_ICO_PATH.exists():
        raise FileNotFoundError(f"Icone nao encontrado: {ICON_ICO_PATH}")

    write_launcher_bat()

    desktop_dir = Path(os.environ.get("USERPROFILE", "")) / "Desktop"
    if not desktop_dir.exists():
        raise FileNotFoundError(f"Area de Trabalho nao encontrada: {desktop_dir}")

    shortcut_path = desktop_dir / "Politicagem.lnk"
    target_path = LAUNCHER_BAT_PATH

    script = f"""
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut('{powershell_escape(str(shortcut_path))}')
$Shortcut.TargetPath = '{powershell_escape(str(target_path))}'
$Shortcut.WorkingDirectory = '{powershell_escape(str(ROOT_DIR))}'
$Shortcut.IconLocation = '{powershell_escape(str(ICON_ICO_PATH))},0'
$Shortcut.Description = 'Politicagem - agregador RSS sem armazenamento local'
$Shortcut.Save()
"""

    run_command(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ]
    )


def run_onboarding(auto: bool, skip_ipfs: bool = False) -> None:
    explain_project()

    do_python = True
    do_electron = True
    do_ipfs = True
    do_shortcut = os.name == "nt"

    if not auto:
        do_python = ask_yes_no("Instalar dependencias Python agora?", default=True)
        do_electron = ask_yes_no("Instalar dependencias Electron agora?", default=True)
        if not skip_ipfs:
            do_ipfs = ask_yes_no("Instalar e configurar IPFS para snapshots estaticos?", default=True)
        if os.name == "nt":
            do_shortcut = ask_yes_no("Criar atalho na Area de Trabalho?", default=True)

    if do_python:
        install_python_dependencies()
        log("[OK] Dependencias Python instaladas.")

    if do_ipfs:
        try:
            install_ipfs()
            initialize_ipfs()
            make_snapshot_script_executable()
            configure_ipfs_gateway()
            configure_ipfs_ipv6_announce()
            if ipfs_daemon_running():
                log("[OK] Gateway IPFS ativo em http://localhost:8080")
            else:
                log("[INFO] Daemon IPFS parado; o servico abaixo o mantera no ar.")
            install_ipfs_service()
            configure_shell_env()
            log("[OK] IPFS instalado e configurado.")
        except Exception as exc:
            log(f"[AVISO] Nao foi possivel instalar IPFS automaticamente: {exc}")
            log("        Instale manualmente em: https://docs.ipfs.io/install/")

    if do_electron:
        install_electron_dependencies()
        log("[OK] Dependencias Electron instaladas.")

    if do_shortcut:
        create_desktop_shortcut()
        log("[OK] Atalho da Area de Trabalho criado com o icone do Politicagem.")

    log("\n" + "=" * 60)
    log("Onboarding concluido!")
    log("=" * 60)
    log("\nComo usar o Politicagem:")
    log("   Servidor web: python app.py")
    log("   Modo terminal: python main.py")
    log("   App desktop:   cd electron-app && npm start")
    log("\nSnapshots estaticos para IPFS:")
    log("   Gerar snapshot: ./generate_snapshot.sh")
    log("   Ou manualmente: python snapshot_generator.py")
    log("\nPara IPFS, o daemon ja sobe automaticamente via servico (Linux).")
    log("   Se precisar iniciar manualmente: ipfs daemon")
    log("   IPFS_GATEWAY_URL foi gravado no seu perfil do shell.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Onboarding CLI do Politicagem - configuracao inicial completa"
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="Executa tudo sem perguntas (instala Python, IPFS, Electron e atalho no Windows).",
    )
    parser.add_argument(
        "--skip-ipfs",
        action="store_true",
        help="Pula instalacao do IPFS (apenas Python e Electron).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        run_onboarding(auto=args.auto, skip_ipfs=args.skip_ipfs)
    except subprocess.CalledProcessError as exc:
        log(f"\n[ERRO] Falha ao executar comando (codigo {exc.returncode}).")
        raise SystemExit(exc.returncode) from exc
    except Exception as exc:
        log(f"\n[ERRO] {exc}")
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
