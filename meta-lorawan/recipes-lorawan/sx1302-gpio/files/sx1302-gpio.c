/* SPDX-License-Identifier: MIT */
/*
 * sx1302-gpio - libgpiod v2 reset/power helper for the Waveshare SX1302
 * LoRaWAN Gateway HAT mounted on an ODROID-N2+ 40-pin header.
 *
 * Usage:
 *   sx1302-gpio start   - request the GPIO lines, run the reset sequence and
 *                         stay resident (holding the lines) until stopped.
 *   sx1302-gpio stop    - terminate the resident helper and release the lines.
 *   sx1302-gpio status  - report whether the helper is running.
 *
 * The CS lines GPIOX_10 / GPIOA_4 are owned by the kernel spicc0 driver as
 * cs-gpios and are deliberately not touched here.
 */

#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <gpiod.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define CHIP_NAME "/dev/gpiochip0"
#define PIDFILE   "/var/run/sx1302-gpio.pid"

/*
 * Amlogic G12A/G12B GPIO offsets (dt-bindings/gpio/meson-g12a-gpio.h).
 *
 * Physical 40-pin header pins, from the Waveshare SX1302 HAT schematic
 * (POWER_EN = P18/pin 12, SX1302_RESET = P23/pin 16) translated through
 * the ODROID-N2+ header pinout (meson-g12b-odroid-n2.dtsi gpio-line-names):
 * pin 12 = GPIOX_16, pin 16 = GPIOX_0, pin 15 = GPIOX_7, pin 33 = GPIOX_5.
 * The SX1261/AD5338R reset lines follow the Semtech CoreCell reset script
 * (BCM22/pin 15 and BCM13/pin 33); the Waveshare HAT does not route them
 * to the concentrator module, so driving them is harmless.
 */
#define LINE_POWER_EN       81  /* GPIOX_16 - pin 12, SX1302 power enable */
#define LINE_SX1302_RESET   65  /* GPIOX_0  - pin 16, SX1302 reset */
#define LINE_SX1261_RESET   72  /* GPIOX_7  - pin 15, SX1261 reset (LBT/spectral scan) */
#define LINE_AD5338R_RESET  70  /* GPIOX_5  - pin 33, AD5338R reset (full duplex) */

static const unsigned int hat_lines[] = {
	LINE_POWER_EN,
	LINE_SX1302_RESET,
	LINE_SX1261_RESET,
	LINE_AD5338R_RESET,
};
#define NUM_LINES (sizeof(hat_lines) / sizeof(hat_lines[0]))

static const struct {
	unsigned int offset;
	enum gpiod_line_value value;
} reset_seq[] = {
	{ LINE_POWER_EN,      GPIOD_LINE_VALUE_ACTIVE },
	{ LINE_SX1302_RESET,  GPIOD_LINE_VALUE_ACTIVE },
	{ LINE_SX1302_RESET,  GPIOD_LINE_VALUE_INACTIVE },
	{ LINE_SX1261_RESET,  GPIOD_LINE_VALUE_INACTIVE },
	{ LINE_SX1261_RESET,  GPIOD_LINE_VALUE_ACTIVE },
	{ LINE_AD5338R_RESET, GPIOD_LINE_VALUE_INACTIVE },
	{ LINE_AD5338R_RESET, GPIOD_LINE_VALUE_ACTIVE },
};
/* Sequence identical to upstream tools/reset_lgw.sh. */

static volatile sig_atomic_t keep_running = 1;

static void on_signal(int sig)
{
	(void)sig;
	keep_running = 0;
}

static void delay_ms(unsigned int ms)
{
	struct timespec ts = { .tv_sec = ms / 1000, .tv_nsec = (long)(ms % 1000) * 1000000L };
	while (nanosleep(&ts, &ts) == -1 && errno == EINTR)
		;
}

static int set_line(struct gpiod_line_request *req, unsigned int offset,
		    enum gpiod_line_value value)
{
	if (gpiod_line_request_set_value(req, offset, value) < 0) {
		fprintf(stderr, "sx1302-gpio: failed to set line %u: %s\n",
			offset, strerror(errno));
		return -1;
	}
	return 0;
}

static pid_t read_pid(void)
{
	FILE *fp = fopen(PIDFILE, "r");
	long val;

	if (!fp)
		return -1;
	if (fscanf(fp, "%ld", &val) != 1 || val <= 0) {
		fclose(fp);
		return -1;
	}
	fclose(fp);
	return (pid_t)val;
}

static int pid_alive(pid_t pid)
{
	return kill(pid, 0) == 0 || errno == EPERM;
}

static void remove_own_pidfile(void)
{
	pid_t pid = read_pid();
	if (pid == getpid())
		unlink(PIDFILE);
}

static int write_pidfile(void)
{
	FILE *fp = fopen(PIDFILE, "w");
	if (!fp) {
		fprintf(stderr, "sx1302-gpio: cannot write %s: %s\n",
			PIDFILE, strerror(errno));
		return -1;
	}
	fprintf(fp, "%ld\n", (long)getpid());
	fclose(fp);
	return 0;
}

