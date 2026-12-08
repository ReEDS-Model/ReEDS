# Local runtime discovery and dependency proposal

## Observed Windows and WSL2 inventory

Discovery ran from the ReEDS workspace on 2026-12-07 Central time. The checkout was based on planning commit `3c66d84f11b38d16e477c5aeaa6f4e663e7cd236`. Memory readings are samples and cannot establish solve reservations.

| Probe, run from PowerShell | Exit | Observation |
| --- | ---: | --- |
| `Get-CimInstance Win32_OperatingSystem` | 0 | Windows 11 Home x64, build 26300. Free physical memory sample 89,837,284 KiB. |
| `Get-CimInstance Win32_Processor` | 0 | AMD Ryzen 7 5700X3D, 8 cores and 16 logical processors. |
| `Get-CimInstance Win32_ComputerSystem` | 0 | 137,317,818,368 bytes physical RAM, about 127.9 GiB. |
| `Get-PSDrive -Name C` | 0 | 1,002,639,204,352 bytes free, about 933.8 GiB. |
| `nvidia-smi --query-gpu=uuid,name,driver_version,compute_cap,memory.total,memory.free --format=csv` | 0 | RTX 5080, UUID `GPU-96849f54-8a61-b778-881b-515a15a1a90a`, driver 610.88, compute capability 12.0, 16,303 MiB total. Windows samples showed 474 and 541 MiB free. |
| `wsl.exe --list --verbose` | 0 | Ubuntu and docker-desktop use WSL2. Both were initially stopped. The read-only guest probes started Ubuntu. |
| `wsl.exe -d Ubuntu -- cat /etc/os-release` | 0 | Ubuntu 24.04.2 LTS. `uname -m` reported x86_64 and `getconf GNU_LIBC_VERSION` reported glibc 2.39. |
| `wsl.exe -d Ubuntu -- df -hP /` and `wsl.exe -d Ubuntu -- free -m` | 0 | Guest root reported 954 GiB available on the virtual filesystem. Host free space constrains that capacity. Guest reported 64,246 MiB total and 63,278 MiB available RAM, and 16,384 MiB swap. |
| `wsl.exe -d Ubuntu -- /usr/lib/wsl/lib/nvidia-smi --query-gpu=name,driver_version,compute_cap,memory.total,memory.free --format=csv` | 0 | Guest sees the RTX 5080, driver 610.88, compute capability 12.0, 16,303 MiB total and 465 MiB free at sampling. |
| `python --version` and `python -m pip --version` | 0 | Windows `C:\Python313\python.exe` is Python 3.13.5 with pip 25.1.1. `py -0p` also showed an Astral CPython 3.11.15. |
| `python -m pip show linopy highspy cuopt numpy xarray scipy` | 1 | Those packages were absent from the selected Windows interpreter. |
| `uv --version` | 0 | Windows uv 0.11.21. |
| `wsl.exe -d Ubuntu -- python3 --version` | 0 | Guest Python 3.12.3. |
| `wsl.exe -d Ubuntu -- python3 -m pip show linopy highspy cuopt-cu12 numpy scipy xarray` | 1 | Guest interpreter has no pip module. |
| `wsl.exe -d Ubuntu -- python3 -m ensurepip --version` and `wsl.exe -d Ubuntu -- which uv` | 1 each | Guest has no ensurepip module or uv on `PATH`. The standard-library `venv` module is discoverable. |

Guest module inventory was checked by piping this script into `wsl.exe -d Ubuntu -- python3 -`. Exit 0. Only `venv` reported `True`.

```python
import importlib.util

for name in 'linopy highspy cuopt numpy scipy xarray pytest venv'.split():
    print(name, bool(importlib.util.find_spec(name)))
```

## Proposed isolated environments

These direct pins are the scope of an installation proposal. Review the resolved transitive hashes for each platform before applying either environment. Record resolver version, interpreter build, indexes, solver options and the resulting lock hash. Install candidate environments outside the checkout and keep the ReEDS `environment.yml` untouched. Its Python 3.14 and GAMS packages serve the existing workflow.

| Lane | Proposed runtime and direct pins | Evidence and remaining work |
| --- | --- | --- |
| CPU, recommended first | Windows x64, existing CPython 3.13.5, pip 25.1.1, `linopy==0.10.1`, `highspy==1.15.1`, `pytest==9.1.1` | PyPI publishes a CPython 3.13 Windows x86-64 wheel for HiGHS and platform-neutral wheels for Linopy and pytest. Linopy uses this HiGHS version in its benchmark metadata. |
| GPU | Ubuntu 24.04 x86-64 on WSL2, existing CPython 3.12.3, `linopy==0.10.1`, `cuopt-cu12==26.10.1`, `nvidia-cuda-runtime-cu12==12.9.79`, `pytest==9.1.1` | PyPI publishes a cuOpt Linux x86-64 `cp311-abi3` wheel and CUDA runtime Linux x86-64 wheel. Python 3.12 satisfies Linopy and cuOpt support. Linopy declares `cuopt-cu12>=26.8` for its Linux GPU extra. GPU setup also needs separately authorized guest environment provisioning. Ubuntu's `python3.12-venv` with bundled pip is the minimal OS prerequisite to verify before creating the guest venv. |

