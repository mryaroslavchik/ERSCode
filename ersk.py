"""ERSCode kernel mode:  py ersk.py kernel.ers  ->  os.img (boots in QEMU).
Lives next to ersc.py. Requires nasm, gcc, ld, objcopy."""
import os
import re
import subprocess
import sys
from pathlib import Path

import ersc

BOOT = r"""
bits 16
org 0x7C00
    cli
    xor ax, ax
    mov ds, ax
    mov es, ax
    mov ss, ax
    mov sp, 0x7C00
    mov [drive], dl
    mov si, packet
    mov ah, 0x42            ; read the kernel from disk
    mov dl, [drive]
    int 0x13
    jc fail
    mov ax, 0x0003          ; 80x25 text mode
    int 0x10
    cli
    in al, 0x92             ; A20
    or al, 2
    out 0x92, al
    lgdt [gdtr]
    mov eax, cr0
    or al, 1
    mov cr0, eax
    jmp 0x08:pm
fail:
    hlt
    jmp fail
bits 32
pm:
    mov ax, 0x10
    mov ds, ax
    mov es, ax
    mov fs, ax
    mov gs, ax
    mov ss, ax
    mov esp, 0x90000
    cld
    mov eax, 0x10000
    jmp eax
align 4
packet: db 16, 0
        dw SECTORS, 0, 0x1000
        dq 1
gdt:    dq 0, 0x00CF9A000000FFFF, 0x00CF92000000FFFF
gdtr:   dw 23
        dd gdt
drive:  db 0
times 510-($-$$) db 0
dw 0xAA55
"""

LINKER = """
SECTIONS {
  . = 0x10000;
  .text : { *(.text) *(.text.*) *(.rdata*) *(.rodata*) *(.data*) *(.bss*) *(COMMON) }
  /DISCARD/ : { *(.eh_frame*) *(.comment) *(.idata*) }
}
"""

