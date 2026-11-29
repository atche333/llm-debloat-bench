/* Linked into every build (without --coverage) so coverage is never lost:
   - on crashes (SIGSEGV, SIGABRT, SIGBUS, SIGFPE) and SIGPIPE, and
   - on _exit(): gnulib's close_stdout() ends write-error runs with _exit(), which
     skips gcov's exit handler. The build passes -Wl,--wrap=_exit so the program's
     _exit calls come here first. */
#include <signal.h>
extern void __gcov_dump(void);
extern void __real__exit(int);
extern int fault_active __attribute__((weak)); /* set by faults.c */

static void flush(void) {
  if (&fault_active) fault_active = 0;
  __gcov_dump();
}
void __wrap__exit(int status) {
  flush();
  __real__exit(status);
}
static void on_signal(int sig) {
  flush();
  signal(sig, SIG_DFL);
  raise(sig);
}
__attribute__((constructor)) static void install(void) {
  signal(SIGSEGV, on_signal);
  signal(SIGABRT, on_signal);
  signal(SIGBUS, on_signal);
  signal(SIGFPE, on_signal);
  signal(SIGPIPE, on_signal);
}
