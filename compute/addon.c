#include <node_api.h>
#include <stdint.h>

// Link the exact shared object measured by bun:ffi. No pointers survive a call.
extern uint32_t edges(const uint8_t *pixels, uint32_t len);

static napi_value count(napi_env env, napi_callback_info info) {
    size_t argc = 1, length;
    napi_value frame, result;
    napi_typedarray_type type;
    void *pixels;
    if (napi_get_cb_info(env, info, &argc, &frame, NULL, NULL) != napi_ok ||
        argc != 1 ||
        napi_get_typedarray_info(env, frame, &type, &length, &pixels, NULL, NULL) != napi_ok ||
        type != napi_uint8_array || length != 1920 * 1080 || !pixels) {
        napi_throw_type_error(env, NULL, "Expected one grayscale Uint8Array");
        return NULL;
    }
    if (napi_create_uint32(env, edges(pixels, (uint32_t)length), &result) != napi_ok)
        return NULL;
    return result;
}

static napi_value init(napi_env env, napi_value exports) {
    napi_value fn;
    if (napi_create_function(env, "edges", NAPI_AUTO_LENGTH, count, NULL, &fn) != napi_ok ||
        napi_set_named_property(env, exports, "edges", fn) != napi_ok)
        return NULL;
    return exports;
}

NAPI_MODULE(compute_edges, init)
