
#include <time.h>
typedef struct { char s[256]; } ers_str;
#ifdef _WIN32
#include <windows.h>
static void ers_wait(int ms) { fflush(stdout); if (ms > 0) Sleep(ms); }
static void ers_clear(void) { fflush(stdout); system("cls"); }
#else
#include <unistd.h>
static void ers_wait(int ms) { fflush(stdout); if (ms > 0) usleep(ms * 1000); }
static void ers_clear(void) { fflush(stdout); system("clear"); }
#endif
static int ers_index(long long i, int size, int line) {
    if (i < 0 || i >= size) {
        printf("Строка %d: номер %lld вне массива (0..%d)\n", line, i, size - 1);
        exit(1);
    }
    return (int) i;
}
static void ers_color(int color) {
    fflush(stdout);
#ifdef _WIN32
    SetConsoleTextAttribute(GetStdHandle(STD_OUTPUT_HANDLE), (WORD) color);
#else
    if (color == 7) printf("\033[0m");
    else printf("\033[%dm", color == 9 ? 94 : color == 10 ? 92 : color == 11 ? 96 :
                color == 12 ? 91 : color == 13 ? 95 : color == 14 ? 93 : color == 15 ? 97 : 30);
#endif
}
static int ers_random(int low, int high) {
    if (high < low) return low;
    /* на Windows rand() даёт только 15 бит, поэтому склеиваем три вызова */
    unsigned int n = ((unsigned) rand() << 30) ^ ((unsigned) rand() << 15) ^ (unsigned) rand();
    unsigned int span = (unsigned) high - (unsigned) low + 1u;
    if (span) n %= span;
    return (int) ((unsigned) low + n);
}
static void ers_copy(char *to, const char *from) {
    char temp[256];
    snprintf(temp, sizeof temp, "%s", from);
    strcpy(to, temp);
}
static void ers_ask_str(char *to) {
    fflush(stdout);
    if (!fgets(to, 256, stdin)) to[0] = 0;
    else if (!strchr(to, '\n')) {          /* остаток длинной строки выбрасываем */
        int c;
        while ((c = getchar()) != '\n' && c != EOF) {}
    }
    to[strcspn(to, "\r\n")] = 0;
}
static void ers_ask_int(int *to) {
    char temp[256];
    ers_ask_str(temp);
    *to = atoi(temp);
}

#ifdef _WIN32
#include <conio.h>
static void ers_key(char *to) {
    const char *name = 0;
    int c;
    fflush(stdout);
    to[0] = 0;
    if (!_kbhit()) return;
    c = _getch();
    if (c == 0 || (c == 224 && _kbhit())) {   /* стрелки и F-клавиши */
        c = _getch();
        if (c == 72) name = "up";
        if (c == 80) name = "down";
        if (c == 75) name = "left";
        if (c == 77) name = "right";
    } else if (c == 27) name = "esc";
    else if (c == 32) name = "space";
    else if (c == 13) name = "enter";
    else { to[0] = (char) c; to[1] = 0; }
    if (name) strcpy(to, name);
}
#else
static void ers_key(char *to) { to[0] = 0; }   /* только Windows */
#endif