Wheel metadata was read using `Invoke-RestMethod "https://pypi.org/pypi/$record/json"` with records `linopy/0.10.1`, `highspy/1.15.1`, `cuopt-cu12/26.10.1`, `nvidia-cuda-runtime-cu12/12.9.79` and `pytest/9.1.1`. The metadata command exited 0. This verifies wheel availability and declared constraints for direct pins. Transitive resolution is recorded below. Package execution is pending.

The CPU lane uses the already configured Windows interpreter and can proceed independently of GPU readiness. A Linux CPU lane could reduce OS differences for future benchmark design, with the added WSL environment setup. GPU execution should use WSL2 because cuOpt's published supported Windows configuration runs Linux packages inside WSL2. The driver is supplied by Windows and already exposes this GPU in the guest. Re-measure free VRAM before any GPU smoke solve and retain measurements with the run. No CUDA runtime version or available GPU solve memory has been established by an import or execution. [NVIDIA cuOpt installation](https://github.com/NVIDIA/cuopt#installation) · [NVIDIA CUDA on WSL](https://docs.nvidia.com/cuda/wsl-user-guide/) · [Linopy solver API](https://linopy.readthedocs.io/en/latest/user-guide/using-solvers/) · [Linopy release metadata](https://pypi.org/project/linopy/0.10.1/) · [cuOpt wheel metadata](https://pypi.org/project/cuopt-cu12/26.10.1/)

## Candidate runtime checks

- Parse and validate explicit separate model and solver selections before loading them. Start with Linopy's direct solver integration. Keep native model and solver handles local to the adapter, and produce a normalized status and semantic-keyed solution. Preserve a distinction between missing duals and numerical zero.
- Isolate original launch, GDX and license operations from the candidate entry point. Test from fresh environments using the pinned runtime with subprocess and import tracing. A fixture solve is the first runtime readiness test. End-to-end GAMS-free acceptance requires a real input run including the necessary preprocessing, state and output steps.
- Capture interpreter, dependency and source hashes, exact commands and options, status and metrics. For the GPU lane record guest CUDA and cuOpt versions, selected physical GPU and telemetry during the solve. Independently check synthetic fixture objective and residuals against frozen thresholds. A successful driver query only establishes device visibility.
- Begin with one heavy solve per host and one per GPU. Record measured process-tree RSS and stage timing alongside GPU memory, and budget host and WSL limits jointly because their resources share a physical machine.

The initial discovery made no package changes. The authorized CPU installation and smoke results are recorded below. The approved GPU installation and initial smoke evidence are recorded below.

## Candidate dependency locks

Resolved using Windows uv 0.11.21 and the direct pins above. Both commands exited 0. CPU resolved 28 packages and GPU resolved 71. The GPU resolver reported that it would use Python 3.12.11 for dependency builds because the requested 3.12.3 was unavailable to Windows uv. The GPU lock remains provisional until verified in WSL with the target interpreter. Resolution installed no packages.

```powershell
# Pipe the direct pins for the matching lane into the command.
uv pip compile - --python-version 3.13.5 --python-platform windows --generate-hashes --no-cache --no-python-downloads --no-header --output-file docs/port/cpu-requirements.txt
uv pip compile - --python-version 3.12.3 --python-platform x86_64-manylinux_2_39 --generate-hashes --no-cache --no-python-downloads --no-header --output-file docs/port/gpu-requirements.txt
```

- [cpu-requirements.txt](cpu-requirements.txt) SHA-256 `ad42d332e4cc1f91ef7d8e325d7a7414cc16c71bec51ba63bbe33b8d236e3c7d`
- [gpu-requirements.txt](gpu-requirements.txt) SHA-256 `ec9c6c211ba97206f7389681ba0b39d9414ddbb40505499f4b92fb0a6c3d119b`

## Verified CPU environment

The user approved the Windows CPU installation on 2026-12-07. Run these commands from the ReEDS root. The environment was created at a new path outside the checkout.

