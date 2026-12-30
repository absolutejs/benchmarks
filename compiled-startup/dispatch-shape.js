// Prepended to a disposable, pinned prebundle by dispatch_shape.py.
const shapeMode = process.env.SHAPE_BODIES;
const shapeEmbedded = process.env.SHAPE_FACTORY === "embedded";
const shapeSlots = {};
let shapeRoutes = 0;

function shapeHooks(key, hooks) {
    const list = Array.isArray(hooks) ? hooks : [hooks];
    const slots = list.map(fn => fn.constructor.name);
    if (slots.some(type => type !== "Function" && type !== "AsyncFunction"))
        throw Error("unexpected lifecycle callback");
    if (Object.hasOwn(shapeSlots, key)) throw Error("duplicate "+key);
    shapeSlots[key] = slots;
    if (shapeMode === "full" || (shapeMode === "request" && key === "request")
        || (shapeMode === "route" && key !== "request")) return hooks;
    const empty = slots.map(type => type === "AsyncFunction" ? async function (_) {} : function (_) {});
    return Array.isArray(hooks) ? empty : empty[0];
}

function shapeFactory(factory, alias, code, handler, params) {
    if (alias !== shapeExpected.alias || code !== shapeExpected.code)
        throw Error("route source changed");
    shapeRoutes++;
    const names = alias.split(",");
    const bindings = params.map((value, i) =>
        ["bf", "af", "mr"].includes(names[i]) ? shapeHooks(names[i], value) : value);
    return (shapeEmbedded ? shapeStatic : factory)(handler, ...bindings);
}

function shapeReport() {
    return {mode: shapeMode, embedded: shapeEmbedded, slots: shapeSlots,
            routes: shapeRoutes, digest: new Bun.CryptoHasher("sha256")
                .update(JSON.stringify(shapeExpected)).digest("hex")};
}
