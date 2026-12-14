#include <stddef.h>

#include "dr_shader.h"

/*
 * shader.core resolves this C11 TLS data symbol directly through the flat
 * namespace. Keep its storage in C because macOS Clang does not export the
 * equivalent C++ thread_local data symbol in a compatible form.
 */
_Thread_local DRSGV *sgv = NULL;

DRSGV *sqm_dr_sgv_get(void)
{
    return sgv;
}

void sqm_dr_sgv_set(DRSGV *value)
{
    sgv = value;
}
