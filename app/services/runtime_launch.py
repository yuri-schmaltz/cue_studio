"""Prepare the process context required by WanGP's import-time startup."""
import os
import sys


def prepare_wgp_process(app_dir: str) -> list[str]:
    original_argv = sys.argv[:]
    launch_args = original_argv[1:]
    os.chdir(app_dir)

    if "--offline-strict" in launch_args:
        os.environ.setdefault("CUE_OFFLINE_STRICT", "1")
        print("[Cue Studio] Modo OFFLINE-STRICT ativo: egress remoto bloqueado (loopback permitido).")

    wgp_args = ["wgp.py", "--multiple-images"]
    if config_dir := os.environ.get("CUE_CONFIG_DIR"):
        wgp_args.extend(["--config", config_dir])
    if "--compile" in launch_args:
        wgp_args.append("--compile")
    sys.argv = wgp_args
    return original_argv
