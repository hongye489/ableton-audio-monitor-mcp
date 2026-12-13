// Stereo sink on a parallel patch cord. No processing in the monitor path.
#define NOMINMAX
#include <windows.h>
#include <cmath>
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "ext.h"
#include "ext_obex.h"
#include "z_dsp.h"

namespace {
struct Header {
    char magic[8];
    uint32_t rate, capacity, pid, reserved;
    volatile LONG64 generation, frames, tick;
    uint64_t pad[2];
};
static_assert(sizeof(Header) == 64);
struct Frame { float l, r; };
struct Tap {
    t_pxobject obj;
    void* ui;
    HANDLE mapping;
    Header* ring;
    LONG slot, rate, buffered, left, right;
    LONG64 last;
};
t_class* tapClass;

void release(Tap* x) {
    if (x->ring) {
        InterlockedExchange64(&x->ring->tick, 0);
        UnmapViewOfFile(x->ring);
        CloseHandle(x->mapping);
    }
    x->ring = nullptr;
    x->mapping = nullptr;
    x->slot = x->rate = x->buffered = 0;
}

void reset(Header* h) {
    InterlockedIncrement64(&h->generation); // odd until the new stream is ready
    InterlockedExchange64(&h->tick, 0);
    InterlockedExchange64(&h->frames, 0);
    InterlockedIncrement64(&h->generation);
}

void prepare(Tap* x, long rate) {
    if (x->ring && x->rate == rate) {
        reset(x->ring);
        x->buffered = 0;
        return;
    }
    release(x);
    if (rate < 8000 || rate > 384000) return;
    // One spare second protects a snapshot from the advancing writer.
    const DWORD size = DWORD(sizeof(Header) + rate * 31 * sizeof(Frame));
    for (long slot = 1; slot <= 8; ++slot) {
        wchar_t name[64];
        swprintf_s(name, L"Local\\LY_AbletonAudioMonitor_v1_%ld", slot);
        HANDLE mapping = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, size, name);
        if (!mapping) continue;
        if (GetLastError() == ERROR_ALREADY_EXISTS) { CloseHandle(mapping); continue; }
        auto* h = static_cast<Header*>(MapViewOfFile(mapping, FILE_MAP_WRITE, 0, 0, size));
        if (!h) { CloseHandle(mapping); continue; }
        std::memset(h, 0, size); // touch pages before DSP starts
        h->rate = rate;
        h->capacity = rate * 31;
        h->pid = GetCurrentProcessId();
        reset(h);
        std::memcpy(h->magic, "LYTAP01", 8);
        x->ring = h;
        x->mapping = mapping;
        x->slot = slot;
        x->rate = rate;
        return;
    }
    object_error(reinterpret_cast<t_object*>(x), "No available shared audio slot (1-8)");
}

void perform(t_object* obj, t_object*, double** ins, long, double**, long, long n, long, void*) {
    auto* x = reinterpret_cast<Tap*>(obj);
    auto* h = x->ring;
    if (!h || n <= 0 || n > long(h->rate)) return;
    const LONG64 now = GetTickCount64();
    if (h->tick && now - h->tick > 500) reset(h);
    const LONG64 before = h->frames;
    auto* frames = reinterpret_cast<Frame*>(h + 1);
    uint32_t pos = uint32_t(before % h->capacity);
    double left = 0, right = 0;
    for (long i = 0; i < n; ++i) {
        const double l = ins[0][i], r = ins[1][i];
        frames[pos] = {float(l), float(r)};
        if (++pos == h->capacity) pos = 0;
        left = std::max(left, std::abs(l));
        right = std::max(right, std::abs(r));
    }
    // Publish a complete vector only after both channels are visible.
    InterlockedExchange64(&h->frames, before + n);
    InterlockedExchange64(&h->tick, now);
    InterlockedExchange64(&x->last, now);
    InterlockedExchange(&x->buffered, LONG(std::min<LONG64>(30, (before + n) / h->rate)));
    auto peak = [](LONG* meter, double amplitude) {
        LONG v = LONG(std::min(16.0, amplitude) * 1000000);
        if (v > *meter) InterlockedExchange(meter, v);
    };
    peak(&x->left, left);
    peak(&x->right, right);
}

void dsp(Tap* x, t_object* chain, short*, double sr, long, long) {
    prepare(x, long(sr + .5));
    dsp_add64(chain, reinterpret_cast<t_object*>(x), perform, 0, nullptr);
}
void report(Tap* x) {
    t_atom a[5];
    atom_setlong(a, x->slot);
    atom_setlong(a+1, GetTickCount64() - x->last <= 500 ? x->rate : 0);
    atom_setlong(a+2, x->buffered);
    atom_setfloat(a+3, InterlockedExchange(&x->left, 0) / 1000000.);
    atom_setfloat(a+4, InterlockedExchange(&x->right, 0) / 1000000.);
    outlet_list(x->ui, nullptr, 5, a);
}
void* create() {
    auto* x = static_cast<Tap*>(object_alloc(tapClass));
    if (!x) return nullptr;
    dsp_setup(&x->obj, 2);
    x->ui = listout(x);
    x->ring = nullptr;
    x->mapping = nullptr;
    x->slot = x->rate = x->buffered = x->left = x->right = 0;
    x->last = 0;
    return x;
}
void destroy(Tap* x) {
    dsp_free(&x->obj);
    release(x);
}
}

extern "C" __declspec(dllexport) void ext_main(void*) {
    tapClass = class_new("lyaudiotap~", (method)create, (method)destroy, sizeof(Tap), nullptr, A_NOTHING);
    class_addmethod(tapClass, (method)dsp, "dsp64", A_CANT, A_NOTHING);
    class_addmethod(tapClass, (method)report, "bang", A_NOTHING);
    class_dspinit(tapClass);
    class_register(CLASS_BOX, tapClass);
}
