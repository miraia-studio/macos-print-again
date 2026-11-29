/*
 * Synthetic CUPS-style filter for tests. Not a real printer driver.
 *
 * Called as: synthetic-filter job user title copies options [file]
 * Copies the file, or standard input when no file is given, to standard
 * output. Uses only the C library.
 */
#include <stdio.h>

int main(int argc, char *argv[])
{
    FILE *in = stdin;
    char buffer[8192];
    size_t n;

    if (argc != 6 && argc != 7) {
        fprintf(stderr, "Usage: %s job user title copies options [file]\n",
                argc > 0 ? argv[0] : "synthetic-filter");
        return 1;
    }
    if (argc == 7) {
        in = fopen(argv[6], "rb");
        if (in == NULL) {
            perror(argv[6]);
            return 1;
        }
    }
    while ((n = fread(buffer, 1, sizeof buffer, in)) > 0) {
        if (fwrite(buffer, 1, n, stdout) != n) {
            perror("write");
            return 1;
        }
    }
    if (ferror(in)) {
        perror("read");
        return 1;
    }
    if (in != stdin) {
        fclose(in);
    }
    return 0;
}
