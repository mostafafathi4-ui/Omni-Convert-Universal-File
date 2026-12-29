# HOST_CAPACITY (H02-T01)

Recorded: 2026-12-28 UTC. Raw evidence: `artifacts/test-reports/HOST_CAPACITY.txt`.

## Real host

| Item | Value |
| --- | --- |
| Kernel | `4.19.0-gvisor` (gVisor sandbox, not a full VM or VPS) |
| OS userspace | Ubuntu 24.04.5 LTS, glibc 2.39 |
| User | uid 69233664 (unprivileged, no sudo; `no_new_privs` set) |
| CPUs | 4 (`nproc`) |
| RAM | 8.0 GiB total, ~7.9 GiB available |
| Disk | `/` and `/tmp` 11 GiB (10 GiB free); `/workspace` 21 GiB (17 GiB free after reset) |
| Virtualization | `/dev/kvm` missing; no qemu-system-x86_64, docker or podman; no systemd-detect-virt |
| Package manager | `apt-get` exists but is unusable without root and package lists |
| Network | HTTPS to GitHub/PyPI works |
| Python / uv | Python 3.12.3 venv via `uv 0.14.0`, lock check passes (91 packages) |

## Constraints and budget

- No hardware virtualization. Windows 10/11 with QEMU TCG needs a legally licensed
  image (5-7 GiB), an install of 1-3 hours on 4 emulated CPUs, and more RAM/disk
  than this 8 GiB / 17 GiB sandbox can reserve safely. It is not a test gate here.
- No root: tools must stay in `/tmp` or the project venv.
- The sandbox is ephemeral. Large installs (Wine, VM images) are not durable.
- Wine 12.0-rc2 (wow64 and 64-bit staging) and 8.0.2 were tried in `/tmp`.
  `wineboot` hangs in `rundll32 setupapi InstallHinfSection Wow64Install` under
  gVisor. Wine is not a Windows substitute and gave no test evidence.

## Windows provisioning options evaluated

| Option | Result |
| --- | --- |
| Local QEMU + KVM | Not possible: no `/dev/kvm`, no nested virtualization |
| Local QEMU TCG | Rejected by capacity budget above; no ISO/license on hand |
| Wine + Windows Python 12.3 | Failed: Wine prefix init hangs under gVisor |
| GitHub Actions `windows-latest` | Workflow exists; account billing/spending limit still blocks all runs |
| Other hosted CI | Needs the repository owner to sign in and authorize an account |
| Windows PC / self-hosted runner | Needs the owner to provide a machine or runner |

Decision: native Windows 10/11 lanes stay **BLOCKED / UNVERIFIED** until the
owner fixes GitHub Billing or provides a Windows runner. Independent work
continues on Linux and in the SIMULATED_WINDOWS lane.
