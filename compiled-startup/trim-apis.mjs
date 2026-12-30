// This same module is either injected by a compile plugin or supplied after compilation.
export async function probe(name) {
    switch (name) {
        case "vm": {
            const vm = await import("node:vm");
            return String(vm.runInNewContext("6 * 7"));
        }
        case "http2": {
            const http2 = await import("node:http2");
            return String(http2.getPackedSettings({maxConcurrentStreams: 42}).length);
        }
        case "segments":
            return String([...new Intl.Segmenter("en").segment("a\u0301b")].length);
        case "names":
            return new Intl.DisplayNames("en", {type:"region"}).of("US");
        case "units":
            return new Intl.NumberFormat("en", {style:"unit", unit:"meter"}).format(42);
        default: return "plugin-ready";
    }
}
