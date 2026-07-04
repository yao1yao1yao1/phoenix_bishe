#include <stdint.h>

/*
 * Draft on-core evaluator for phoeniX.
 *
 * This version is intentionally kept out of the automatic regression sweep:
 * RTL simulation becomes slow when the program toggles ALU approximation around
 * many fine-grained arithmetic operations. Use evaluate_image_approx.py for the
 * fast acceptance study, and keep this file as a starting point for a more
 * hand-optimized assembly/C hybrid evaluator later.
 */

#define IMAGE_WIDTH 6
#define IMAGE_HEIGHT 6
#define OUTPUT_WIDTH (IMAGE_WIDTH - 1)
#define OUTPUT_HEIGHT (IMAGE_HEIGHT - 1)
#define OUTPUT_PIXELS (OUTPUT_WIDTH * OUTPUT_HEIGHT)
#define PIXEL_MAX 255

#define ALUCSR_EXACT 0x000
#define ALUCSR_AGGRESSIVE 0x001
#define ALUCSR_CONSERVATIVE 0x7F9

typedef struct {
    const char *name;
    uint32_t alucsr;
} ApproxProfile;

typedef struct {
    int sum_abs_error;
    int max_abs_error;
    int changed_pixels;
    int changed_ratio_x100;
    int mae_x1000;
    int nmae_basis_points;
    int pixels_within_1;
} ErrorMetrics;

typedef struct {
    int max_abs_error_limit;
    int mae_x1000_limit;
    int nmae_basis_points_limit;
    int changed_ratio_x100_limit;
} AcceptanceThreshold;

static volatile int *const k_uart = (volatile int *)0x10000000;

static const ApproxProfile k_profiles[] = {
    {"aggressive", ALUCSR_AGGRESSIVE},
    {"conservative", ALUCSR_CONSERVATIVE},
};

static const AcceptanceThreshold k_blur_threshold = {
    6,    /* max abs error */
    900,  /* mean abs error <= 0.900 */
    35,   /* nmae <= 0.35% */
    5500, /* changed pixels <= 55.00% */
};

static inline int alu_add(int a, int b, uint32_t alucsr)
{
    int result;

    if (alucsr == ALUCSR_EXACT)
        return a + b;

    asm volatile (
        "csrw 0x800, %[csr]\n\t"
        "add %[dst], %[lhs], %[rhs]\n\t"
        "csrw 0x800, zero\n\t"
        : [dst] "=r"(result)
        : [lhs] "r"(a), [rhs] "r"(b), [csr] "r"(alucsr)
        : "memory"
    );
    return result;
}

static inline int alu_sub(int a, int b, uint32_t alucsr)
{
    int result;

    if (alucsr == ALUCSR_EXACT)
        return a - b;

    asm volatile (
        "csrw 0x800, %[csr]\n\t"
        "sub %[dst], %[lhs], %[rhs]\n\t"
        "csrw 0x800, zero\n\t"
        : [dst] "=r"(result)
        : [lhs] "r"(a), [rhs] "r"(b), [csr] "r"(alucsr)
        : "memory"
    );
    return result;
}

static void uart_putc(char c)
{
    *k_uart = c;
}

static void uart_puts(const char *text)
{
    while (*text)
        uart_putc(*(text++));
}

static void uart_putd(int value)
{
    char digits[16];
    int index = 0;
    unsigned int magnitude;

    if (value < 0) {
        uart_putc('-');
        magnitude = (unsigned int)(-value);
    } else {
        magnitude = (unsigned int)value;
    }

    do {
        digits[index++] = (char)('0' + (magnitude % 10));
        magnitude /= 10;
    } while (magnitude != 0);

    while (index > 0)
        uart_putc(digits[--index]);
}

static void uart_putx(uint32_t value)
{
    int shift;

    uart_puts("0x");
    for (shift = 28; shift >= 0; shift -= 4) {
        int digit = (value >> shift) & 0xF;
        uart_putc((digit < 10) ? (char)('0' + digit) : (char)('a' + digit - 10));
    }
}

static int clamp_u8(int value)
{
    if (value < 0)
        return 0;
    if (value > PIXEL_MAX)
        return PIXEL_MAX;
    return value;
}

static int abs_int(int value)
{
    return (value < 0) ? -value : value;
}

