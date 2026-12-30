import asset from "./page.js" with {type:"file"};
console.log(asset);
if (process.env.LIVE) (await import("./page.js")).run(process.env.LIVE);
