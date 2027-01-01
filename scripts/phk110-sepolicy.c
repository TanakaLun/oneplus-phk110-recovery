/* Build with: cc -O2 -Wall -Wextra -Werror phk110-sepolicy.c \
 *                -Wl,-Bstatic -lsepol -Wl,-Bdynamic -o phk110-sepolicy
 * Add only the loop-worker fd permission missing from PHK110 stock recovery.
 * Optional text dumps let the caller verify the complete semantic diff.
 */
#include <stdio.h>
#include <stdlib.h>
#include <sepol/policydb/policydb.h>
#include <sepol/policydb/avtab.h>
#include <sepol/policydb/hashtab.h>
#include <sepol/kernel_to_conf.h>

static void fail(const char *message) {
    fprintf(stderr, "%s\n", message);
    exit(1);
}

static void dump(policydb_t *policy, const char *path) {
    FILE *file = fopen(path, "w");
    if (!file) fail("cannot open policy text output");
    if (sepol_kernel_policydb_to_conf(file, policy) != 0) fail("cannot describe policy");
    if (fclose(file) != 0) fail("cannot finish policy text output");
}

int main(int argc, char **argv) {
    if (argc != 3 && argc != 5) fail("usage: phk110-sepolicy STOCK OUTPUT [BEFORE.conf AFTER.conf]");
    policydb_t policy;
    if (policydb_init(&policy) != 0) fail("cannot initialize policy");
    policy_file_t input;
    policy_file_init(&input);
    input.type = PF_USE_STDIO;
    input.fp = fopen(argv[1], "rb");
    if (!input.fp) fail("cannot open stock policy");
    if (policydb_read(&policy, &input, 0) != 0) fail("cannot read stock policy");
    if (fclose(input.fp) != 0) fail("cannot close stock policy");
    if (argc == 5) dump(&policy, argv[3]);

    type_datum_t *source = hashtab_search(policy.p_types.table, "kernel");
    type_datum_t *target = hashtab_search(policy.p_types.table, "recovery");
    class_datum_t *class = hashtab_search(policy.p_classes.table, "fd");
    if (!source || !target || !class) fail("stock policy lacks kernel, recovery or fd");
    perm_datum_t *permission = hashtab_search(class->permissions.table, "use");
    if (!permission && class->comdatum)
        permission = hashtab_search(class->comdatum->permissions.table, "use");
    if (!permission || permission->s.value < 1 || permission->s.value > 32)
        fail("stock policy lacks fd use permission");
    avtab_key_t key = {
        .source_type = source->s.value,
        .target_type = target->s.value,
        .target_class = class->s.value,
        .specified = AVTAB_ALLOWED,
    };
    avtab_datum_t *existing = avtab_search(&policy.te_avtab, &key);
    uint32_t bit = UINT32_C(1) << (permission->s.value - 1);
    if (existing) {
        existing->data |= bit;
    } else {
        avtab_datum_t added = {.data = bit};
        if (avtab_insert(&policy.te_avtab, &key, &added) != 0) fail("cannot add fd permission");
    }
    if (argc == 5) dump(&policy, argv[4]);

    policy_file_t output;
    policy_file_init(&output);
    output.type = PF_USE_STDIO;
    output.fp = fopen(argv[2], "wb");
    if (!output.fp) fail("cannot open patched policy output");
    if (policydb_write(&policy, &output) != 0) fail("cannot write patched policy");
    if (fclose(output.fp) != 0) fail("cannot finish patched policy output");
    policydb_destroy(&policy);
    return 0;
}