static int ers_nonzero(int x, int line) {
    if (!x) { printf("Строка %d: деление на ноль\n", line); exit(1); }
    return x;
}
static int ers_min(int a, int b) { return a < b ? a : b; }
static int ers_max(int a, int b) { return a > b ? a : b; }
static int ers_root(int x) {
    long long r = 0;
    while ((r + 1) * (r + 1) <= x) r++;
    return (int) r;
}
static int ers_pow(int a, int b) {
    int r = 1;
    while (b-- > 0) r *= a;
    return r;
}
static void ers_join(char *to, const char *a, const char *b) {
    char temp[256];
    snprintf(temp, sizeof temp, "%s%s", a, b);
    temp[255] = 0;
    strcpy(to, temp);
}
static void ers_case(char *s, int up) {   /* латиница и русские буквы cp866 */
    for (; *s; s++) {
        unsigned char c = (unsigned char) *s;
        if (up && c >= 'a' && c <= 'z') c -= 32;
        else if (!up && c >= 'A' && c <= 'Z') c += 32;
#ifdef _WIN32
        else if (up && c >= 0xA0 && c <= 0xAF) c -= 32;
        else if (up && c >= 0xE0 && c <= 0xEF) c -= 80;
        else if (up && c == 0xF1) c = 0xF0;
        else if (!up && c >= 0x80 && c <= 0x8F) c += 32;
        else if (!up && c >= 0x90 && c <= 0x9F) c += 80;
        else if (!up && c == 0xF0) c = 0xF1;
#endif
        *s = (char) c;
    }
}
static void ers_charat(char *to, const char *from, int i) {
    char c = (i >= 0 && i < (int) strlen(from)) ? from[i] : 0;
    to[0] = c;
    to[1] = 0;
}
static void ers_load(char *to, const char *name) {
    FILE *f = fopen(name, "r");
    to[0] = 0;
    if (!f) return;
    if (!fgets(to, 256, f)) to[0] = 0;
    to[strcspn(to, "\r\n")] = 0;
    fclose(f);
}
static int ers_exists(const char *name) {
    FILE *f = fopen(name, "r");
    if (!f) return 0;
    fclose(f);
    return 1;
}
static int ers_clock(int minute) {
    time_t now = time(NULL);
    struct tm *t = localtime(&now);
    return minute ? t->tm_min : t->tm_hour;
}
static void ers_pause(void) {
    char temp[256];
    printf("Нажми Enter...");
    ers_ask_str(temp);
}
#ifdef _WIN32
static void ers_goto(int x, int y) {
    COORD p;
    p.X = (SHORT) x; p.Y = (SHORT) y;
    fflush(stdout);
    SetConsoleCursorPosition(GetStdHandle(STD_OUTPUT_HANDLE), p);
}
static void ers_cursor(int on) {
    CONSOLE_CURSOR_INFO info;
    info.dwSize = 25; info.bVisible = on != 0;
    fflush(stdout);
    SetConsoleCursorInfo(GetStdHandle(STD_OUTPUT_HANDLE), &info);
}
static void ers_bgcolor(int color) {
    CONSOLE_SCREEN_BUFFER_INFO info;
    HANDLE h = GetStdHandle(STD_OUTPUT_HANDLE);
    fflush(stdout);
    if (color == 7) { SetConsoleTextAttribute(h, 7); return; }
    if (!GetConsoleScreenBufferInfo(h, &info)) return;
    SetConsoleTextAttribute(h, (WORD) ((info.wAttributes & 0x0F) | (color << 4)));
}
static void ers_title(const char *s) {
    WCHAR w[256];
    MultiByteToWideChar(866, 0, s, -1, w, 256);
    SetConsoleTitleW(w);
}
static void ers_message(const char *title, const char *text) {
    WCHAR a[256], b[256];
    MultiByteToWideChar(866, 0, title, -1, a, 256);
    MultiByteToWideChar(866, 0, text, -1, b, 256);
    fflush(stdout);
    MessageBoxW(0, b, a, MB_OK);
}
static void ers_beep(int freq, int ms) { fflush(stdout); Beep(freq, ms); }
#else
static void ers_goto(int x, int y) { printf("\033[%d;%dH", y + 1, x + 1); }
static void ers_cursor(int on) { printf(on ? "\033[?25h" : "\033[?25l"); }
static void ers_bgcolor(int color) { if (color == 7) printf("\033[0m"); }
static void ers_title(const char *s) { printf("\033]0;%s\007", s); }
static void ers_message(const char *title, const char *text) { printf("[%s] %s\n", title, text); }
static void ers_beep(int freq, int ms) { (void) freq; (void) ms; putchar('\a'); }
#endif