```powershell
$portCpuEnv = 'C:/Users/Savan/.venvs/reeds-port-cpu'
python -m venv $portCpuEnv
& "$portCpuEnv/Scripts/python.exe" -m pip --isolated install --require-hashes --only-binary=:all: -r docs/port/cpu-requirements.txt
& "$portCpuEnv/Scripts/python.exe" -m pip check
& "$portCpuEnv/Scripts/python.exe" -B tools/reeds_port/smoke_cpu.py
& "$portCpuEnv/Scripts/python.exe" -B -m pytest tests/optimization -q
```

Installation resolved the 28 locked distributions and exited 0. Both pip checks found no broken requirements. The coordinator and independent GoAppGo QA reviewer c0_review each obtained `ok/optimal` from Linopy 0.10.1 and HiGHS 1.15.1. Expected and observed values were 4 MW existing, 3 MW new and a USD 53 objective. All differences were zero against the smoke tolerance of 1e-8 absolute. Both executions exited 0 and passed GAMS/cuOpt module isolation checks.

- Smoke script SHA-256 `c0ca9ef879b822a4fb4710fbbb5b6158ad3c635819879fa09a8462e07e5918b1`
- CPU lock SHA-256 `ad42d332e4cc1f91ef7d8e325d7a7414cc16c71bec51ba63bbe33b8d236e3c7d`

Candidate checks passed 18 tests and 32 subtests. Repository-wide pytest in this deliberately isolated environment stopped at collection because the legacy suite requires h5py and gdxpds. Use the canonical ReEDS environment for the legacy suite. The smoke test establishes local CPU runtime readiness and does not validate model translation, a real-input ReEDS case or GPU execution.


## Verified cuOpt environment

Following user approval, Ubuntu WSL2 installed python3.12-venv and its required Python and libexpat patch packages. The Ubuntu index refresh was necessary because the cached venv package URL returned HTTP 404. The scoped install changed no GPU driver. The guest venv uses Python 3.12.3 and all 71 distributions in the GPU lock. Both locked package installation and pip check exited 0.

```powershell
wsl.exe -d Ubuntu -u root -- apt-get update -o Acquire::Retries=1
wsl.exe -d Ubuntu -u root -- apt-get install -y python3.12-venv
wsl.exe -d Ubuntu -- python3 -m venv /home/avan/.venvs/reeds-port-cuopt
wsl.exe -d Ubuntu -- /home/avan/.venvs/reeds-port-cuopt/bin/python -m pip --isolated install --require-hashes --only-binary=:all: -r /mnt/c/Users/Savan/workspaces/ReEDS/docs/port/gpu-requirements.txt
wsl.exe -d Ubuntu -- /home/avan/.venvs/reeds-port-cuopt/bin/python -m pip check
wsl.exe -d Ubuntu -- env CUDA_VISIBLE_DEVICES=GPU-96849f54-8a61-b778-881b-515a15a1a90a /home/avan/.venvs/reeds-port-cuopt/bin/python -B /mnt/c/Users/Savan/workspaces/ReEDS/tools/reeds_port/smoke_gpu.py
```

The first GPU smoke exited 0. CUDA reported the RTX 5080 and the selected physical UUID. cuOpt 26.10.1 with Linopy 0.10.1 used CUDA 12.9 and the barrier solver. The log reported 11 iterations and optimal termination. Expected x, y and objective were 1, 1 and 2. Observed values were 1.0000000028135634, 1.0000000028135632 and 2.0000000056271263. The independent objective matched and the maximum row violation was zero. Absent GAMS, GDX and HiGHS module checks passed. The pre-run GPU query recorded 490 MiB free. That sample establishes neither peak VRAM nor capacity for a real-input run.

Artifacts for the first execution are under C:/Users/Savan/AppData/Local/Temp/reeds-cuopt-smoke-e49776524b174e28b9fd6b791f790a9e.

- Smoke script SHA-256 `fe43e2552f1ffccb2b6788bdbce55e357973ef2a7dc94ca704a4d8867792a78c`
- GPU lock SHA-256 `ec9c6c211ba97206f7389681ba0b39d9414dbb40505499f4b92fb0a6c3d119b`
- First solver log SHA-256 `6189e813a121c1586b2ea24ed633905e167a011be71dff86229aca1af67a3b47`

Independent reviewer c0_review repeated the GPU smoke command with exit 0. cuOpt again reported the same physical RTX 5080 UUID, 11 barrier iterations, optimal termination, objective 2.0000000056271263 and zero maximum row violation. The independent smoke log is at C:/Users/Savan/AppData/Local/Temp/reeds-gpu-smoke-qa-797d3a2f3cc54ca5afb3ad903e4b0724.log with SHA-256 `cf2ac7215dad4416bcb35ed92c7462f6eae7ff03192f4cca53a7bd9cc97c0d01`.
