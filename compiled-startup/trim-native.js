// Benchmark process only. Never set disk loading in the application.
const original = Bun.build.bind(Bun);
Bun.build = async options => {
    if (!options.compile?.aot) return original(options);
    const compile = { ...options.compile };
    const mode = process.env.TRIM_CASE;
    if (mode?.startsWith("disk-")) compile.aotAllowCodeFromDisk = true;
    if (!compile.runtime || mode === "disk-control") return original({ ...options, compile });
    const allow = mode === "disk-allow" ? ["node-vm", "http2", "intl", "intl-segmenter"]
        : mode === "worker" ? ["run", "interpreter"] : undefined;
    compile.trim = allow ? { allow } : true;
    compile.explain = "trim";
    const result = await original({ ...options, compile });
    const removed = result.logs.filter(log => log.message.startsWith("trim: removed "));
    if (!result.success || !removed.length) throw Error("no confirmed standalone trim");
    await Bun.write("trim-confirmed", String(removed.length));
    return result;
};