RUNTIME = r'''
#include <stddef.h>
#include <stdarg.h>
__asm__(".text\n call _kmain\n 1: hlt\n jmp 1b\n");

static inline unsigned char inb(unsigned short p) {
    unsigned char v; __asm__ volatile("inb %1, %0" : "=a"(v) : "Nd"(p)); return v;
}
static inline void outb(unsigned short p, unsigned char v) {
    __asm__ volatile("outb %0, %1" :: "a"(v), "Nd"(p));
}

/* ---- screen ---- */
static volatile unsigned short *const vga = (unsigned short *) 0xB8000;
static int cur = 0, attr = 7;
static void move_cursor(void) {
    outb(0x3D4, 14); outb(0x3D5, cur >> 8);
    outb(0x3D4, 15); outb(0x3D5, cur & 255);
}
static void ers_clear(void) {
    for (int i = 0; i < 2000; i++) vga[i] = (attr << 8) | ' ';
    cur = 0; move_cursor();
}
static void ers_color(int c) { attr = c; }
static int putchar(int c) {
    if (c == '\n') cur += 80 - cur % 80;
    else if (c == '\b') { if (cur) vga[--cur] = (attr << 8) | ' '; }
    else vga[cur++] = (attr << 8) | (unsigned char) c;
    if (cur >= 2000) {
        for (int i = 0; i < 1920; i++) vga[i] = vga[i + 80];
        for (int i = 1920; i < 2000; i++) vga[i] = (attr << 8) | ' ';
        cur -= 80;
    }
    move_cursor();
    return c;
}
static void print(const char *s) { while (*s) putchar(*s++); }
static int puts(const char *s) { print(s); putchar('\n'); return 0; }
static void print_num(long long v) {
    char buf[12]; int n = 0;
    if (v < 0) { putchar('-'); v = -v; }
    unsigned u = (unsigned) v;
    do { buf[n++] = '0' + u % 10; u /= 10; } while (u);
    while (n) putchar(buf[--n]);
}
static int printf(const char *f, ...) {
    va_list a; va_start(a, f);
    for (; *f; f++) {
        if (*f != '%') { putchar(*f); continue; }
        f++;
        if (*f == 's') print(va_arg(a, const char *));
        else if (*f == 'd') print_num(va_arg(a, int));
        else if (*f == 'l') { f += 2; print_num(va_arg(a, long long)); }
    }
    va_end(a); return 0;
}

/* ---- strings and memory ---- */
void *memset(void *d, int c, size_t n) { char *p = d; while (n--) *p++ = c; return d; }
void *memcpy(void *d, const void *s, size_t n) { char *p = d; const char *q = s; while (n--) *p++ = *q++; return d; }
static int strcmp(const char *a, const char *b) {
    while (*a && *a == *b) a++, b++;
    return (unsigned char) *a - (unsigned char) *b;
}
static void ers_copy(char *to, const char *from) {
    int i = 0;
    while (from[i] && i < 255) { to[i] = from[i]; i++; }
    to[i] = 0;
}

/* ---- keyboard (polling) ---- */
static int shift = 0;
static int read_key(void) {
    static const char low[] = "\0\x1b" "1234567890-=\b\tqwertyuiop[]\n\0asdfghjkl;'`\0\\zxcvbnm,./\0*\0 ";
    static const char up[]  = "\0\x1b" "!@#$%^&*()_+\b\tQWERTYUIOP{}\n\0ASDFGHJKL:\"~\0|ZXCVBNM<>?\0*\0 ";
    unsigned char st = inb(0x64);
    if (!(st & 1)) return 0;
    unsigned char sc = inb(0x60);
    if (st & 0x20) return 0;                          /* this is the mouse */
    if (sc == 0x2A || sc == 0x36) { shift = 1; return 0; }
    if (sc == 0xAA || sc == 0xB6) { shift = 0; return 0; }
    if (sc & 0x80) return 0;
    if (sc == 0x48) return 256;                       /* arrows */
    if (sc == 0x50) return 257;
    if (sc == 0x4B) return 258;
    if (sc == 0x4D) return 259;
    if (sc >= sizeof(low) - 1) return 0;
    return shift ? up[sc] : low[sc];
}
static void ers_key(char *to) {
    static const char *names[] = {"up", "down", "left", "right"};
    int c = read_key();
    to[0] = 0;
    if (!c) return;
    if (c >= 256) ers_copy(to, names[c - 256]);
    else if (c == 27) ers_copy(to, "esc");
    else if (c == ' ') ers_copy(to, "space");
    else if (c == '\n') ers_copy(to, "enter");
    else { to[0] = c; to[1] = 0; }
}
static void ers_ask_str(char *to) {
    int n = 0;
    for (;;) {
        int c = read_key();
        if (c == '\n') break;
        if (c == '\b') { if (n) { n--; putchar('\b'); } }
        else if (c >= ' ' && c < 127 && n < 255) { to[n++] = c; putchar(c); }
    }
    to[n] = 0; putchar('\n');
}
static void ers_ask_int(int *to) {
    char s[256]; int i = 0, v = 0, sign = 1;
    ers_ask_str(s);
    if (s[0] == '-') sign = -1, i = 1;
    while (s[i] >= '0' && s[i] <= '9') v = v * 10 + s[i++] - '0';
    *to = v * sign;
}

/* ---- time and random numbers ---- */
static unsigned pit(void) {
    outb(0x43, 0);
    unsigned lo = inb(0x40);
    return lo | (inb(0x40) << 8);
}
static void ers_wait(int ms) {
    while (ms-- > 0) {
        unsigned start = pit();
        while (((start - pit()) & 0xFFFF) < 1193) { }
    }
}
static unsigned seed;
static int ers_random(int low, int high) {
    if (high < low) return low;
    seed = seed * 1103515245u + 12345u;
    return low + (seed >> 16) % (unsigned) (high - low + 1);
}
static int ers_index(long long i, int size, int line) {
    if (i < 0 || i >= size) {
        printf("Line %d: array index out of range\n", line);
        for (;;) __asm__ volatile("cli; hlt");
    }
    return (int) i;
}
'''

