import { readFileSync } from "node:fs";

export function dashboardFrame() {
  const data = Bun.gunzipSync(
    readFileSync(new URL("../dashboard.gray.gz", import.meta.url)),
  );
  if (
    data.length !== 1920 * 1080 ||
    new Bun.CryptoHasher("sha256").update(data).digest("hex") !==
      "cedc26e659b5d7b5b26e4fe4a87159fbe4e084435c66700f57f608f57d70a103"
  )
    throw Error("Dashboard fixture changed");
  return data;
}