/* Request the four HAT GPIO lines, apply the reset sequence and hold them. */
static int run_daemon(int ready_fd)
{
	struct gpiod_chip *chip;
	struct gpiod_line_settings *settings;
	struct gpiod_line_config *line_cfg;
	struct gpiod_request_config *req_cfg;
	struct gpiod_line_request *req;
	char result = 'E';
	int ret = 1;

	chip = gpiod_chip_open(CHIP_NAME);
	if (!chip) {
		fprintf(stderr, "sx1302-gpio: cannot open %s: %s\n",
			CHIP_NAME, strerror(errno));
		goto out;
	}

	settings = gpiod_line_settings_new();
	line_cfg = gpiod_line_config_new();
	req_cfg = gpiod_request_config_new();
	if (!settings || !line_cfg || !req_cfg) {
		fprintf(stderr, "sx1302-gpio: out of memory\n");
		goto free_configs;
	}

	gpiod_request_config_set_consumer(req_cfg, "sx1302-gpio");
	if (gpiod_line_settings_set_direction(settings, GPIOD_LINE_DIRECTION_OUTPUT) < 0 ||
	    gpiod_line_settings_set_output_value(settings, GPIOD_LINE_VALUE_INACTIVE) < 0 ||
	    gpiod_line_config_add_line_settings(line_cfg, hat_lines, NUM_LINES, settings) < 0) {
		fprintf(stderr, "sx1302-gpio: cannot configure GPIO lines\n");
		goto free_configs;
	}

	req = gpiod_chip_request_lines(chip, req_cfg, line_cfg);
	if (!req) {
		fprintf(stderr, "sx1302-gpio: cannot request GPIO lines: %s\n",
			strerror(errno));
		goto free_configs;
	}

	gpiod_line_settings_free(settings);
	gpiod_line_config_free(line_cfg);
	gpiod_request_config_free(req_cfg);
	settings = NULL;
	line_cfg = NULL;
	req_cfg = NULL;

	if (write_pidfile() < 0)
		goto release;

	/* Reset sequence (matches tools/reset_lgw.sh in sx1302_hal). */
	for (size_t i = 0; i < sizeof(reset_seq) / sizeof(reset_seq[0]); i++) {
		if (set_line(req, reset_seq[i].offset, reset_seq[i].value) < 0)
			goto release;
		delay_ms(100);
	}

	/* Parent can now return from reset_lgw.sh start. */
	result = 'O';
	if (write(ready_fd, &result, 1) != 1)
		goto release;
	close(ready_fd);
	ready_fd = -1;

	while (keep_running)
		pause();

	ret = 0;

release:
	gpiod_line_request_release(req);
	remove_own_pidfile();
	goto close_chip;

free_configs:
	gpiod_line_settings_free(settings);
	gpiod_line_config_free(line_cfg);
	gpiod_request_config_free(req_cfg);

close_chip:
	if (ready_fd >= 0) {
		(void)write(ready_fd, &result, 1);
		close(ready_fd);
	}
	gpiod_chip_close(chip);
out:
	return ret;
}

static int do_start(void)
{
	pid_t existing = read_pid();
	int ready_pipe[2];
	pid_t pid;
	char result = 0;

	if (existing > 0 && pid_alive(existing))
		return 0; /* already powered and reset */

	/* Remove a stale pidfile before forking. */
	unlink(PIDFILE);

	if (pipe(ready_pipe) != 0) {
		fprintf(stderr, "sx1302-gpio: pipe: %s\n", strerror(errno));
		return 1;
	}

	pid = fork();
	if (pid < 0) {
		fprintf(stderr, "sx1302-gpio: fork: %s\n", strerror(errno));
		close(ready_pipe[0]);
		close(ready_pipe[1]);
		return 1;
	}

	if (pid > 0) {
		ssize_t n;
		close(ready_pipe[1]);
		n = read(ready_pipe[0], &result, 1);
		close(ready_pipe[0]);
		if (n == 1 && result == 'O')
			return 0;
		waitpid(pid, NULL, 0);
		return 1;
	}

	/* Child: detach and hold the GPIO lines until stop. */
	close(ready_pipe[0]);
	setsid();
	/* Do not inherit lora_pkt_fwd's UDP sockets / log descriptors. */
	long maxfd = sysconf(_SC_OPEN_MAX);
	if (maxfd < 0)
		maxfd = 1024;
	for (int fd = 3; fd < maxfd && fd < 1024; fd++) {
		if (fd != ready_pipe[1])
			close(fd);
	}
	int devnull = open("/dev/null", O_RDWR);
	if (devnull >= 0) {
		dup2(devnull, STDIN_FILENO);
		dup2(devnull, STDOUT_FILENO);
		dup2(devnull, STDERR_FILENO);
		if (devnull > STDERR_FILENO)
			close(devnull);
	}
	signal(SIGTERM, on_signal);
	signal(SIGINT, on_signal);
	signal(SIGHUP, SIG_IGN);

	_exit(run_daemon(ready_pipe[1]) ? EXIT_FAILURE : EXIT_SUCCESS);
}

static int do_stop(void)
{
	pid_t pid = read_pid();

	if (pid > 0 && pid != getpid() && pid_alive(pid)) {
		kill(pid, SIGTERM);
		for (int i = 0; i < 20 && pid_alive(pid); i++)
			delay_ms(50);
		if (pid_alive(pid)) {
			kill(pid, SIGKILL);
			delay_ms(50);
		}
	}
	unlink(PIDFILE);
	return 0;
}

int main(int argc, char **argv)
{
	if (argc != 2) {
		fprintf(stderr, "Usage: %s {start|stop|status}\n", argv[0]);
		return 1;
	}

	if (strcmp(argv[1], "start") == 0)
		return do_start();
	if (strcmp(argv[1], "stop") == 0)
		return do_stop();
	if (strcmp(argv[1], "status") == 0) {
		pid_t pid = read_pid();
		if (pid > 0 && pid_alive(pid)) {
			printf("sx1302-gpio running (pid %ld)\n", (long)pid);
			return 0;
		}
		printf("sx1302-gpio stopped\n");
		return 1;
	}

	fprintf(stderr, "Usage: %s {start|stop|status}\n", argv[0]);
	return 1;
}
