// Copy beside the exported PAAS saas directory. Only stdin controls this fixture.
import { createInterface } from "node:readline";
import { createEdgeFileStore, createEdgeRuntime } from "./saas/src/backend/utils/edgeRuntime";

const projectId = "11111111-1111-4111-8111-111111111111";
const store = createEdgeFileStore(process.argv[2]);
const edge = await createEdgeRuntime({store, platformDomain: "apps.example.com"});
const front = Bun.serve({ ...edge.gateway, hostname:"127.0.0.1", port:0 });
console.log(JSON.stringify({port:front.port}));
try {
    for await (const line of createInterface({input:process.stdin})) {
        const { action, ports, fence } = JSON.parse(line);
        if (action === "stop") break;
        if (action === "put") {
            const targets = ports.map((port:number, replicaIndex:number) => ({
                replicaIndex, url:"http://127.0.0.1:"+port
            }));
            for (const {url} of targets) {
                const failure = await edge.probeCandidate(projectId,url);
                if (failure !== null) throw Error(failure);
            }
            await edge.putRoute({ projectId, targets, operationFence:fence,
                migrationId:crypto.randomUUID(), healthCheck:{path:"/version/health",intervalMs:1} });
        } else if (action === "rollback") {
            await edge.rollback(projectId);
        } else if (action === "probe") {
            await Bun.sleep(3);
            await edge.checkHealth();
        } else if (action !== "read") throw Error("unknown command");
        const [route] = edge.listRoutes();
        console.log(JSON.stringify({
            rollback:route.migrationId.startsWith("rollback:"),
            healthy:route.targets.filter(t=>t.healthy).map(t=>Number(new URL(t.url).port))
        }));
    }
} finally {
    await front.stop(true);
}
