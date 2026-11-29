/* Fault injection for the "@mem" and "@file" input lines.

   Same failures as ChiselBench's libmemwrap / libfilewrap (every malloc fails, or
   every stdio call fails), but the failures switch off just before gcov writes its
   counters at exit. With the original libraries gcov's own malloc/fdopen also failed,
   so the run crashed at exit and its coverage was lost.

   Build with -DMEMFAIL or -DFILEFAIL (no --coverage). */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>

int fault_active = 0;
__attribute__((constructor(101))) static void faults_on(void) { fault_active = 1; }
/* destructors run high-priority-number first, so this runs before gcov's (100) */
__attribute__((destructor(101))) static void faults_off(void) { fault_active = 0; }

#ifdef MEMFAIL
extern void *__libc_malloc(size_t);
extern void *__libc_realloc(void *, size_t);
extern void *__libc_calloc(size_t, size_t);
void *malloc(size_t n) { return fault_active ? NULL : __libc_malloc(n); }
void *realloc(void *p, size_t n) { return fault_active ? NULL : __libc_realloc(p, n); }
void *calloc(size_t a, size_t b) { return fault_active ? NULL : __libc_calloc(a, b); }
#endif

#ifdef FILEFAIL
#define REAL(name) ((__typeof__(&name))dlsym(RTLD_NEXT, #name))
int fclose(FILE *s) { return fault_active ? -1 : REAL(fclose)(s); }
FILE *fdopen(int h, const char *t) { return fault_active ? NULL : REAL(fdopen)(h, t); }
FILE *fopen(const char *f, const char *m) { return fault_active ? NULL : REAL(fopen)(f, m); }
int ferror(FILE *s) { return fault_active ? 1000 : REAL(ferror)(s); }
int fflush(FILE *s) { return fault_active ? -1 : REAL(fflush)(s); }
char *fgets(char *b, int n, FILE *s) { return fault_active ? NULL : REAL(fgets)(b, n, s); }
int fileno(FILE *s) { return fault_active ? -1 : REAL(fileno)(s); }
int fputc(int c, FILE *s) { return fault_active ? -2 : REAL(fputc)(c, s); }
int fputs(const char *str, FILE *s) { return fault_active ? -2 : REAL(fputs)(str, s); }
FILE *freopen(const char *f, const char *m, FILE *s) { return fault_active ? NULL : REAL(freopen)(f, m, s); }
int fseek(FILE *s, long o, int w) { return fault_active ? 1 : REAL(fseek)(s, o, w); }
int fsetpos(FILE *s, const fpos_t *p) { return fault_active ? 1 : REAL(fsetpos)(s, p); }
long ftell(FILE *s) { return fault_active ? -1L : REAL(ftell)(s); }
int setvbuf(FILE *s, char *b, int t, size_t n) { return fault_active ? 1 : REAL(setvbuf)(s, b, t, n); }
int vfprintf(FILE *s, const char *f, va_list a) { return fault_active ? -1 : REAL(vfprintf)(s, f, a); }
int vfscanf(FILE *s, const char *f, va_list a) { return fault_active ? -1 : REAL(vfscanf)(s, f, a); }
int vfwprintf(FILE *s, const wchar_t *f, va_list a) { return fault_active ? -1 : REAL(vfwprintf)(s, f, a); }
int fprintf(FILE *s, const char *f, ...) {
  if (fault_active) return -2;
  va_list a;
  va_start(a, f);
  int r = REAL(vfprintf)(s, f, a);
  va_end(a);
  return r;
}
#endif