static void print_scaled_3(int scaled)
{
    int integer_part = scaled / 1000;
    int fraction_part = scaled % 1000;

    if (fraction_part < 0)
        fraction_part = -fraction_part;

    uart_putd(integer_part);
    uart_putc('.');
    if (fraction_part < 100)
        uart_putc('0');
    if (fraction_part < 10)
        uart_putc('0');
    uart_putd(fraction_part);
}

static void print_percent_x100(int scaled)
{
    int integer_part = scaled / 100;
    int fraction_part = scaled % 100;

    if (fraction_part < 0)
        fraction_part = -fraction_part;

    uart_putd(integer_part);
    uart_putc('.');
    if (fraction_part < 10)
        uart_putc('0');
    uart_putd(fraction_part);
}

static void build_test_image(uint8_t image[IMAGE_HEIGHT][IMAGE_WIDTH])
{
    int x;
    int y;

    for (y = 0; y < IMAGE_HEIGHT; ++y) {
        for (x = 0; x < IMAGE_WIDTH; ++x) {
            int value = x * 7 + y * 11;

            if (x >= IMAGE_WIDTH / 2)
                value += 48;
            if (y >= IMAGE_HEIGHT / 2)
                value += 20;
            if (((x / 2) + (y / 2)) & 1)
                value += 18;
            if (x == y || (x + y) == (IMAGE_WIDTH - 1))
                value += 40;

            image[y][x] = (uint8_t)clamp_u8(value);
        }
    }
}

static int box_blur_at(const uint8_t image[IMAGE_HEIGHT][IMAGE_WIDTH], int y, int x, uint32_t alucsr)
{
    int sum = 0;
    int ky;
    int kx;

    for (ky = 0; ky < 2; ++ky) {
        for (kx = 0; kx < 2; ++kx)
            sum = alu_add(sum, image[y + ky][x + kx], alucsr);
    }

    return (sum + 2) >> 2;
}

static void run_box_blur(const uint8_t image[IMAGE_HEIGHT][IMAGE_WIDTH], uint8_t output[OUTPUT_HEIGHT][OUTPUT_WIDTH], uint32_t alucsr)
{
    int y;
    int x;

    for (y = 0; y < OUTPUT_HEIGHT; ++y) {
        for (x = 0; x < OUTPUT_WIDTH; ++x)
            output[y][x] = (uint8_t)box_blur_at(image, y, x, alucsr);
    }
}

static ErrorMetrics compute_error_metrics(
    const uint8_t reference[OUTPUT_HEIGHT][OUTPUT_WIDTH],
    const uint8_t candidate[OUTPUT_HEIGHT][OUTPUT_WIDTH])
{
    ErrorMetrics metrics;
    int y;
    int x;

    metrics.sum_abs_error = 0;
    metrics.max_abs_error = 0;
    metrics.changed_pixels = 0;
    metrics.changed_ratio_x100 = 0;
    metrics.mae_x1000 = 0;
    metrics.nmae_basis_points = 0;
    metrics.pixels_within_1 = 0;

    for (y = 0; y < OUTPUT_HEIGHT; ++y) {
        for (x = 0; x < OUTPUT_WIDTH; ++x) {
            int error = abs_int((int)reference[y][x] - (int)candidate[y][x]);

            metrics.sum_abs_error += error;
            if (error > metrics.max_abs_error)
                metrics.max_abs_error = error;
            if (error != 0)
                metrics.changed_pixels += 1;
            if (error <= 1)
                metrics.pixels_within_1 += 1;
        }
    }

    metrics.changed_ratio_x100 = (metrics.changed_pixels * 10000) / OUTPUT_PIXELS;
    metrics.mae_x1000 = (metrics.sum_abs_error * 1000) / OUTPUT_PIXELS;
    metrics.nmae_basis_points = (metrics.sum_abs_error * 10000) / (OUTPUT_PIXELS * PIXEL_MAX);
    return metrics;
}

static int is_acceptable(const ErrorMetrics *metrics, const AcceptanceThreshold *threshold)
{
    if (metrics->max_abs_error > threshold->max_abs_error_limit)
        return 0;
    if (metrics->mae_x1000 > threshold->mae_x1000_limit)
        return 0;
    if (metrics->nmae_basis_points > threshold->nmae_basis_points_limit)
        return 0;
    if (metrics->changed_ratio_x100 > threshold->changed_ratio_x100_limit)
        return 0;
    return 1;
}

