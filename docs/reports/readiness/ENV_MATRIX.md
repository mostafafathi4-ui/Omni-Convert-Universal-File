# Environment matrix (H02-T03)

| Cell | Required | Version / method | Status here |
| --- | --- | --- | --- |
| Linux host (Ubuntu 24.04) | yes | gVisor sandbox, Python 3.12.3 venv | RUN |
| Ubuntu 24.04 container/VM | optional | Docker/Podman | BLOCKED: no container runtime |
| Debian/Fedora/RHEL-compatible | optional | container/VM | BLOCKED: no runtime or VM |
| Windows 10 x64 | yes | native VM/PC, Python 3.12 x64, PowerShell 5.1 and 7, CMD | BLOCKED: no native Windows host |
| Windows 11 x64 | yes | native VM/PC, Python 3.12 x64, PowerShell 5.1 and 7, CMD | BLOCKED: no native Windows host |
| Windows Server (CI) | separate lane | GitHub `windows-latest` (Server 2022/2025) | BLOCKED: GitHub Billing |
| Wine (Linux) | optional fallback | isolated prefix, Windows Python 3.12 | FAILED: prefix init hangs under gVisor |
| SIMULATED_WINDOWS | yes | `PureWindowsPath`, `ntpath`, fake winerror/WinAPI on Linux | RUN (never merged with native) |
| macOS | no | not in scope | N/A |
| ARM64 | no | exploratory only | N/A |
| Python >3.12 | no | project pins `>=3.12,<3.13`; must fail clearly on other versions | test only |

Windows 10 is a legacy platform with security support ending 2025-10-14.
Support stays scoped to the declared Windows 10/11 x64 desktop contract.
