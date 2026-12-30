// Preload in the disposable CRM build only. Keep the signed package untouched.
const build = Bun.build.bind(Bun);
const variant = process.env.SIZE_PROBE;
if (!["unshaken", "trim"].includes(variant)) throw Error("unknown size probe");
Bun.build = async options => {
    const binary = options.compile?.aot === true;
    const server = options.target === "bun" && options.sourcemap === "inline";
    if (variant === "unshaken" && (binary || server)) {
        console.error("size probe: disable shaking", options.entrypoints);
        options = { ...options, treeShaking: false };
    }
    if (variant === "trim" && binary && options.compile.runtime) {
        console.error("size probe: trim standalone");
        options = { ...options, compile: { ...options.compile, trim: true, explain: "trim" } };
    }
    const result = await build(options);
    if (options.compile?.explain === "trim") {
        for (const log of result.logs) if (log.level === "verbose") console.error(log.message);
    }
    return result;
};
