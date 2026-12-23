/* Runs process.py as a child, so macOS privacy permissions belong to the
   "Note Garden" app only and not to every Python script on this Mac.
   install.sh compiles this and fills in PYTHON and SCRIPT. */
#include <spawn.h>
#include <sys/wait.h>
extern char **environ;
int main(void) {
    char *args[] = {PYTHON, SCRIPT, 0};
    pid_t pid; int status;
    if (posix_spawn(&pid, args[0], 0, 0, args, environ)) return 1;
    if (waitpid(pid, &status, 0) < 0) return 1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
