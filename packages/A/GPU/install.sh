#!/usr/bin/env bash
# Pass only the previously verified persistent mount. Never reuse an existing prefix.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd -P)"
disk="$(realpath -e "${1:?verified mount required}")"
[[ "$disk" != / && -d "$disk" && -w "$disk" ]]
mountpoint -q "$disk"
[[ "$(findmnt -no FSTYPE --target "$disk")" != tmpfs ]]
[[ $(df -B1 --output=avail "$disk" | tail -1) -ge 37580963840 ]]
[[ "$(uname -m)" == x86_64 ]]
grep -qx 'VERSION_ID="22.04"' /etc/os-release
cd "$here"
echo 'afd072282556dbf73dd586303e1a428350cb78b81e8ed0e4e77874bf501ea7a5  linux.lock' | sha256sum -c -
root="$disk/archflow-gpu"
mkdir "$root"
mkdir "$root"/{code,models,cache,inputs,outputs,locks,logs,metrics,tmp}
export TMPDIR="$root/tmp" CONDA_PKGS_DIRS="$root/cache/conda" HF_HOME="$root/cache/hf"
export PYTHONNOUSERSITE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
unset PYTHONPATH
cp linux.lock "$root/locks/"
timeout 240 conda create --override-channels -c https://repo.anaconda.com/pkgs/main -y -p "$root/env" python=3.11 pip
py="$root/env/bin/python"
timeout 720 "$py" -I -m pip --isolated install --no-cache-dir --require-hashes --no-deps --only-binary=:all: --retries 1 --timeout 35 --index-url https://pypi.org/simple -r linux.lock
"$py" -I -m pip check
"$py" -I -m pip freeze --all > "$root/locks/installed.txt"
conda list -p "$root/env" --explicit > "$root/locks/conda-explicit.txt"
echo 'Installation complete. Run separate GPU verification before downloading weights.'
