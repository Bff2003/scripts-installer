# scripts-installer

> Vibe coded project

Instalador de scripts simples e independente do sistema operativo (Linux e Windows), pensado segundo o princípio **KISS** e sem dependências externas.

## Estrutura

```text
scripts-installer/
├── install.py                 # Entrypoint direto (sem precisar instalar o pacote)
├── pyproject.toml
├── scripts/                   # Catálogo de scripts instaláveis
│   ├── py-hello.py            # Script Python solto
│   └── sys-check.sh           # Script Bash solto
├── src/script_installer/
│   ├── cli.py                 # Comandos: list, install, uninstall, status, doctor
│   ├── installer.py           # Orquestração de install / uninstall
│   ├── manifest.py            # Auto-deteção (ficheiros soltos/pastas) + manifest.json opcional
│   ├── platform_utils.py      # Deteção de OS, diretórios padrão e PATH
│   ├── runners.py             # Preparação de runtime (python, bash, sh, powershell, binary)
│   ├── shim.py                # Geração de wrappers executáveis (POSIX sh / Windows .cmd)
│   └── state.py               # Estado em installed.json
└── tests/
    └── test_installer.py
```

## Como usar

```bash
python3 install.py doctor
python3 install.py list
python3 install.py install py-hello
python3 install.py install --all
python3 install.py status
python3 install.py uninstall py-hello
python3 install.py uninstall --all
```

## Como adicionar scripts em `scripts/`

Não precisas de `manifest.json` — basta colocar os ficheiros em `scripts/`:

- **Ficheiro solto**: `scripts/meu-script.py`, `scripts/backup.sh`, `scripts/tool.ps1` ou um executável (`chmod +x` ou `.exe`). O nome do comando será o nome do ficheiro sem extensão.
- **Pasta sem `manifest.json`**: `scripts/meu-projeto/main.py` (ou `run.sh`, `<nome-da-pasta>.py`, ou ficheiro único na pasta). Se existir `requirements.txt`, o instalador cria um `.venv` isolado e instala as dependências automaticamente.
- **Pasta com `manifest.json` (opcional)**: se precisares de personalizar `name`, `platforms`, `args` ou `requires_bin`.
