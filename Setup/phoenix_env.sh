#!/usr/bin/env bash

TOOLCHAIN_DIR="${HOME}/riscv_toolchain/riscv64-unknown-elf-gcc-8.3.0-2019.08.0-x86_64-linux-ubuntu14"
LOCAL_TOOLS_DIR="${HOME}/.local/phoenix-tools"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WRAPPER_DIR="${SCRIPT_DIR}/bin"
SYSTEM_IVERILOG="/usr/local/bin/iverilog"
SYSTEM_VVP="/usr/local/bin/vvp"

# Prefer an already visible RISC-V toolchain in PATH. This keeps the
# environment script compatible with both the bundled local toolchain and
# distro/user-installed toolchains.
if command -v riscv64-unknown-elf-gcc >/dev/null 2>&1; then
    TOOLCHAIN_READY=1
elif [ -d "${TOOLCHAIN_DIR}" ]; then
    export PATH="${TOOLCHAIN_DIR}/bin:${TOOLCHAIN_DIR}/riscv64-unknown-elf/bin:${PATH}"
    TOOLCHAIN_READY=1
else
    echo "phoeniX toolchain not found in PATH or at: ${TOOLCHAIN_DIR}" >&2
    return 1 2>/dev/null || exit 1
fi

if [ -x "${SYSTEM_IVERILOG}" ] && [ -x "${SYSTEM_VVP}" ]; then
    export PATH="/usr/local/bin:${PATH}"
elif [ -d "${LOCAL_TOOLS_DIR}/usr/bin" ]; then
    export PATH="${WRAPPER_DIR}:${LOCAL_TOOLS_DIR}/usr/bin:${PATH}"
fi
