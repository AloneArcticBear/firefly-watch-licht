/* #claude  Akku-Reserve: faehrt einen nachgebauten Akku mit Licht leer, einmal mit und einmal ohne Dimmen. */
#define main lernen_main
#include "lernen_claude.c"
#undef main
#include <sys/wait.h>
#include <unistd.h>
typedef struct { double ab, aus, rest; int dim_aus, stufe, auf, null_, min; } erg_t;   /* Stunden bis zum Dimmen und bis dunkel */
static double sack = 0.12; static int gelernt;
static erg_t fahrt(const mode_t *m, double start, int mit)
{
    erg_t r = { -1, -1, 0, 0, 0, 0, 0, 100 }; int fd[2]; if (pipe(fd)) abort();
    if (!fork()) {
        memset(flash, 0xFF, sizeof flash); app_init(); soc_ = start; lauf(20, 1); clock0 = 1092 * 86400 + 6 * 3600; clock_ok = 1;
        cfg.mode_count = 1; cfg.m[0] = *m; if (gelernt) { use.load = 60000; use.used = (uint16_t)(wahr * 60000 / 100000); }
        taste(); if (!light) abort();
        int alt = dim, tief = 0; double t = 0;                      /* ohne Reserve: aus nach 3 Messungen im Abstand von 10 s mit hoechstens 730, wie bis Firmware 13 */
        uint32_t mess = ticks;
        for (; light && tief < 3 && t < 60 * 3600; t += 28.0 / HZ) {
            for (int i = 0; i < 4; i++) {
                if (!mit) dim = dim_to = 100;
                int s = 0; for (int k = 0; k < LEDS; k++) { s += lv[k]; if (light && !bat_cut && level_now(&cfg.m[0], k, ticks - t_fx) && !lv[k] && !show) r.null_++; }
                soc_ -= (s * wahr / 1000 / 3600 + ruhe / 86400) * 7 / HZ; soc_ = soc_ < 0.5 ? 0.5 : soc_;
                volt = (int)((soc_ >= 98 ? 853 + (soc_ - 98) * 10.5 : 725 + (soc_ - 1) * 128 / 97.0) - s * sack + (R(5) - 2.0));
                ticks += 7; app_poll(); app_poll(); t_use = ticks;
            }
            if (!mit && ticks - mess >= 10 * HZ) { mess = ticks; tief = volt > 730 ? 0 : tief + 1; }
            if (dim < 100 && r.ab < 0) r.ab = t / 3600;
            if (abs(dim - alt) > r.stufe) r.stufe = abs(dim - alt);
            if (dim > alt) r.auf++;
            if (light) { r.dim_aus = dim; if (dim < r.min) r.min = dim; } alt = dim;
        }
        r.aus = t / 3600; r.rest = soc_; if (write(fd[1], &r, sizeof r) != sizeof r) abort(); _exit(0);
    }
    int st; wait(&st); if (st || read(fd[0], &r, sizeof r) != sizeof r) { puts("ABBRUCH"); exit(1); } close(fd[0]); close(fd[1]); return r;
}
int main(int ac, char **av)
{
    static const mode_t M[] = { { { 20, 0, 0, 20, 0 }, { 0 }, { 16, 16, 16, 16, 16 } }, { { 60, 40, 40, 30, 0 }, { 0 }, { 16, 16, 16, 16, 16 } },
                                { { 0, 60, 60, 30, 0 }, { 0, 1, 0x81, 0, 0 }, { 12, 12, 12, 12, 12 } }, { { 100, 0, 0, 0, 0 }, { 3, 0, 0, 0, 0 }, { 16, 16, 16, 16, 16 } }, { { 3, 0, 0, 2, 0 }, { 0 }, { 16, 16, 16, 16, 16 } } };
    int schlecht = 0; wahr = ac > 1 ? atof(av[1]) : 150; sack = ac > 2 ? atof(av[2]) : 0.12; gelernt = ac > 3 ? atoi(av[3]) : 1;
    for (int i = 0; i < 5; i++) {
        erg_t a = fahrt(&M[i], 32, 0), b = fahrt(&M[i], 32, 1); double vor = a.aus - b.ab, nach = b.aus - b.ab;
        int gut = b.aus >= a.aus * 0.99 && b.stufe <= 4 && !b.null_ && (b.aus >= 59 || (b.dim_aus <= 35 && b.ab >= 0));
        printf("%s Modus %d, Verbrauch %.0f, Einbruch %.2f, %s: dimmt nach %.2f h, dann noch %.2f h statt %.2f h, zuletzt %d %%, Rest %.1f/%.1f, hoch %d, Stufe %d, dunkel %d\n", gut ? "OK  " : "!!  ", i + 1, wahr, sack, gelernt ? "gelernt" : "neu", b.ab, nach, vor, b.dim_aus, a.rest, b.rest, b.auf, b.stufe, b.null_);
        schlecht |= !gut;
    }
    return schlecht;
}