static void print_metrics(const ErrorMetrics *metrics)
{
    int within_1_ratio_x100 = (metrics->pixels_within_1 * 10000) / OUTPUT_PIXELS;

    uart_puts("  MAE = ");
    print_scaled_3(metrics->mae_x1000);
    uart_puts(" gray levels\n");

    uart_puts("  NMAE = ");
    print_percent_x100(metrics->nmae_basis_points);
    uart_puts("% of full scale\n");

    uart_puts("  MaxAE = ");
    uart_putd(metrics->max_abs_error);
    uart_puts(" gray levels\n");
    uart_puts("  Changed pixels = ");
    print_percent_x100(metrics->changed_ratio_x100);
    uart_puts("%\n");

    uart_puts("  Pixels within 1 LSB = ");
    print_percent_x100(within_1_ratio_x100);
    uart_puts("%\n");
}

static void evaluate_kernel(
    const char *kernel_name,
    const AcceptanceThreshold *threshold,
    const uint8_t reference[OUTPUT_HEIGHT][OUTPUT_WIDTH],
    const uint8_t candidate[OUTPUT_HEIGHT][OUTPUT_WIDTH])
{
    ErrorMetrics metrics = compute_error_metrics(reference, candidate);

    uart_puts(kernel_name);
    uart_putc('\n');
    print_metrics(&metrics);
    uart_puts("  Verdict = ");
    uart_puts(is_acceptable(&metrics, threshold) ? "ACCEPT" : "REJECT");
    uart_putc('\n');
}

int main(void)
{
    uint8_t source[IMAGE_HEIGHT][IMAGE_WIDTH];
    uint8_t blur_exact[OUTPUT_HEIGHT][OUTPUT_WIDTH];
    uint8_t blur_candidate[OUTPUT_HEIGHT][OUTPUT_WIDTH];
    int profile_index;

    build_test_image(source);

    uart_puts("phoeniX ALU Approximation Evaluation for Image Processing\n");
    uart_puts("Input image: ");
    uart_putd(IMAGE_WIDTH);
    uart_putc('x');
    uart_putd(IMAGE_HEIGHT);
    uart_puts(" synthetic grayscale pattern\n");
    uart_puts("Kernel: 2x2 box blur\n");
    uart_puts("Output region: ");
    uart_putd(OUTPUT_WIDTH);
    uart_putc('x');
    uart_putd(OUTPUT_HEIGHT);
    uart_puts(" (");
    uart_putd(OUTPUT_PIXELS);
    uart_puts(" pixels)\n\n");

    uart_puts("Acceptance thresholds used in this demo\n");
    uart_puts("  Blur:    MAE <= ");
    print_scaled_3(k_blur_threshold.mae_x1000_limit);
    uart_puts(", NMAE <= ");
    print_percent_x100(k_blur_threshold.nmae_basis_points_limit);
    uart_puts("%, MaxAE <= ");
    uart_putd(k_blur_threshold.max_abs_error_limit);
    uart_puts(", Changed <= ");
    print_percent_x100(k_blur_threshold.changed_ratio_x100_limit);
    uart_puts("%\n\n");

    run_box_blur(source, blur_exact, ALUCSR_EXACT);

    for (profile_index = 0; profile_index < (int)(sizeof(k_profiles) / sizeof(k_profiles[0])); ++profile_index) {
        const ApproxProfile *profile = &k_profiles[profile_index];

        run_box_blur(source, blur_candidate, profile->alucsr);

        uart_puts("Profile ");
        uart_puts(profile->name);
        uart_puts(" (alucsr = ");
        uart_putx(profile->alucsr);
        uart_puts(")\n");
        evaluate_kernel("Box blur", &k_blur_threshold, blur_exact, blur_candidate);
        uart_putc('\n');
    }

    uart_puts("Interpretation\n");
    uart_puts("  ACCEPT means the approximation stayed inside the blur-quality threshold set.\n");
    uart_puts("  REJECT means the approximation is too visible or too widespread for this blur workload.\n");
    uart_puts("  Use stricter thresholds for restoration or measurement tasks and looser ones for tolerant preprocessing.\n");

    return 0;
}
