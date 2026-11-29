/* Linked into every build (without --coverage): flush gcov counters when the
   program crashes, so coverage from crashing runs is not lost. */
#include <signal.h>
extern void __gcov_dump(void);
extern int fault_active __attribute__((weak)); /* set by faults.c */
static void on_crash(int sig) {
  if (&fault_active) fault_active = 0;
  __gcov_dump();
  signal(sig, SIG_DFL);
  raise(sig);
}
__attribute__((constructor)) static void install(void) {
  signal(SIGSEGV, on_crash);
  signal(SIGABRT, on_crash);
  signal(SIGBUS, on_crash);
  signal(SIGFPE, on_crash);
}