START = '''int kmain(void) {
    { unsigned lo, hi; __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi)); seed = lo; }
    outb(0x43, 0x34); outb(0x40, 0); outb(0x40, 0);
    ers_clear();
'''


class KernelCompiler(ersc.Compiler):
    def statement(self):
        self.num, _, text = self.lines[self.pos]
        if not text.isascii():
            self.error("only ASCII is supported in the kernel for now (VGA has no Cyrillic)")
        if text.startswith("import "):
            self.error("import does not work in the kernel")
        if m := re.fullmatch(r"key\s*\(\s*([A-Za-z_]\w*)\s*\)", text):
            self.pos += 1
            if m[1] not in self.globals and m[1] not in (self.locals or {}):
                self.declare(m[1], "str")
            if self.lookup(m[1]) != ("str", False):
                self.error("key can only store into a string variable")
            return [f"ers_key(v_{m[1]});"]
        if m := re.fullmatch(r"port\s+out\s+(\S+)[\s,]+(\S+)", text):
            self.pos += 1
            port, pk = self.expression(m[1])
            value, vk = self.expression(m[2])
            if pk != "int" or vk != "int":
                self.error("port out works only with numbers")
            return [f"outb({port}, {value});"]
        if m := re.fullmatch(r"inf\s+([A-Za-z_]\w*)\s+port\s+in\s+(\S+)", text):
            self.pos += 1
            port, pk = self.expression(m[2])
            if pk != "int":
                self.error("port in expects a port number")
            self.declare(m[1], "int")
            return [f"v_{m[1]} = inb({port});"]
        return super().statement()

    def compile(self):
        body = super().compile().split(ersc.RUNTIME, 1)[1]
        head, main = body.split("int main(void) {\n", 1)
        main = re.sub(r"\s*#ifdef _WIN32\n.*?#endif\n", "\n", main, flags=re.S)
        main = re.sub(r"\s*srand\(.*\n", "\n", main)
        return RUNTIME + head + START + main


def run(*command):
    try:
        if subprocess.run(command).returncode != 0:
            sys.exit(f"Failed at step: {command[0]}")
    except FileNotFoundError:
        sys.exit(f"Program not found: {command[0]}")


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: py ersk.py kernel.ers")
    src = Path(sys.argv[1]).resolve()
    try:
        code = KernelCompiler(src.read_text(encoding="utf-8-sig")).compile()
    except ersc.ErsError as e:
        sys.exit(f"Error. {e}")

    out = src.parent / "build"
    out.mkdir(exist_ok=True)
    os.chdir(out)
    Path("kernel.c").write_text(code, encoding="ascii", errors="replace")
    Path("link.ld").write_text(LINKER)
    prefix = os.environ.get("ERSK_PREFIX", "")
    run(prefix + "gcc", "-m32", "-ffreestanding", "-fno-pic", "-fno-stack-protector",
        "-fno-asynchronous-unwind-tables", "-fno-toplevel-reorder", "-fno-builtin",
        "-mno-stack-arg-probe", "-fno-tree-loop-distribute-patterns",
        "-c", "kernel.c", "-o", "kernel.o")
    run(prefix + "ld", "-m", "i386pe", "--image-base", "0", "-T", "link.ld", "-o", "kernel.tmp", "kernel.o")
    run(prefix + "objcopy", "-O", "binary", "kernel.tmp", "kernel.bin")

    kernel = Path("kernel.bin").read_bytes()
    sectors = (len(kernel) + 511) // 512
    if sectors > 127:
        sys.exit("The kernel is over 63 KB, this bootloader cannot read that much")
    Path("boot.asm").write_text(BOOT.replace("SECTORS", str(sectors)))
    run("nasm", "-f", "bin", "boot.asm", "-o", "boot.bin")
    image = Path("boot.bin").read_bytes() + kernel
    (src.parent / "os.img").write_bytes(image.ljust(1474560, b"\0"))
    print(f"Done: os.img (kernel {len(kernel)} bytes)")


if __name__ == "__main__":
    main()