import subprocess
import sys
from pathlib import Path

from ers.commands import COMMANDS
from ers.compiler import Compiler
from ers.errors import ErsError


def main():
    args = sys.argv[1:]

    use_syscd = False
    if "--syscd" in args:
        use_syscd = True
        args.remove("--syscd")

    run = "--run" in args
    if run:
        args.remove("--run")

    if len(args) != 1:
        sys.exit("Usage: ersc [--run] [--syscd] file.ers")

    src = Path(args[0])
    if src.suffix.lower() != ".ers" or not src.is_file():
        sys.exit("An existing .ers file is required")

    # --- kernel mode is enabled only by the flag ---
    if use_syscd:
        try:
            import ersk
        except ImportError:
            sys.exit("--syscd was given, but ersk.py was not found next to ersc.py")
        # patch once per run
        ersk.patch_compiler(Compiler)
        ersk.patch_compile(Compiler)
        for cmd in ("asmfunc", "endasm", "kernel", "endkernel",
                    "reg", "callasm", "interrupt",
                    "memread", "memwrite", "port"):
            if cmd not in COMMANDS:
                COMMANDS.append(cmd)
        print("[syscd] kernel mode enabled")

    try:
        c_code = Compiler(src.read_text(encoding="utf-8-sig"), src).compile()
    except ErsError as e:
        sys.exit(f"Error. {e}")

    # separate name so your own .c file is not overwritten
    c_file = src.with_name(src.stem + "_ers_tmp.c")
    exe = src.with_suffix(".exe")
    c_file.write_text(c_code, encoding="cp866", errors="replace")  # so that Russian letters show in cmd
    tcc = Path(__file__).parent / "tcc" / "tcc.exe"
    try:
        result = subprocess.run([str(tcc), str(c_file), "-o", str(exe), "-luser32"])
    except FileNotFoundError:
        sys.exit(f"{tcc} not found")
    if result.returncode != 0:
        sys.exit(f"tcc could not build the program, C code: {c_file}")
    c_file.unlink()
    print("Done:", exe)
    if run:
        sys.stdout.flush()
        sys.exit(subprocess.run([str(exe.resolve())]).returncode)


if __name__ == "__main__":
    main()
