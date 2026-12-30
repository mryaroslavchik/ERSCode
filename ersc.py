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
        sys.exit("Использование: ersc [--run] [--syscd] файл.ers")

    src = Path(args[0])
    if src.suffix.lower() != ".ers" or not src.is_file():
        sys.exit("Нужен существующий файл .ers")

    # --- кернел-мод включается только по флагу ---
    if use_syscd:
        try:
            import ersk
        except ImportError:
            sys.exit("Флаг --syscd указан, но ersk.py не найден рядом с ersc.py")
        # патчим один раз за запуск
        ersk.patch_compiler(Compiler)
        ersk.patch_compile(Compiler)
        for cmd in ("asmfunc", "endasm", "kernel", "endkernel",
                    "reg", "callasm", "interrupt",
                    "memread", "memwrite", "port"):
            if cmd not in COMMANDS:
                COMMANDS.append(cmd)
        print("[syscd] кернел-мод включён")

    try:
        c_code = Compiler(src.read_text(encoding="utf-8-sig"), src).compile()
    except ErsError as e:
        sys.exit(f"Ошибка. {e}")

    # отдельное имя, чтобы не затереть твой .c файл
    c_file = src.with_name(src.stem + "_ers_tmp.c")
    exe = src.with_suffix(".exe")
    c_file.write_text(c_code, encoding="cp866", errors="replace")  # русские буквы в cmd
    tcc = Path(__file__).parent / "tcc" / "tcc.exe"
    try:
        result = subprocess.run([str(tcc), str(c_file), "-o", str(exe), "-luser32"])
    except FileNotFoundError:
        sys.exit(f"Не найден {tcc}")
    if result.returncode != 0:
        sys.exit(f"tcc не смог собрать программу, C-код: {c_file}")
    c_file.unlink()
    print("Готово:", exe)
    if run:
        sys.stdout.flush()
        sys.exit(subprocess.run([str(exe.resolve())]).returncode)


if __name__ == "__main__":
    main()
