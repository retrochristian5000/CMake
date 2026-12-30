#include <uv.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
extern void uv__io_poll(uv_loop_t*, int);
static volatile sig_atomic_t interruptions;
static const int budget = 400;
static void handle_signal(int sig) { (void) sig; ++interruptions; }
static void on_poll(uv_poll_t* p, int status, int events) {
  (void)p; (void)status; (void)events; abort();
}
static void* interrupt_poll(void* arg) {
  pthread_t target = *(pthread_t*)arg;
  for (int i = 0; i < 6; ++i) {
    struct timespec delay = {0, 40000000L};
    nanosleep(&delay, NULL);
    if (pthread_kill(target, SIGUSR1) != 0) abort();
  }
  return NULL;
}
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "failed: %s\n", #x); return 1; } } while (0)
int main(int argc, char** argv) {
  int metrics = argc > 1 && strcmp(argv[1], "metrics") == 0;
  int interrupted = argc == 1 || metrics;
  uv_loop_t loop;
  uv_poll_t watcher;
  pthread_t worker, main_thread = pthread_self();
  struct sigaction action = {0}, old;
  int sockets[2];
  action.sa_handler = handle_signal;
  sigemptyset(&action.sa_mask);
  CHECK(sigaction(SIGUSR1, &action, &old) == 0);
  CHECK(socketpair(AF_UNIX, SOCK_STREAM, 0, sockets) == 0);
  CHECK(uv_loop_init(&loop) == 0);
  if (metrics)
    CHECK(uv_loop_configure(&loop, UV_METRICS_IDLE_TIME) == 0);
  CHECK(uv_poll_init(&loop, &watcher, sockets[0]) == 0);
  CHECK(uv_poll_start(&watcher, UV_READABLE, on_poll) == 0);
  if (interrupted)
    CHECK(pthread_create(&worker, NULL, interrupt_poll, &main_thread) == 0);
  uv_update_time(&loop);
  uint64_t start = uv_hrtime();
  uv__io_poll(&loop, budget);
  double elapsed = (uv_hrtime() - start) / 1000000.0;
  if (interrupted)
    CHECK(pthread_join(worker, NULL) == 0);
  printf("elapsed=%.1fms budget=%dms interruptions=%d\n", elapsed, budget, (int)interruptions);
  CHECK(interrupted ? interruptions >= 4 : interruptions == 0);
  CHECK(elapsed >= budget - 30);
  CHECK(uv_poll_stop(&watcher) == 0);
  uv_close((uv_handle_t*)&watcher, NULL);
  uv_run(&loop, UV_RUN_DEFAULT);
  CHECK(uv_loop_close(&loop) == 0);
  close(sockets[0]); close(sockets[1]);
  CHECK(sigaction(SIGUSR1, &old, NULL) == 0);
  return 0;
}
